#!/usr/bin/env bash
# Real-client integration test against the local mock S3 server.
# The mock verifies every SigV4 signature independently; this
# script also proves a wrong secret is rejected, a redirect to a
# metadata address is refused (never followed), and chunked
# responses parse. Loopback only; no external network.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BLOOD_BIN="${BLOOD_BIN:-blood}"
TMP="$(mktemp -d)"
PIDS=()
cleanup() {
    for pid in "${PIDS[@]:-}"; do
        kill "$pid" 2>/dev/null || true
    done
    rm -rf "$TMP"
}
trap cleanup EXIT

start_mock() {
    local name="$1"
    shift
    env "$@" python3 "$ROOT/scripts/mock_s3.py" \
        --port-file "$TMP/$name.port" >"$TMP/$name.log" 2>&1 &
    PIDS+=($!)
    local i=0
    while [ ! -s "$TMP/$name.port" ]; do
        i=$((i + 1))
        if [ "$i" -gt 100 ]; then
            echo "mock $name did not start" >&2
            cat "$TMP/$name.log" >&2
            exit 1
        fi
        sleep 0.1
    done
    STARTED_PORT="$(cat "$TMP/$name.port")"
}

run_client() {
    local port="$1"
    shift
    env BLOODSTACK_STORAGE_MOCK_ENDPOINT="http://127.0.0.1:$port" "$@" \
        "$BLOOD_BIN" run "$ROOT/examples"
}

start_mock plain
PORT="$STARTED_PORT"
OUT="$(run_client "$PORT")"
echo "$OUT"
grep -q "MOCK CLIENT OK" <<<"$OUT"
grep -q "VERIFIED POST /photos/cats/big.bin?uploads=" "$TMP/plain.log"
grep -q "VERIFIED PUT /photos/cats/big.bin?partNumber=1" "$TMP/plain.log"
grep -q "VERIFIED POST /photos/cats/big.bin?uploadId=" "$TMP/plain.log"
echo "PASS mock sigv4 + multipart verified"

if run_client "$PORT" \
    BLOODSTACK_STORAGE_MOCK_SECRET="wrong-secret-wrong-secret" \
    >"$TMP/wrong.out" 2>&1; then
    echo "wrong secret unexpectedly succeeded" >&2
    exit 1
fi
grep -q "FAIL put" "$TMP/wrong.out"
echo "PASS wrong secret rejected"

start_mock redirect MOCK_REDIRECT=1
RPORT="$STARTED_PORT"
if run_client "$RPORT" >"$TMP/redirect.out" 2>&1; then
    echo "redirect unexpectedly succeeded" >&2
    exit 1
fi
grep -q "redirect refused" "$TMP/redirect.out"
echo "PASS redirect refused"

start_mock chunked MOCK_CHUNKED=1
CPORT="$STARTED_PORT"
OUT="$(run_client "$CPORT")"
grep -q "MOCK CLIENT OK" <<<"$OUT"
echo "PASS chunked responses"

start_mock failpart MOCK_FAIL_PART=2
if run_client "$STARTED_PORT" >"$TMP/failpart.out" 2>&1; then
    echo "injected part failure unexpectedly succeeded" >&2
    exit 1
fi
grep -q "FAIL multipart" "$TMP/failpart.out"
grep -q "VERIFIED DELETE /photos/cats/big.bin?uploadId=" "$TMP/failpart.log"
echo "PASS abort on part failure"

start_mock completeerr MOCK_COMPLETE_ERROR=1
if run_client "$STARTED_PORT" >"$TMP/completeerr.out" 2>&1; then
    echo "complete-error unexpectedly succeeded" >&2
    exit 1
fi
grep -q "FAIL multipart" "$TMP/completeerr.out"
grep -q "VERIFIED DELETE /photos/cats/big.bin?uploadId=" "$TMP/completeerr.log"
echo "PASS http-200 complete error refused and aborted"

if command -v openssl >/dev/null 2>&1; then
    openssl req -x509 -newkey rsa:2048 -nodes -days 1 \
        -keyout "$TMP/ca.key" -out "$TMP/ca.crt" \
        -subj "/CN=bloodstack-storage mock CA" \
        -addext "basicConstraints=critical,CA:TRUE" \
        -addext "keyUsage=critical,keyCertSign,cRLSign" \
        >/dev/null 2>&1
    openssl req -newkey rsa:2048 -nodes \
        -keyout "$TMP/tls.key" -out "$TMP/tls.csr" \
        -subj "/CN=127.0.0.1" >/dev/null 2>&1
    printf "subjectAltName=IP:127.0.0.1,DNS:localhost\nextendedKeyUsage=serverAuth\n" > "$TMP/tls.ext"
    openssl x509 -req -in "$TMP/tls.csr" -CA "$TMP/ca.crt" \
        -CAkey "$TMP/ca.key" -CAcreateserial -days 1 \
        -extfile "$TMP/tls.ext" -out "$TMP/tls.crt" >/dev/null 2>&1
    start_mock tls MOCK_TLS_CERT="$TMP/tls.crt" MOCK_TLS_KEY="$TMP/tls.key"
    OUT="$(env BLOODSTACK_STORAGE_MOCK_ENDPOINT="https://127.0.0.1:$STARTED_PORT" \
        BLOODSTACK_STORAGE_MOCK_TLS_ROOT="$TMP/ca.crt" \
        "$BLOOD_BIN" run "$ROOT/examples")"
    grep -q "MOCK CLIENT OK" <<<"$OUT"
    echo "PASS tls client with pinned root"
else
    echo "SKIP tls client (openssl not available)"
fi

echo "MOCK S3 TEST OK"
