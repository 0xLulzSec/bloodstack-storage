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

No release tag exists yet for this package (local development version 0.1.0), so there is no pinned `blood pkg add github:…@vX.Y.Z` install to copy today. Clone the repository next to your project and vendor it as a path dependency in `package.blood`:

```blood
Dep { name: "bloodstack_storage", source: .Path { path: "../bloodstack-storage" }, caps: [] }
```

Path dependencies must be workspace members: put a `workspace.blood`
at the common ancestor of your project and the clone, declaring both
(a bare `../bloodstack-storage` path dependency without it is refused by the
toolchain):

```blood
Workspace {
    members: ["app", "bloodstack-storage"]
    toolchain: "0.0.28"
}
```

That is, `app/` (your project; replace `app` with its directory name)
sits next to `bloodstack-storage/` under that ancestor, and the `Dep` above goes in
`app/package.blood`. If your layout differs, adjust the member names
and the `Dep` path together so both still resolve to workspace members.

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
| `presign_get` / `presign_put` / `presign(config, method, key, expires, now)` | presigned URL, 1 second to 7 days (PUT and DELETE capped at 1 hour, see below) |
| `presign_put_limited(config, key, expires, now, content_type, content_length)` | presigned PUT with signed content-length/content-type headers the client must send exactly |
| `presign_post_upload(config, key, expires, now, min_bytes, max_bytes, content_type)` | presigned POST form upload; the signed policy enforces bucket, key, type, and size range |
| `presign_get_download(config, key, expires, now, filename)` | presigned GET forced to attachment + octet-stream |
| `parse_list_xml_checked(xml)` / `parse_list_xml(xml)` | bounded `ListResult` parsing (see below) |
| `parse_error_xml(xml)` | `"Code: Message"` from an error body |

Every request is signed with the payload's SHA-256 in
`x-amz-content-sha256`; presigned URLs use `UNSIGNED-PAYLOAD`.
`Request` also exposes `canonical_request`, `string_to_sign`, and
`signature` so a failing signature can be diffed against a
server's error response.

Configuration fields: `endpoint` (scheme, host, optional port and
base path), `region_name`, `bucket`, `access_key`, `secret_key`,
`session_token`, `path_style`, `prefix`, `allow_insecure_http`,
and `max_object_bytes`. Note the field is `region_name` because
`region` is a Blood keyword.

## Validation and upload policy

Config is validated before anything is signed, because these
values land in the host, path, headers, and credential scope:
bucket names must follow the S3 DNS rules (3–63 chars, lowercase,
no adjacent dots, not an IP), inet_aton endpoint forms
(`127.1`, `2130706433`, `0x7f000001`) classify as IP literals
(no virtual-host subdomain; loopback forms keep the plain-http
exception), IPv6 literals are fully validated, region names are lowercase
letters/digits/interior hyphens, access keys and session tokens
reject whitespace and control characters, and the endpoint must
be a structured http(s) URL with a valid host/port and canonical
base path — userinfo, query, fragment, and dot segments are
refused, so `https://expected@evil` cannot retarget signed
requests. Plain http is refused except to loopback endpoints
unless `allow_insecure_http` is set. Signing clocks outside
1970–2100, reversed or oversize ranges, `max_keys` above 1000,
and overlong delimiters/tokens are refused instead of building
requests no server can satisfy.

Every put (S3 builder and local driver) passes one policy gate:
`max_object_bytes` caps the object (default 100 MiB, since bodies
are held in memory; raise it or set 0 to opt out explicitly),
metadata is bounded (32 entries, 2 KB total, no duplicates),
storage classes are allowlisted, and cache-control/content-type
must be well-formed. Active content — `text/html`,
`image/svg+xml`, JavaScript/ECMAScript, XHTML (including the
nonstandard `image/svg`, `text/xhtml`, `application/html`
spellings), by declared type, extension guess, or body sniff
(browser HTML tag signatures in the first 1024 bytes, UTF-16
documents included) — is downgraded to
`application/octet-stream` with an attachment disposition unless
`PutOptions.allow_active_content` is set, so user uploads cannot
become stored XSS on the serving origin. An explicit safe
content type is always preserved; an unspecified one is guessed
safely. `presign_get_download` applies the same forcing on the
read side.

A plain presigned PUT signs only `host`, making it a bearer
capability to upload any size/type repeatedly until expiry, so
its lifetime is capped at one hour; a presigned DELETE is a
destructive bearer capability and gets the same cap. For user uploads use
`presign_put_limited` (signed content-length/content-type, up to
24 hours) or `presign_post_upload` (signed policy with a
content-length range); both refuse active types and sizes above
`max_object_bytes`. Even bounded URLs can be replayed within
their window and there is no per-URL revocation: use a
server-generated one-time key, short expiry, narrowly scoped
temporary credentials, and verify size/type/checksum before
promoting the object. Never log presigned URLs — they carry the
session token when one is configured.

List/error XML parsing is bounded and structure-aware: input
capped at 5 MiB, objects/common prefixes at the 1000-key page
maximum, fields length-capped, DTD declarations refused (no
XXE/entity-expansion surface), CDATA and numeric references
decoded, and scanning is a single cursor pass. Only elements in
their proper place count — a `<Contents>` inside a comment or a
CDATA key is text, not a phantom object, and a continuation
token inside an object key cannot forge pagination state;
duplicate fields, nested markup inside a leaf field, an empty
common prefix, and control/bidi characters in fields are
refused; container whitespace in a pretty-printed listing is
not field text and does not trip the field cap. Use
`parse_list_xml_checked` to get the refusal reason;
`parse_list_xml` returns an empty, truncated-flagged result for a
refused body instead of a silently partial listing.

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
symlink, and `get` opens with `O_NOFOLLOW` semantics. Hard links
are refused the same way (`get`/`head`/`exists`/list require a
single-link regular file), since a hard link can name a file
outside the root just as a symlink can. The root
itself is operator-chosen and may be a symlink. Delete is
idempotent, list is sorted by key and honors prefix plus delimiter
the way S3 does, and etags are the quoted SHA-256 of the content.

