#!/bin/sh
# Build the .deb and .rpm release assets in containers. Every version is read from the sources.
#
#   sh tools/build-packages.sh UNI_DIR [output folder, default ./dist]
#
# UNI_DIR is a checkout of the UNI release to ship (a release tag). FEDORA="44 45" chooses the Fedora
# releases, PKGREL the package revision. Needs docker or podman. The packages are not signed.
set -eu
store=$(cd "$(dirname "$0")/.." && pwd)
uni=$(cd "${1:?usage: build-packages.sh UNI_DIR [OUT]}" && pwd)
out=${2:-$store/dist}
mkdir -p "$out"
out=$(cd "$out" && pwd)
engine=$(command -v docker || command -v podman) || { echo "docker or podman is needed" >&2; exit 1; }

store_version=$(sed -n 's/^VERSION = "\([0-9.]*\)".*/\1/p' "$store/src/app.py")
uni_version=$(sed -n 's/^__version__ = "\([0-9.]*\)".*/\1/p' "$uni/uni/__init__.py")
uni_minimum=$(sed -n 's/^MINIMUM = "\([0-9.]*\)".*/\1/p' "$store/src/enginever.py")
[ -n "$store_version" ] && [ -n "$uni_version" ] && [ -n "$uni_minimum" ] || { echo "a version could not be read from the sources" >&2; exit 1; }
[ "$(printf '%s\n%s\n' "$uni_minimum" "$uni_version" | sort -V | head -n 1)" = "$uni_minimum" ] ||
    { echo "UNI $uni_version is older than the $uni_minimum this store needs" >&2; exit 1; }
pkgrel=${PKGREL:-1}
epoch=${SOURCE_DATE_EPOCH:-$(git -C "$store" log -1 --format=%ct)}

run() {     # run IMAGE SCRIPT
    "$engine" run --rm --memory 2g --name "${CONTAINER_NAME:-sunshine-store-pkg-build}" \
        -v "$store:/store:ro" -v "$uni:/uni:ro" -v "$out:/out" \
        -e STORE_VERSION="$store_version" -e UNI_VERSION="$uni_version" -e UNI_MINIMUM="$uni_minimum" \
        -e PKGREL="$pkgrel" -e SOURCE_DATE_EPOCH="$epoch" -e OWNER="$(id -u):$(id -g)" "$1" sh -euc "$2"
}

echo "==> Sunshine Store $store_version, UNI $uni_version"
run "${DEBIAN_IMAGE:-docker.io/library/debian:trixie}" '
    apt-get update -qq && apt-get install -y -qq --no-install-recommends make python3 ca-certificates >/dev/null
    sh /store/packaging/deb/build.sh /store /uni /out
    chmod 644 /out/*.deb; chown "$OWNER" /out/*.deb 2>/dev/null || true'
for release in ${FEDORA:-44 45}; do
    run "docker.io/library/fedora:$release" '
        dnf -q -y install rpm-build python3-devel make >/dev/null
        mkdir -p /tmp/src && cp -r /store /tmp/src/store && cp -r /uni /tmp/src/uni
        rpmbuild -bb --quiet --define "_sourcedir /tmp/src" --define "_rpmdir /tmp/rpms" \
            --define "store_version $STORE_VERSION" --define "uni_version $UNI_VERSION" \
            --define "uni_minimum $UNI_MINIMUM" --define "pkgrel $PKGREL" \
            --define "use_source_date_epoch_as_buildtime 1" --define "_buildhost reproducible" \
            /tmp/src/store/packaging/rpm/sunshine-store.spec
        cp /tmp/rpms/noarch/*.rpm /out/
        chmod 644 /out/*.rpm; chown "$OWNER" /out/*.rpm 2>/dev/null || true'
done
(cd "$out" && for f in *.deb *.rpm; do sha256sum "$f" > "$f.sha256"; chmod 644 "$f.sha256"; done && cat ./*.deb.sha256 ./*.rpm.sha256)
