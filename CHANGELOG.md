# Changelog

All notable changes to this package are documented in this file.
The format follows Keep a Changelog, and versions follow semantic versioning.

## [Unreleased]

- Real S3 client and multipart upload (honest-limit lane): signed
  multipart builders/parsers (create/part/complete/abort, bounded
  XML, HTTP-200 `<Error>` complete is a failure), a TCP/TLS
  HTTP/1.1 client (`client_put/get/head/delete/list`,
  `client_upload_multipart` with best-effort abort on failure),
  and SSRF-canonical fail-closed dialing (canonical endpoint
  authority only, every resolved address global unicast or an
  explicit uniform private opt-in, mixed answers refused,
  metadata/link-local always refused, connection pinned to a
  validated address, redirects refused). `scripts/mock-s3-test.sh`
  proves it against a loopback mock that verifies SigV4
  independently. Package caps are now `[.Fs, .Net, .Random]` with
  Blood `tls`/`tls.io`/`tls.awslc` dependencies and a
  `package.lock`. Main (0.1.1 / Blood 0.0.29) integrated into
  `hardening/qc-pass` keeping the pinned CI checkout. Eight tests
  added (69 total).
- Integration repair (ERR-20270101-002): the merge of main into
  `hardening/qc-pass` had dropped five main tests and the stricter
  validation behind them (deep percent/foldable-UTF-8/ignorable
  traversal refusal, active-extension refusal in every presigned
  upload flow plus direct-put downgrade, presign expiry-instant
  bound, download-filename device/ADS rules, numeric-final-label
  hostname refusal at any magnitude, list-prefix trailing
  dot/space final-segment rule, local Windows device/ADS names
  in disguised spellings, planted unaddressable names unlisted,
  delete of a hard link reporting absent). The five tests are
  restored verbatim from main and the validation is grafted back
  without losing the branch work (S3 SigV4 client/multipart,
  sidecar metadata, canonical-field injection guards); 74 tests
  total. `SECURITY.md` private contact is now
  anonymous@rebirth666.com.


- Differential residual round: modified UTF-7 (`&AC4ALgAv-`,
  `&,w8-`), legacy/uppercase `&amp` entity layering
  (`&amp#46;`, `&AMP;#46;`), fullwidth/small-form code units
  reached via UTF-7 or character references (`&#65285;`,
  `&#xfe52;`), Unicode-space entity padding, and numeric
  references a truncating decoder folds to a dot
  (`&#x1002e;`) are refused in keys/prefixes; ordinary
  ampersand names stay legal. Reserved driver-internal names
  now also refuse case/width/zero-width aliases
  (`.BLOODSTACK-QUOTA`, fullwidth dot/hyphen spellings) in
  local keys, prefixes, and listings, so the quota sentinel
  cannot be addressed directly on a case-insensitive or
  width-folding filesystem. One test added.
- Differential round 3: UTF-7 shifted sequences
  (`+AC4ALgAv-` for `../`, including base64 spanning a
  segment boundary and layered `%`/`+`/`&` forms), HTML/XML
  character references (decimal/hex/semicolon-less/named,
  percent-encoded and layered), and backslash octal/hex/
  unicode escapes (`\056\056\057`) are refused in
  keys/prefixes; ordinary plus/ampersand names stay legal.
  The quota-lock sentinel is now claimed with CreateNew
  before locking (`lock_path` does not create it), its
  dev/inode identity is pinned across the lock, a sentinel
  deleted or swapped under the lock fails closed instead of
  being ignored, and identity is re-verified before the
  rename/remove and before release. Two tests added (51
  total).
