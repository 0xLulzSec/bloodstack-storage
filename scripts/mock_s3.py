#!/usr/bin/env python3
"""Local mock S3 server for bloodstack-storage client tests.

Verifies every SigV4 signature independently (canonical request,
payload hash, signing-key chain) before serving, implements
put/get/head/delete/list and multipart create/part/complete/abort
in memory, and binds loopback only. Test fixture only: the
credentials are the published AWS example pair unless overridden
by MOCK_ACCESS_KEY / MOCK_SECRET_KEY.
"""
import argparse
import hashlib
import hmac
import os
import re
import sys
import threading
import uuid
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, quote, unquote, urlsplit
from xml.sax.saxutils import escape

ACCESS = os.environ.get("MOCK_ACCESS_KEY", "AKIAIOSFODNN7EXAMPLE")
SECRET = os.environ.get(
    "MOCK_SECRET_KEY", "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"
)
REDIRECT = os.environ.get("MOCK_REDIRECT") == "1"
CHUNKED = os.environ.get("MOCK_CHUNKED") == "1"
FAIL_PART = int(os.environ.get("MOCK_FAIL_PART") or 0)
COMPLETE_ERROR = os.environ.get("MOCK_COMPLETE_ERROR") == "1"
TLS_CERT = os.environ.get("MOCK_TLS_CERT", "")
TLS_KEY = os.environ.get("MOCK_TLS_KEY", "")

OBJECTS = {}
UPLOADS = {}
LOCK = threading.Lock()


def uri_encode(value):
    return quote(value, safe="-_.~")


def signing_key(secret, stamp, region):
    key = ("AWS4" + secret).encode()
    for part in (stamp, region, "s3", "aws4_request"):
        key = hmac.new(key, part.encode(), hashlib.sha256).digest()
    return key


