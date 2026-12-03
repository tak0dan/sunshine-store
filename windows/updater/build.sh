#!/bin/sh
# Reproducible build of SunshineStoreSetup.exe in a container; the same source and Go image give the
# same bytes. usage: sh windows/updater/build.sh [output folder, default ./dist]
# Runs the tests first. The result is NOT code-signed.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
store=$(cd "$here/../.." && pwd)
out=${1:-$store/dist}
mkdir -p "$out"
out=$(cd "$out" && pwd)
engine=$(command -v docker || command -v podman) || { echo "docker or podman is needed" >&2; exit 1; }
"$engine" run --rm --memory 2g --name "${CONTAINER_NAME:-sunshine-store-setup-build}" -v "$store:/src:ro" -v "$out:/out" -w /src/windows/updater \
    -e CGO_ENABLED=0 -e GOTOOLCHAIN=local -e GOFLAGS=-buildvcs=false "${GO_IMAGE:-docker.io/library/golang:1.27.4}" sh -ec '
    gofmt -l . | tee /tmp/unformatted; [ ! -s /tmp/unformatted ]
    go vet ./...
    go test ./...
    GOOS=windows GOARCH=amd64 go vet ./...
    GOOS=windows GOARCH=amd64 go build -trimpath -ldflags="-s -w -buildid=" -o /out/SunshineStoreSetup.exe .
    cd /out && sha256sum SunshineStoreSetup.exe > SunshineStoreSetup.exe.sha256
    chown '"$(id -u):$(id -g)"' SunshineStoreSetup.exe SunshineStoreSetup.exe.sha256 2>/dev/null || true'
cat "$out/SunshineStoreSetup.exe.sha256"
