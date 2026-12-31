# bloodstack-storage

Object storage in **pure Blood Lang**, built around the generic
S3-compatible API: SigV4 signing, presigned URLs, and signed request
builders for put / get / head / delete / list, plus a local filesystem
driver with the same shape for development and single-node use.

The S3 side returns ready-to-send `Request` values (method, URL,
headers, body). Your program owns the HTTP transport, so this package
needs no socket or TLS capability and works with any endpoint that
speaks the S3 API, in path style or virtual-host style.

## Install

```bash
blood pkg add github:0xLulzSec/bloodstack-storage@v0.1.0 --name bloodstack_storage
```

Or vendor the package and add it as a path dependency in
`package.blood`.

## Quick start

```blood
namespace app

pub fn main() needs { std.sys.Stdio } fails { std.sys.IoError } {
    let config = bloodstack_storage.Config {
        endpoint: "https://s3.example.com",
        region_name: "us-east-1",
        bucket: "photos",
        access_key: "your-access-key",
        secret_key: "your-secret-key",
        // path_style: true,        // endpoint/bucket/key addressing
        // prefix: "tenant-7",      // prepended to every key
        // session_token: "...",    // temporary credentials
    }
    let now: u64 = 1767225600  // epoch seconds, UTC; pass your clock

    let put = bloodstack_storage.build_put(
        config, "cats/miso.jpg", bloodstack_storage.bytes_of("...jpeg..."),
        bloodstack_storage.PutOptions {
            content_type: "image/jpeg",
            metadata: [("owner", "ana")],
        },
        now,
    )
    match put {
        .Ok(req) => std.sys.Stdio.write_out("${req.method} ${req.url}\n")?,
        .Err(m) => std.sys.Stdio.write_out("error: ${m}\n")?,
    }

    // Send req.method / req.url / req.headers / req.body with your
    // HTTP client. A 200/204 means success; an XML error body parses
    // with parse_error_xml, a list body with parse_list_xml.

    match bloodstack_storage.presign_get(config, "cats/miso.jpg", 3600, now) {
        .Ok(url) => std.sys.Stdio.write_out("share for an hour: ${url}\n")?,
        .Err(m) => std.sys.Stdio.write_out("error: ${m}\n")?,
    }
}
```

Signing time is explicit (`now_epoch`, seconds since the Unix epoch)
so signatures are deterministic and testable; wire in your clock at
the call site.

## S3-compatible API

| Function | Builds |
|---|---|
| `build_put(config, key, body, options, now)` | signed PUT; `PutOptions` carries content type, cache control, storage class, `x-amz-meta-*` metadata |
| `build_get(config, key, now)` | signed GET |
| `build_get_range(config, key, start, end, now)` | ranged GET (`end < 0` is open-ended) |
| `build_head(config, key, now)` | signed HEAD |
| `build_delete(config, key, now)` | signed DELETE |
| `build_list(config, prefix, delimiter, token, max_keys, now)` | ListObjects V2 |
| `presign_get` / `presign_put` / `presign(config, method, key, expires, now)` | presigned URL, 1 second to 7 days |
| `parse_list_xml(xml)` | `ListResult` with objects, common prefixes, truncation, next token |
| `parse_error_xml(xml)` | `"Code: Message"` from an error body |

Every request is signed with the payload's SHA-256 in
`x-amz-content-sha256`; presigned URLs use `UNSIGNED-PAYLOAD` with
`host` as the signed header. `Request` also exposes
`canonical_request`, `string_to_sign`, and `signature` so a failing
signature can be diffed against a server's error response.

Configuration fields: `endpoint` (scheme, host, optional port and
base path), `region_name`, `bucket`, `access_key`, `secret_key`,
`session_token`, `path_style`, and `prefix`. Note the field is
`region_name` because `region` is a Blood keyword.

## SigV4 primitives

The signing core is public for other S3-compatible operations:
`uri_encode`, `canonical_key_uri`, `canonical_query`,
`canonical_headers`, `canonical_request`, `credential_scope`,
`string_to_sign`, `signing_key`, `sigv4_signature`, plus `amz_date`,
`date_stamp`, `sha256_hex`, and `hmac_sha256`. The test suite pins
the implementation to published SigV4 vectors, including a ranged
GET and a presigned URL.

## Local filesystem driver

Same operations, backed by a directory. Keys and the store prefix
map to paths under the root; `.` / `..` / empty segments, leading
slashes, backslashes, and control characters are rejected in both,
so neither a key nor a tenant-derived prefix can escape the root.
Symlinks below the root are rejected, not followed: every existing
component of prefix + key is lstat-checked before an operation, a
symlink anywhere in that path (intermediate directory, final file,
or dangling) fails it, listing never recurses into or reports a
symlink, and `get` opens with `O_NOFOLLOW` semantics. The root
itself is operator-chosen and may be a symlink. Delete is
idempotent, list is sorted by key and honors prefix plus delimiter
the way S3 does, and etags are the quoted SHA-256 of the content.

The S3 builders apply the same segment rules to keys and to
`Config.prefix` (a single trailing slash stays legal on keys, for
folder markers, and on list prefixes), and the 1024-byte key limit
is checked after the prefix is joined. Dot segments are rejected
even though S3 keys are opaque, because browsers and proxies
normalize them — which could move a presigned URL outside the
prefix it was signed for.

```blood
let store = bloodstack_storage.local_store("data")
let _ = store.put("cats/miso.jpg", bytes, bloodstack_storage.PutOptions {})
let listing = store.list_objects("cats/", "/")
let body = store.get("cats/miso.jpg")
let was_there = store.delete("cats/miso.jpg")
```

Local calls need the `std.sys.Fs` capability; the S3 builders are
pure functions. `LocalStore` also takes a `prefix`, mirroring the S3
config.

## Limits

- Single-part uploads only; there is no multipart builder yet.
- Builders stop at the request: no transport, retries, or redirect
  handling. Feed `Request` to your HTTP client and parse responses
  with the helpers above.
- Presigned URLs sign `host` only, so extra signed headers (for
  example a content type on presigned PUT) are not enforced.
- The local driver stores no metadata sidecar: content type is
  guessed from the key on head/list, and etags are SHA-256 based
  rather than MD5 based.
- Local symlink checks are check-then-use for intermediate
  directories: an attacker who can rename a directory inside the
  root between the check and the operation could still redirect
  it (the `Fs` capability has no descriptor-relative mutation).
  Keep the root writable only by the service account. Hard links
  to files outside the root are indistinguishable from regular
  files and are not detected.

## Development

```bash
blood check
blood test    # 23 tests, including published SigV4 vectors
cd examples && blood run     # example: signed requests, presigned URL, local driver
```

Requires Blood 0.0.28+. Blood is pre-alpha; APIs may change with the
language.

## License

MIT.