- Audit residual round (BLOODSTACK-STORAGE-01..09 re-verified
  against the post-audit HEAD; remaining gaps fixed): local put
  options persist in a `.bloodstack-meta-*` sidecar so head is
  stat + bounded sidecar read (no whole-body hash) and
  head/list agree with put on type/metadata; delete refuses
  directories/FIFOs/hard links and pins parent+target identity
  across the unlink, get verifies the path still names the
  inode it read, walk pins directory identity across listing
  and prunes subtrees outside the requested prefix, common-
  prefix dedup is O(1) on the sorted stream; canonical pair
  sorting is merge sort, list-XML field extraction is a single
  bounded pass; local segments refuse `:`/ADS, Windows reserved
  names, >255-byte segments, and case-folding sibling
  collisions; range `end < -1` is refused, public date helpers
  saturate at `MAX_EPOCH`, and `canonical_request` percent-
  encodes control bytes in every field. CI added (pinned
  checkout, ubuntu-24.04, Blood 0.0.28 checksum-verified).

- Audit fix (2026-12-31 report): CRLF/Host/URL injection is
  refused in every S3 builder field (access key, region,
  session token, bucket, endpoint base path, `x-amz-meta-*`
  name/value) and the public `canonical_headers` primitive now
  folds control bytes in values and strips non-token bytes
  from names so it cannot emit an injected header line;
  `LocalStore.put` pins the parent directory dev/inode before
  staging and re-verifies it before and after the rename
  (removing the placed object and failing on a swapped
  parent), on top of the existing symlink/staging-inode
  checks. The residual verify-to-rename race for an attacker
  who can already write inside the root remains documented:
  Fs exposes no descriptor-relative rename.

- Differential round 2: overlong UTF-8 (`%c0%ae`) and legacy
  `%uXXXX` traversal escapes, encoded `;`/trailing dot-space
  padding (`..%3b`, `..%20`, `..%c2%a0`), segments ending in a
  dot or space, and more foldable dot/separator lookalikes are
  refused in keys/prefixes (list-prefix filters may still end
  in a dot). The active-content sniff now covers browser HTML
  tag signatures (`<body`, `<div`, `<form`, `<math`, …) over
  the 1024 bytes browsers sniff, UTF-16 documents, and
  nonstandard active types (`image/svg`, `text/xhtml`,
  ECMAScript spellings); download/disposition filenames refuse
  bidi/zero-width characters. inet_aton endpoint forms
  (`127.1`, `2130706433`, `0x7f000001`) classify as IP
  literals and IPv6 literals are fully validated. XML parsing
  refuses nested markup in leaf fields, empty common prefixes,
  and duplicate error fields, while pretty-printed container
  whitespace no longer trips the field cap. Locally, the
  joined prefix + key length is capped, `.bloodstack-*` store
  prefixes are reserved, and a quota-lock sentinel planted as
  a symlink/hard link is refused. Eight tests added (48
  total), including coverage restored for metadata count,
  joined-key length, credential ASCII, oversize on-disk
  get/head, safe head type, the disabled listing cap, and
  common-prefix page tokens.
- Differential-review hardening: encoded traversal shapes are
  refused in keys/prefixes (percent- and double-encoded
  dot/slash/backslash segments, `..;` path parameters,
  trailing-space dot segments, Unicode foldable dot/separator
  lookalikes; literal percent keys stay legal); presigned
  DELETE is capped at 1 hour like unbounded PUT; access keys
  are held to the provider alphabet (no Authorization-parameter
  injection), secret/session-token/metadata/cache-control values
  must be printable ASCII, content-type parameters are validated
  (token/quoted-string, no POST-policy or form-field injection),
  virtual-host style over an IP endpoint is refused, and the
  signed host is lowercased. List/error XML parsing is now a
  bounded structure-aware parser: phantom elements inside
  comments/CDATA, duplicate fields, control/bidi field content,
  and truncated-without-token listings are refused, entity
  decoding is linear (bare-ampersand quadratic fixed), and
  control/bidi character references are left literal. Local
  staging files are claimed with `O_CREAT|O_EXCL` and
  inode-verified before rename (planted symlink/hard link at
  the staging name is never followed or published), hard-linked
  objects are refused by get/head/exists/list, quota check +
  stage + rename (and delete) run under an exclusive advisory
  lock per tenant base, `.bloodstack-*` names are reserved, and
  `LocalStore.page_token_secret` makes pagination tokens
  HMAC-signed and prefix/delimiter-bound. Negative tests cover
  each refusal (40 tests at that point).