The S3 builders apply the same segment rules to keys and to
`Config.prefix` (a single trailing slash stays legal on keys, for
folder markers, and on list prefixes), and the 1024-byte key limit
is checked after the prefix is joined. Dot segments are rejected
even though S3 keys are opaque, because browsers and proxies
normalize them — which could move a presigned URL outside the
prefix it was signed for. The disguised forms are rejected too:
percent-encoded or double-encoded dot/slash/backslash segments
(`%2e%2e%2f`, `..%2f`, `%252e%252e`), overlong UTF-8 escapes
(`%c0%ae`), legacy `%uXXXX` escapes, UTF-7 and modified UTF-7 shifted
sequences (`+AC4ALgAv-` and `&AC4ALgAv-` are both `../`,
including forms spanning a segment boundary), HTML/XML
character references (`&#46;&#46;&#47;`,
`&period;&period;&sol;`, legacy `&amp#46;`, and references a
truncating decoder folds to a dot), backslash octal/hex/unicode escapes
(`\056\056\057`), encoded `;` parameters and
trailing dot/space padding (`..%3b`, `..%20`), `..;` path
parameters, segments ending in a dot or space (`a./b`,
`file.txt.`, which Windows/SMB layers strip to a different
name), and Unicode lookalikes that fold to dots or separators.
A literal percent key stays legal (`100%25`, `a%20b`), as do
ordinary plus/ampersand names (`my+file-name.txt`,
`fish&chips.txt`), and a
list-prefix filter may still end in a dot (`file.`).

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

Local puts are atomic: policy and quota are checked first, the
body is staged in a reserved `.bloodstack-tmp-*` file in the
target directory, synced, and renamed over the target, so a
reader sees the old object or the new one and a refused or
crashed put leaves the old object intact. The staging file is
claimed with `O_CREAT|O_EXCL` and its inode identity is verified
before the rename, so a symlink or hard link planted at the
staging name is never followed, truncated, or renamed over the
target. `LocalStore` carries
the same `max_object_bytes` cap (enforced on get/head too, so an
oversize file is never read whole into memory), optional
`max_total_bytes` / `max_objects` tenant quota checked before
the write under an exclusive advisory lock held across check +
stage + rename (so concurrent puts, including replace races on
one key, cannot spend the same headroom twice), and a
`max_list_objects` listing bound (default 10000; 0 disables)
past which listing fails explicitly instead of returning a
partial result. `list_objects_page(prefix, delimiter, max_keys,
continuation_token)` pages a listing S3-style. A quota-lock
sentinel planted as a symlink/hard link/directory is
refused before locking, its dev/inode identity is pinned
across the lock and re-verified before the rename/remove
and before release (a sentinel swapped or deleted under
the lock fails the operation closed), the joined prefix + key length is
capped at 1024 bytes, `.bloodstack-*` store prefixes are
reserved like key segments, including case/width/zero-width
aliases of the reserved names (`.BLOODSTACK-QUOTA` cannot
address the sentinel on a case-insensitive filesystem). Set `page_token_secret` (at least
16 characters) to make continuation tokens HMAC-signed and bound to their
prefix/delimiter, so forged or cross-prefix tokens are refused
instead of silently skipping entries. Put options are persisted
in a reserved `.bloodstack-meta-*` sidecar next to the object
(content type, cache control, storage class, disposition, user
metadata, size, etag), so head/list report what put stored --
head is a stat plus that small bounded sidecar read, never a
whole-body read+hash -- and an explicit type is preserved
(active types still downgraded unless explicitly allowed).
Local segments must fit 255 bytes, must not contain `:`
(NTFS alternate data streams) or be Windows reserved device
names (`CON`, `NUL`, `COM1`, ...), and a key/prefix differing
from an existing sibling only by case is refused, so tenant
boundaries hold on case-folding filesystems too. Listing
prunes subtrees outside the requested prefix.

## Limits

- Single-part uploads only; there is no multipart builder yet.
- Builders stop at the request: no transport, retries, or redirect
  handling. Feed `Request` to your HTTP client and parse responses
  with the helpers above.
- Plain presigned URLs sign `host` only and cannot be revoked
  per-URL; the bounded PUT/POST variants above are the upload
  path for untrusted holders. Replay within the expiry window
  can still overwrite the same key, hence the one-time-key rule.
- Local etags are SHA-256 based rather than MD5 based. A
  foreign object placed in the root without a sidecar (or whose
  size no longer matches its sidecar) falls back to a bounded
  read+hash on head and a safe extension guess for its type.
- Local quota is locked against concurrent writers using this
  driver; writers that bypass it are not bound, and a
  quota-checked put fails closed if the store already exceeds
  `max_list_objects`. The active-
  content body sniff can downgrade a text file that merely
  mentions `<script>`/`<svg>`/`<html>` early on;
  `allow_active_content` is the explicit override.
- Local symlink checks are check-then-use for intermediate
  directories: an attacker who can rename a directory inside the
  root between the check and the operation could still redirect
  it (the `Fs` capability has no descriptor-relative mutation).
  Keep the root writable only by the service account.

## Development

```bash
blood check
blood test    # 61 tests, including published SigV4 vectors
cd examples && blood run     # example: signed requests, presigned URL, local driver
```

Requires Blood 0.0.28+. Blood is pre-alpha; APIs may change with the
language.

## License

MIT.
