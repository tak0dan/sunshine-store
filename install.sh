#!/bin/sh
# Sunshine Store installer for Linux systems that are not based on Arch (Debian, Ubuntu, Fedora, openSUSE...).
#
#   curl -fsSL https://raw.githubusercontent.com/tak0dan/sunshine-store/main/install.sh | sh
#
# It installs UNI (which finds this system's package managers), then the store (window and terminal) on top.
# Running it again updates both, and detects the package managers again.
# Set SUNSTORE_REF to install another branch or tag; UNI_SOURCE / SUNSTORE_SOURCE install from folders.

main() {
    set -eu
    ref=${SUNSTORE_REF:-}
    data=${XDG_DATA_HOME:-$HOME/.local/share}
    venv=$data/uni/venv
    app=$data/sunshine-store/app
    bin=$HOME/.local/bin
    say() { printf '==> %s\n' "$*"; }
    die() { printf 'error: %s\n' "$*" >&2; exit 1; }
    fetch() {   # fetch ADDRESS FILE
        if command -v curl >/dev/null 2>&1; then curl -fsSL "$1" -o "$2"
        elif command -v wget >/dev/null 2>&1; then wget -qO "$2" "$1"
        else die "curl or wget is needed"; fi
    }

    work=$(mktemp -d)
    trap 'rm -rf "$work"' EXIT
    release_tags() {   # released tags of a repository, from git's own listing (the API has a small anonymous limit)
        fetch "https://github.com/tak0dan/$1/info/refs?service=git-upload-pack" "$work/refs-$1" 2>/dev/null || return 0
        # whole tag names only (v1.2.0-rc1 must not be cut to a v1.2.0 that does not exist), oldest first
        grep -a -o 'refs/tags/[^[:space:]^]*' "$work/refs-$1" | sed 's|refs/tags/||' |
            grep -E '^v?[0-9]+(\.[0-9]+)+$' | awk '{ n = $0; sub(/^v/, "", n); print n, $0 }' | sort -k1,1V | awk '{ print $2 }'
    }

    if [ -z "$ref" ]; then          # the newest released store; no version is written in this script
        ref=$(release_tags sunshine-store | tail -n 1)
        [ -n "$ref" ] || die "could not find the newest store release; set SUNSTORE_REF (for example SUNSTORE_REF=main)"
    fi

    say "Getting Sunshine Store"
    source=${SUNSTORE_SOURCE:-}
    if [ -z "$source" ]; then
        fetch "https://github.com/tak0dan/sunshine-store/archive/$ref.tar.gz" "$work/store.tar.gz"
        mkdir "$work/store"
        tar -xzf "$work/store.tar.gz" -C "$work/store" --strip-components=1
        source=$work/store
    fi
    [ -f "$source/src/app.py" ] || die "no store found in $source"
    # The store says which engine it needs; nothing about the engine's version is written here.
    need=$(sed -n 's/^MINIMUM = "v\{0,1\}\([0-9][0-9.]*\)".*/\1/p' "$source/src/enginever.py")
    [ -n "$need" ] || die "this copy of the store does not say which UNI it needs"
    at_least() { [ "$(printf '%s\n%s\n' "$2" "${1#v}" | sort -V | head -n 1)" = "$2" ]; }
    newest_uni() {   # the newest released UNI that is new enough; empty when the list cannot be read
        tag=$(release_tags UNI-pkg-manager | tail -n 1)
        if [ -n "$tag" ] && at_least "$tag" "$need"; then echo "$tag"; fi
    }

    say "Installing UNI $need or newer, the package manager the store is built on"
    if [ -n "${UNI_SOURCE:-}" ]; then
        sh "$UNI_SOURCE/install.sh"
    else
        uni_ref=${UNI_REF:-$(newest_uni)}
        uni_ref=${uni_ref:-v$need}                      # the list was unavailable: the oldest release that works
        fetch "https://raw.githubusercontent.com/tak0dan/UNI-pkg-manager/$uni_ref/install.sh" "$work/uni.sh"
        UNI_REF=$uni_ref sh "$work/uni.sh"
    fi
    [ -x "$venv/bin/python" ] || die "UNI was not installed, so the store cannot be installed either"
    "$venv/bin/python" -c 'import sys; sys.path.insert(0, sys.argv[1]); import enginever, uni
sys.exit(0 if enginever.satisfies(uni.__version__) else 1)' "$source/src" || die "the installed UNI is older than $need"

    say "Installing the interface toolkits (PyQt6 for the window, textual for the terminal)"
    "$venv/bin/python" -m pip install --quiet --disable-pip-version-check --upgrade PyQt6 textual rich

    # PyQt6 brings Qt itself, but Qt uses a few system libraries that a small installation may not have.
    qt_works() { "$venv/bin/python" -c 'from PyQt6 import QtWidgets' >/dev/null 2>&1; }
    missing_xcb() { ! ldconfig -p 2>/dev/null | grep -q 'libxcb-cursor\.so'; }
    if ! qt_works || missing_xcb; then
        say "Installing the system libraries the window needs"
        if [ "$(id -u)" = 0 ]; then root=; else root=sudo; fi
        if (: </dev/tty) 2>/dev/null; then tty=/dev/tty; else tty=/dev/stdin; fi
        yes=; quiet=
        if [ -n "${UNI_YES:-}" ]; then yes=-y; quiet=--non-interactive; tty=/dev/null; fi
        if command -v apt-get >/dev/null 2>&1; then
            $root apt-get install $yes libgl1 libegl1 libglib2.0-0 libfontconfig1 libdbus-1-3 libxkbcommon0 libxkbcommon-x11-0 libxcb-cursor0 <"$tty" || true
        elif command -v dnf >/dev/null 2>&1; then
            $root dnf install $yes libglvnd-glx libglvnd-egl glib2 fontconfig dbus-libs libxkbcommon libxkbcommon-x11 xcb-util-cursor <"$tty" || true
        elif command -v zypper >/dev/null 2>&1; then
            $root zypper $quiet install Mesa-libGL1 Mesa-libEGL1 libglib-2_0-0 libgthread-2_0-0 fontconfig libdbus-1-3 libxkbcommon0 libxkbcommon-x11-0 libxcb-cursor0 <"$tty" || true
        fi
        qt_works || echo "Qt still cannot load; run this to see which library is missing: $venv/bin/python -c 'from PyQt6 import QtWidgets'"
    fi

    say "Installing Sunshine Store"
    rm -rf "$app"
    mkdir -p "$app" "$bin" "$data/applications" "$data/icons/hicolor/256x256/apps"
    cp "$source"/src/*.py "$source/data/sunshine-store.png" "$source/LICENSE" "$app/"
    if [ -d "$source/src/art" ]; then
        mkdir -p "$app/art"
        cp "$source"/src/art/*.jpg "$app/art/"
        if [ -f "$source/src/art/NOTICE" ]; then cp "$source/src/art/NOTICE" "$app/art/"; fi
    fi
    cp "$source/data/sunshine-store.png" "$data/icons/hicolor/256x256/apps/"
    sed "s|^Exec=sunshine-store|Exec=$bin/sunshine-store|" "$source/data/sunshine-store.desktop" > "$data/applications/sunshine-store.desktop"
    printf '#!/bin/sh\nexec "%s" "%s" "$@"\n' "$venv/bin/python" "$app/app.py" > "$bin/sunshine-store"
    if [ -f "$app/tui.py" ]; then
        printf '#!/bin/sh\nexec "%s" "%s" "$@"\n' "$venv/bin/python" "$app/tui.py" > "$bin/sunshine-store-tui"
    else                                    # releases up to 0.9: the terminal store was still part of UNI
        printf '#!/bin/sh\nexec "%s" store "$@"\n' "$venv/bin/uni" > "$bin/sunshine-store-tui"
    fi
    chmod 755 "$bin/sunshine-store" "$bin/sunshine-store-tui"
    # a restrictive umask or a default ACL (or a run through sudo) must not leave files their user cannot read
    chmod -R a+rX "$venv" "$app" "$data/applications/sunshine-store.desktop" "$data/icons/hicolor/256x256/apps/sunshine-store.png"

    say "Sunshine Store is installed. Open it from your menu, or type: sunshine-store"
}

main "$@"