- Storage hardening beyond traversal/symlink: strict bucket
  (S3 DNS rules), region, access-key/secret/session-token, and
  structured endpoint validation (userinfo/query/fragment/dot
  segments refused; plain http only to loopback or with
  `allow_insecure_http`); signing-clock, range, and list
  parameter bounds. Presigned PUT is capped at 1 hour, with new
  bounded `presign_put_limited` (signed content-length/type) and
  `presign_post_upload` (signed POST policy with
  content-length-range) variants plus `presign_get_download`.
  One put policy gate for both drivers: `max_object_bytes`
  (default 100 MiB, 0 opts out), metadata bounds (32 entries,
  2 KB total, no duplicates), storage-class allowlist, and
  active-content (html/svg/js/xhtml by type, extension, or body
  sniff) downgrade to octet-stream + attachment unless
  `allow_active_content` is set; explicit safe content types are
  preserved and `PutOptions.content_type` now defaults to ""
  (unspecified) instead of octet-stream. Local puts are atomic
  (stage + sync + rename, old object survives refused/crashed
  puts), with `max_total_bytes`/`max_objects` quota,
  `max_list_objects` listing bound, `list_objects_page`
  pagination, stat-based head, and get/head size caps. List XML
  parsing is bounded and cursor-based (`parse_list_xml_checked`:
  5 MiB input cap, 1000-entry cap, DTD refused, CDATA/numeric
  entities decoded). Negative tests cover each refusal.

- Traversal/symlink hardening: S3 keys, `Config.prefix`, list
  prefixes, local keys, and `LocalStore.prefix` now reject `.` /
  `..` / empty segments, leading slashes, backslashes, and control
  characters (one trailing slash remains legal on S3 keys and list
  prefixes), and the 1024-byte key limit applies after the prefix
  is joined. The local driver lstat-checks every existing component
  below the root and rejects symlinks instead of following them
  (intermediate, final, dangling, and via the store prefix), never
  lists them, and opens `get` with `O_NOFOLLOW` semantics; the
  operator-chosen root itself may still be a symlink. Negative
  tests cover traversal and symlink escape on MemFs and on the host
  filesystem, with an outside-root sentinel verified untouched.
  `test_caps: [.Fs, .Env]` added for the host-filesystem test; the
  library `caps` remain `[]`.
- Library shape for registry listing (bloodbank): removed `entry` from the
  library manifest, declared `caps: []` (smallest true set; see manifest),
  moved the example program to the `examples/` workspace member, and pinned
  the toolchain in `workspace.blood`.

## [0.1.1] - 2027-01-01

### Changed

- Workspace toolchain pin moved from Blood 0.0.28 to Blood 0.0.29; package patch version bumped for the 0.0.29 retest. SHA256SUMS regenerated (workflow file excluded; it is landed separately).

## [0.1.0] - 2026-12-31

### Added

- SigV4 signing core: URI/query/header canonicalization, credential
  scope, string-to-sign, and the HMAC-SHA256 signing-key chain,
  verified against published SigV4 test vectors.
- Signed S3-compatible request builders for put, get, ranged get,
  head, delete, and ListObjects V2, in path style and virtual-host
  style, with key prefix and session-token support.
- Presigned URL generation for GET, PUT, HEAD, and DELETE.
- ListObjects V2 and error XML response parsing.
- Local filesystem driver with the same put/get/head/delete/list
  shape, prefix and delimiter handling, and traversal-safe keys.
- Runnable example covering both drivers.

Tested with Blood toolchain 0.0.28.
