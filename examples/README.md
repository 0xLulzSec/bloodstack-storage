# Examples

`blood run` in the package root runs `main.blood`: it signs a PUT, a
presigned GET URL, and a ListObjects V2 request against an example
S3-compatible endpoint with a fixed clock, then runs put/list/get
against the local filesystem driver in an in-memory filesystem.

With `BLOODSTACK_STORAGE_MOCK_ENDPOINT` set (for example
`http://127.0.0.1:9000` for a local MinIO, or the loopback mock from
`scripts/mock-s3-test.sh`), the same program instead runs the real
client against that endpoint: put, get, a three-part multipart
upload, get, head, list, delete, and a get that must 404. Bucket,
access key, and secret come from
`BLOODSTACK_STORAGE_MOCK_BUCKET` / `_ACCESS` / `_SECRET`, defaulting
to the published AWS example pair — never point those defaults at a
real account.
