# Examples

`blood run` in the package root runs `main.blood`: it signs a PUT, a
presigned GET URL, and a ListObjects V2 request against an example
S3-compatible endpoint with a fixed clock, then runs put/list/get
against the local filesystem driver in an in-memory filesystem.

To try a real endpoint, copy the `Config` from `main.blood`, set your
endpoint, bucket, and credentials, pass your current epoch time, and
send the returned `Request` (method, URL, headers, body) with your
HTTP client.