def verify_sigv4(handler, body):
    auth = handler.headers.get("Authorization", "")
    match = re.fullmatch(
        r"AWS4-HMAC-SHA256 Credential=([^/]+)/(\d{8})/([^/]+)/s3/aws4_request, "
        r"SignedHeaders=([^,]+), Signature=([0-9a-f]{64})",
        auth,
    )
    if not match:
        return "malformed Authorization"
    access, stamp, region, signed_headers, signature = match.groups()
    if access != ACCESS:
        return "unknown access key"
    payload_hash = handler.headers.get("x-amz-content-sha256", "")
    if payload_hash != hashlib.sha256(body).hexdigest():
        return "payload hash mismatch"
    amz_date = handler.headers.get("x-amz-date", "")
    if not amz_date.startswith(stamp):
        return "date/scope mismatch"
    split = urlsplit(handler.path)
    pairs = parse_qsl(split.query, keep_blank_values=True)
    canonical_query = "&".join(
        f"{k}={v}"
        for k, v in sorted((uri_encode(k), uri_encode(v)) for k, v in pairs)
    )
    names = signed_headers.split(";")
    if names != sorted(names):
        return "signed headers not sorted"
    canonical_headers = ""
    for name in names:
        value = handler.headers.get(name)
        if value is None:
            return f"signed header {name} missing"
        canonical_headers += f"{name}:{re.sub(r' +', ' ', value.strip())}\n"
    canonical = "\n".join(
        [
            handler.command,
            split.path,
            canonical_query,
            canonical_headers,
            signed_headers,
            payload_hash,
        ]
    )
    scope = f"{stamp}/{region}/s3/aws4_request"
    to_sign = "\n".join(
        [
            "AWS4-HMAC-SHA256",
            amz_date,
            scope,
            hashlib.sha256(canonical.encode()).hexdigest(),
        ]
    )
    expected = hmac.new(
        signing_key(SECRET, stamp, region), to_sign.encode(), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(expected, signature):
        return "signature mismatch"
    return None


def etag_of(body):
    return '"' + hashlib.md5(body).hexdigest() + '"'


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def send_body(self, status, body=b"", content_type="application/xml",
                  extra=None, head=False):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for name, value in (extra or {}).items():
            self.send_header(name, value)
        self.end_headers()
        if body and not head:
            self.wfile.write(body)

    def send_error_xml(self, status, code, message):
        body = (
            f'<?xml version="1.0" encoding="UTF-8"?>'
            f"<Error><Code>{escape(code)}</Code>"
            f"<Message>{escape(message)}</Message></Error>"
        ).encode()
        self.send_body(status, body)

    def handle_method(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        if REDIRECT:
            self.send_response(302)
            self.send_header("Location", "http://169.254.169.254/latest/meta-data/")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        problem = verify_sigv4(self, body)
        if problem:
            print(f"REJECTED {self.command} {self.path}: {problem}", flush=True)
            self.send_error_xml(403, "SignatureDoesNotMatch", problem)
            return
        print(f"VERIFIED {self.command} {self.path}", flush=True)
        split = urlsplit(self.path)
        query = dict(parse_qsl(split.query, keep_blank_values=True))
        parts = [unquote(p) for p in split.path.split("/") if p != ""]
        if not parts:
            self.send_error_xml(400, "InvalidRequest", "no bucket")
            return
        bucket = parts[0]
        key = "/".join(parts[1:])
        with LOCK:
            self.dispatch(bucket, key, query, body)

    def dispatch(self, bucket, key, query, body):
        if self.command == "POST" and "uploads" in query:
            upload_id = uuid.uuid4().hex
            UPLOADS[upload_id] = {
                "bucket": bucket,
                "key": key,
                "parts": {},
                "content_type": self.headers.get(
                    "Content-Type", "application/octet-stream"
                ),
            }
            xml = (
                '<?xml version="1.0" encoding="UTF-8"?>'
                "<InitiateMultipartUploadResult "
                'xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
                f"<Bucket>{escape(bucket)}</Bucket>"
                f"<Key>{escape(key)}</Key>"
                f"<UploadId>{upload_id}</UploadId>"
                "</InitiateMultipartUploadResult>"
            ).encode()
            self.send_body(200, xml)
            return
        if self.command == "PUT" and "partNumber" in query:
            upload = UPLOADS.get(query.get("uploadId", ""))
            if upload is None:
                self.send_error_xml(404, "NoSuchUpload", "no such upload")
                return
            number = int(query["partNumber"])
            if number == FAIL_PART:
                self.send_error_xml(500, "InternalError", "injected part failure")
                return
            upload["parts"][number] = body
            self.send_body(200, b"", extra={"ETag": etag_of(body)})
            return
        if self.command == "POST" and "uploadId" in query:
            if COMPLETE_ERROR:
                # S3 shape: HTTP 200 carrying an Error body. The
                # upload stays alive so the client abort lands.
                self.send_error_xml(200, "InvalidPart", "injected complete error")
                return
            upload = UPLOADS.pop(query["uploadId"], None)
            if upload is None:
                self.send_error_xml(404, "NoSuchUpload", "no such upload")
                return
            try:
                root = ET.fromstring(body)
            except ET.ParseError:
                self.send_error_xml(400, "MalformedXML", "bad complete body")
                return
            assembled = b""
            count = 0
            for part in root.findall("Part"):
                number = int(part.findtext("PartNumber"))
                etag = part.findtext("ETag")
                data = upload["parts"].get(number)
                if data is None or etag_of(data) != etag:
                    self.send_error_xml(400, "InvalidPart", "part mismatch")
                    return
                assembled += data
                count += 1
            etag = '"' + hashlib.md5(assembled).hexdigest() + f'-{count}"'
            OBJECTS[(bucket, key)] = (
                assembled, upload["content_type"], etag,
            )
            xml = (
                '<?xml version="1.0" encoding="UTF-8"?>'
                "<CompleteMultipartUploadResult "
                'xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
                f"<Bucket>{escape(bucket)}</Bucket>"
                f"<Key>{escape(key)}</Key>"
                f"<ETag>{escape(etag)}</ETag>"
                "</CompleteMultipartUploadResult>"
            ).encode()
            self.send_body(200, xml)
            return
        if self.command == "DELETE" and "uploadId" in query:
            UPLOADS.pop(query["uploadId"], None)
            self.send_body(204, b"")
            return
        if self.command == "GET" and query.get("list-type") == "2":
            prefix = query.get("prefix", "")
            items = sorted(
                (k, v) for (b, k), v in OBJECTS.items()
                if b == bucket and k.startswith(prefix)
            )
            contents = "".join(
                "<Contents>"
                f"<Key>{escape(k)}</Key>"
                "<LastModified>2027-01-01T00:00:00.000Z</LastModified>"
                f"<ETag>{escape(v[2])}</ETag>"
                f"<Size>{len(v[0])}</Size>"
                "<StorageClass>STANDARD</StorageClass>"
                "</Contents>"
                for k, v in items
            )
            xml = (
                '<?xml version="1.0" encoding="UTF-8"?>'
                "<ListBucketResult "
                'xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
                f"<Name>{escape(bucket)}</Name>"
                f"<Prefix>{escape(prefix)}</Prefix>"
                "<KeyCount>" + str(len(items)) + "</KeyCount>"
                "<MaxKeys>1000</MaxKeys>"
                "<IsTruncated>false</IsTruncated>"
                + contents
                + "</ListBucketResult>"
            ).encode()
            self.send_body(200, xml)
            return
        if self.command == "PUT":
            OBJECTS[(bucket, key)] = (
                body,
                self.headers.get("Content-Type", "application/octet-stream"),
                etag_of(body),
            )
            self.send_body(200, b"", extra={"ETag": etag_of(body)})
            return
        if self.command in ("GET", "HEAD"):
            found = OBJECTS.get((bucket, key))
            if found is None:
                self.send_error_xml(404, "NoSuchKey", "no such key")
                return
            data, content_type, etag = found
            if CHUNKED and self.command == "GET":
                self.send_response(200)
                self.send_header("Content-Type", content_type)
                self.send_header("ETag", etag)
                self.send_header("Transfer-Encoding", "chunked")
                self.end_headers()
                for i in range(0, len(data), 7):
                    chunk = data[i:i + 7]
                    self.wfile.write(f"{len(chunk):x}\r\n".encode())
                    self.wfile.write(chunk + b"\r\n")
                self.wfile.write(b"0\r\n\r\n")
                return
            self.send_body(
                200, data, content_type, {"ETag": etag},
                head=self.command == "HEAD",
            )
            return
        if self.command == "DELETE":
            OBJECTS.pop((bucket, key), None)
            self.send_body(204, b"")
            return
        self.send_error_xml(400, "InvalidRequest", "unsupported")

    do_GET = handle_method
    do_PUT = handle_method
    do_POST = handle_method
    do_DELETE = handle_method
    do_HEAD = handle_method


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port-file", required=True)
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    if TLS_CERT and TLS_KEY:
        import ssl
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(TLS_CERT, TLS_KEY)
        server.socket = context.wrap_socket(server.socket, server_side=True)
    with open(args.port_file, "w") as handle:
        handle.write(str(server.server_address[1]))
    print(f"mock s3 on 127.0.0.1:{server.server_address[1]}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
