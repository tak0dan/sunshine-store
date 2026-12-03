#!/bin/sh
# Runs inside a Debian container (tools/build-packages.sh): builds uni-pkg and sunshine-store .deb files.
# usage: build.sh STORE_DIR UNI_DIR OUT_DIR   (needs STORE_VERSION, UNI_VERSION, UNI_MINIMUM, PKGREL)
#
# The distributions' own PyQt6, rich and rapidfuzz are used. textual is the exception: Ubuntu 24.04 ships
# 0.1.13, far too old, so this one pure-Python wheel (MIT) is fetched HERE, at build time, checked against
# the hash below, and shipped inside the package. Installing the .deb downloads nothing by itself.
set -eu
umask 022
store=$1 uni=$2 out=$3
here=$store/packaging
textual=2.1.2
textual_url=https://files.pythonhosted.org/packages/py3/t/textual/textual-$textual-py3-none-any.whl
textual_sha256=95f37f49e930838e721bba8612f62114d410a3019665b6142adabc14c2fb9611
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

python3 -c 'import sys, urllib.request; urllib.request.urlretrieve(sys.argv[1], sys.argv[2])' "$textual_url" "$work/textual.whl"
echo "$textual_sha256  $work/textual.whl" | sha256sum -c - >/dev/null

control() {   # control ROOT NAME VERSION DESCRIPTION, extra fields on standard input
    mkdir -p "$1/DEBIAN"
    {
        printf 'Package: %s\nVersion: %s-%s\nArchitecture: all\nSection: admin\nPriority: optional\n' "$2" "$3" "$PKGREL"
        printf 'Maintainer: tak0dan <200241398+tak0dan@users.noreply.github.com>\n'
        printf 'Homepage: https://github.com/tak0dan/sunshine-store\n'
        printf 'Installed-Size: %s\n' "$(du -sk --exclude=DEBIAN "$1" | cut -f1)"
        cat
        printf 'Description: %s\n' "$4"
    } > "$1/DEBIAN/control"
}
bytecode() {  # bytecode ROOT DIR...: compiled on the target by its own Python, and removed again with the package
    root=$1; shift
    printf '#!/bin/sh\nset -e\numask 022\n[ "$1" != configure ] || python3 -m compileall -q %s >/dev/null || true\n' "$*" > "$root/DEBIAN/postinst"
    printf '#!/bin/sh\nset -e\nfor d in %s; do [ ! -d "$d" ] || find "$d" -depth -type d -name __pycache__ -exec rm -rf {} +; done\n' "$*" > "$root/DEBIAN/prerm"
    chmod 755 "$root/DEBIAN/postinst" "$root/DEBIAN/prerm"
}
build() {     # build ROOT NAME VERSION
    chmod -R u=rwX,go=rX "$1"     # whatever the builder's umask or ACLs were
    dpkg-deb --root-owner-group --build "$1" "$out/${2}_${3}-${PKGREL}_all.deb" >/dev/null
}

root=$work/uni
sh "$here/stage-uni.sh" "$uni" "$root" /usr/lib/python3/dist-packages
install -Dm644 "$uni/LICENSE" "$root/usr/share/doc/uni-pkg/copyright"
control "$root" uni-pkg "$UNI_VERSION" "UNI package manager: one engine for native package managers and extra sources" <<END
Depends: python3 (>= 3.11), python3-rapidfuzz (>= 3), python3-rich (>= 13), pkexec, polkitd, libarchive-tools
Recommends: python3-pip, npm
Suggests: flatpak, snapd, wine
END
bytecode "$root" /usr/lib/python3/dist-packages/uni
build "$root" uni-pkg "$UNI_VERSION"

root=$work/store
make -s -C "$store" DESTDIR="$root" PREFIX=/usr install package-extras
python3 -m zipfile -e "$work/textual.whl" "$root/usr/lib/sunshine-store/vendor"
{
    cat "$store/LICENSE"
    printf '\n\nImages are NOT covered by the GPL: see /usr/share/licenses/sunshine-store/NOTICE-images\n'
    printf 'vendor/textual %s is MIT licensed: see /usr/lib/sunshine-store/vendor/textual-%s.dist-info/\n' "$textual" "$textual"
} > "$work/copyright"
install -Dm644 "$work/copyright" "$root/usr/share/doc/sunshine-store/copyright"
control "$root" sunshine-store "$STORE_VERSION" "App store on top of UNI, as a window and in the terminal" <<END
Depends: python3 (>= 3.11), uni-pkg (>= $UNI_MINIMUM), python3-pyqt6, python3-rich (>= 13.3.3), python3-markdown-it, python3-mdit-py-plugins, python3-linkify-it, python3-platformdirs, python3-typing-extensions
Recommends: qt6-wayland, qt6-svg-plugins | libqt6svg6, qt6-image-formats-plugins, libnotify-bin, fonts-noto-color-emoji
Suggests: flatpak, snapd, fonts-inter
END
bytecode "$root" /usr/lib/sunshine-store
build "$root" sunshine-store "$STORE_VERSION"
