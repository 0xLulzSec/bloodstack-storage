# Changelog

All notable changes to this package are documented in this file.
The format follows Keep a Changelog, and versions follow semantic versioning.

## Unreleased

- Library shape for registry listing (bloodbank): removed `entry` from the
  library manifest, declared `caps: []` (smallest true set; see manifest),
  moved the example program to the `examples/` workspace member, and pinned
  the toolchain in `workspace.blood`.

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
