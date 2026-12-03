#!/bin/sh
# Sunshine Store installer for Linux systems that are not based on Arch (Debian, Ubuntu, Fedora, openSUSE...).
#
#   curl -fsSL https://raw.githubusercontent.com/tak0dan/sunshine-store/main/install.sh | sh
#
# It installs UNI (which finds this system's package managers), then the store (window and terminal) on top.
# Running it again updates both, and detects the package managers again.
# A new version is prepared beside the old one and switched in only when ready, so a failed or interrupted update leaves the
# previous one working. An older release never replaces a newer one unless SUNSTORE_ALLOW_DOWNGRADE=1.
# Once a day the store looks for a newer release and says so (SUNSTORE_NO_UPDATE_CHECK=1: do not set
# that up, now and on later updates; =0 sets it up again. The setting "Look for updates" silences it too).
# Set SUNSTORE_REF to install another branch or tag; UNI_SOURCE / SUNSTORE_SOURCE install from folders.

main() {
    set -eu
    ref=${SUNSTORE_REF:-}
    data=${XDG_DATA_HOME:-$HOME/.local/share}
    venv=$data/uni/venv
    app=$data/sunshine-store/app
    bin=$HOME/.local/bin
    # Termux (Android): the terminal store only. There is no PyQt6 to install there, and no desktop.
    termux=
    case ${PREFIX:-} in *com.termux*) termux=1; bin=$PREFIX/bin ;; esac
    toolkits="PyQt6 textual rich"
    [ -z "$termux" ] || toolkits="textual rich"
    say() { printf '==> %s\n' "$*"; }
    die() { printf 'error: %s\n' "$*" >&2; exit 1; }
    fetch() {   # fetch ADDRESS FILE
        if command -v curl >/dev/null 2>&1; then curl -fsSL "$1" -o "$2"
        elif command -v wget >/dev/null 2>&1; then wget -qO "$2" "$1"
        else die "curl or wget is needed"; fi
    }

    work=$(mktemp -d)
    staged= kept= committed= previous=
    cleanup() {
        rm -rf "$work"
        # stopped between the two renames of the switch: put the previous store back
        if [ -z "$committed" ] && [ -n "$previous" ] && [ ! -e "$app" ] && [ ! -L "$app" ]; then mv "${app%/app}/$previous" "$app"; fi
        if [ -z "$committed" ] && [ -n "$staged" ]; then rm -rf "$staged"; fi
        if [ -n "$kept" ]; then restore_engine; fi
    }
    # An older UNI installer changes its environment in place, so that is set aside around it.
    restore_engine() {
        if [ -e "$kept" ] || [ -L "$kept" ]; then
            rm -rf "$venv"
            mv "$kept" "$venv"
            say "The previous UNI installation was put back."
        fi
        kept=
    }
    trap cleanup EXIT
    trap 'exit 130' HUP INT TERM
    # Left over from a run that was killed outright: put it back before anything that can fail.
    if [ -e "$venv.kept" ] || [ -L "$venv.kept" ]; then
        if "$venv/bin/python" -c 'import uni; from PyQt6 import QtCore' >/dev/null 2>&1; then rm -rf "$venv.kept"
        else kept=$venv.kept; restore_engine; fi
    fi
    release_tags() {   # released tags of a repository, from git's own listing (the API has a small anonymous limit)
        fetch "https://github.com/tak0dan/$1/info/refs?service=git-upload-pack" "$work/refs-$1" 2>/dev/null || return 0
        # whole tag names only (v1.2.0-rc1 must not be cut to a v1.2.0 that does not exist), oldest first
        grep -a -o 'refs/tags/[^[:space:]^]*' "$work/refs-$1" | sed 's|refs/tags/||' |
            grep -E '^v?[0-9]+(\.[0-9]+)+$' | awk '{ n = $0; sub(/^v/, "", n); print n, $0 }' | sort -k1,1V | awk '{ print $2 }'
    }

    if [ -z "$ref" ] && [ -z "${SUNSTORE_SOURCE:-}" ]; then   # the newest released store; no version is written here
        ref=$(release_tags sunshine-store | tail -n 1)
        [ -n "$ref" ] || die "could not find the newest store release; set SUNSTORE_REF (for example SUNSTORE_REF=main)"
    fi

    # Once a day: a systemd user timer where there is a user manager, else at each login (XDG autostart).
    update_check() {
        config=${XDG_CONFIG_HOME:-$HOME/.config}
        units=$config/systemd/user
        autostart=$config/autostart/sunshine-store-update.desktop
        # the choice is remembered, so the store's own "Update" button does not bring the check back
        optout=${app%/app}/no-update-check
        case ${SUNSTORE_NO_UPDATE_CHECK-unset} in
            unset) ;;
            ''|0) rm -f "$optout" ;;
            *) : > "$optout" ;;
        esac
        if [ -e "$optout" ] || [ ! -f "$app/updatecheck.py" ]; then
            systemctl --user disable --now sunshine-store-update.timer >/dev/null 2>&1 || true
            rm -f "$units/sunshine-store-update.service" "$units/sunshine-store-update.timer" \
                  "$units/timers.target.wants/sunshine-store-update.timer" "$autostart"
        elif command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
            mkdir -p "$units"
            printf '[Unit]\nDescription=Look for a newer Sunshine Store\n\n[Service]\nType=oneshot\nExecStart="%s" "%s"\n' \
                "$venv/bin/python" "$app/updatecheck.py" > "$units/sunshine-store-update.service"
            printf '[Unit]\nDescription=Look for a newer Sunshine Store once a day\n\n[Timer]\nOnStartupSec=5min\nOnUnitActiveSec=1d\n\n[Install]\nWantedBy=timers.target\n' \
                > "$units/sunshine-store-update.timer"
            rm -f "$autostart"
            { systemctl --user daemon-reload && systemctl --user enable --now sunshine-store-update.timer; } >/dev/null 2>&1 ||
                echo "    the daily update check could not be switched on"
            say "The store looks for a newer release once a day and only tells you"
        else
            mkdir -p "$config/autostart"
            printf '[Desktop Entry]\nType=Application\nName=Sunshine Store update check\nExec="%s" "%s"\nNoDisplay=true\nTerminal=false\n' \
                "$venv/bin/python" "$app/updatecheck.py" > "$autostart"
            say "The store looks for a newer release at each login and only tells you"
        fi
    }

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
    version_of() { sed -n "s/^VERSION *= *[\"']\([0-9][0-9.]*\)[\"'].*/\1/p" "$1" 2>/dev/null | head -n 1; }
    have=$(version_of "$app/app.py") new=$(version_of "$source/src/app.py")
    if [ -n "$have" ] && [ -n "$new" ] && [ -z "${SUNSTORE_ALLOW_DOWNGRADE:-}" ] &&
       [ "$have" != "$new" ] && [ "$(printf '%s\n%s\n' "$have" "$new" | sort -V | tail -n 1)" = "$have" ]; then
        die "Sunshine Store $have is installed, which is newer than $new; set SUNSTORE_ALLOW_DOWNGRADE=1 to go back"
    fi
    at_least() { [ "$(printf '%s\n%s\n' "$2" "${1#v}" | sort -V | head -n 1)" = "$2" ]; }
    newest_uni() {   # the newest released UNI that is new enough; empty when the list cannot be read
        tag=$(release_tags UNI-pkg-manager | tail -n 1)
        if [ -n "$tag" ] && at_least "$tag" "$need"; then echo "$tag"; fi
    }

    say "Installing UNI $need or newer, the package manager the store is built on"
    uni_ref=
    if [ -n "${UNI_SOURCE:-}" ]; then
        cp "$UNI_SOURCE/install.sh" "$work/uni.sh"
    else
        uni_ref=${UNI_REF:-$(newest_uni)}
        uni_ref=${uni_ref:-v$need}                      # the list was unavailable: the oldest release that works
        fetch "https://raw.githubusercontent.com/tak0dan/UNI-pkg-manager/$uni_ref/install.sh" "$work/uni.sh"
    fi
    # What the script says it can do decides, not its version number.
    if ! grep -q '^# uni-installer-features:.*engine-check' "$work/uni.sh" && { [ -e "$venv" ] || [ -L "$venv" ]; }; then
        kept=$venv.kept
        mv "$venv" "$kept"
    fi
    UNI_REF=$uni_ref UNI_EXTRA_PACKAGES=$toolkits UNI_ENGINE_CHECK=$source/src/enginever.py sh "$work/uni.sh"
    [ -x "$venv/bin/python" ] || die "UNI was not installed, so the store cannot be installed either"
    "$venv/bin/python" -c 'import sys; sys.path.insert(0, sys.argv[1]); import enginever, uni
sys.exit(0 if enginever.satisfies(uni.__version__) else 1)' "$source/src" || die "the installed UNI is older than $need"

    imports='import textual, rich'
    [ -n "$termux" ] || imports="import PyQt6.sip; $imports"
    if ! "$venv/bin/python" -c "$imports" >/dev/null 2>&1; then     # only after an older UNI installer
        say "Installing the interface toolkits ($toolkits)"
        "$venv/bin/python" -m pip install --quiet --disable-pip-version-check --upgrade $toolkits
    fi

    # PyQt6 brings Qt itself, but Qt uses a few system libraries that a small installation may not have.
    qt_works() { "$venv/bin/python" -c 'from PyQt6 import QtWidgets' >/dev/null 2>&1; }
    missing_xcb() { ! ldconfig -p 2>/dev/null | grep -q 'libxcb-cursor\.so'; }
    if [ -z "$termux" ] && { ! qt_works || missing_xcb; }; then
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
        elif command -v xbps-install >/dev/null 2>&1; then
            $root xbps-install -S $yes libglvnd libEGL glib fontconfig dbus-libs libxkbcommon libxkbcommon-x11 xcb-util-cursor <"$tty" || true
        fi
        qt_works || echo "Qt still cannot load; run this to see which library is missing: $venv/bin/python -c 'from PyQt6 import QtWidgets'"
    fi

    say "Installing Sunshine Store"
    store=${app%/app}
    mkdir -p "$store" "$bin" "$data/applications" "$data/icons/hicolor/256x256/apps"
    staged=$(mktemp -d "$store/app-XXXXXX")
    chmod 755 "$staged"
    cp "$source"/src/*.py "$source/data/sunshine-store.png" "$source/LICENSE" "$staged/"
    if [ -d "$source/src/art" ]; then
        mkdir -p "$staged/art"
        cp "$source"/src/art/*.jpg "$staged/art/"
        if [ -f "$source/src/art/NOTICE" ]; then cp "$source/src/art/NOTICE" "$staged/art/"; fi
    fi
    "$venv/bin/python" -I -m compileall -q "$staged" >/dev/null || die "the downloaded store is damaged"
    # $app is a link that is switched in one step; the previous copy stays until the next update
    if [ -L "$app" ]; then
        previous=$(readlink "$app")
    elif [ -e "$app" ]; then
        previous=app-before-$$
        mv "$app" "$store/$previous"
    fi
    rm -f "$app.new"
    if ! { ln -s "${staged##*/}" "$app.new" && mv -T "$app.new" "$app"; }; then
        [ -e "$app" ] || [ -z "$previous" ] || mv "$store/$previous" "$app"
        die "could not switch to the new version"
    fi
    committed=1
    if [ -n "$kept" ]; then rm -rf "$kept"; kept=; fi
    for dir in "$store"/app-*; do
        case ${dir##*/} in "${staged##*/}"|"${previous##*/}") ;; *) rm -rf "$dir" ;; esac
    done
    window=$app/app.py
    if [ -n "$termux" ]; then
        window=$app/tui.py
    else
        cp "$source/data/sunshine-store.png" "$data/icons/hicolor/256x256/apps/"
        sed "s|^Exec=sunshine-store|Exec=$bin/sunshine-store|" "$source/data/sunshine-store.desktop" > "$data/applications/sunshine-store.desktop"
    fi
    printf '#!/bin/sh\nexec "%s" "%s" "$@"\n' "$venv/bin/python" "$window" > "$bin/sunshine-store"
    if [ -f "$app/tui.py" ]; then
        printf '#!/bin/sh\nexec "%s" "%s" "$@"\n' "$venv/bin/python" "$app/tui.py" > "$bin/sunshine-store-tui"
    else                                    # releases up to 0.9: the terminal store was still part of UNI
        printf '#!/bin/sh\nexec "%s" store "$@"\n' "$venv/bin/uni" > "$bin/sunshine-store-tui"
    fi
    chmod 755 "$bin/sunshine-store" "$bin/sunshine-store-tui"
    # a restrictive umask or a default ACL (or a run through sudo) must not leave files their user cannot read
    chmod -R a+rX "$venv/." "$app/."
    if [ -n "$termux" ]; then
        say "The terminal store is installed (there is no window on Android yet). Type: sunshine-store"
        return 0
    fi
    chmod a+rX "$data/applications/sunshine-store.desktop" "$data/icons/hicolor/256x256/apps/sunshine-store.png"
    update_check

    say "Sunshine Store is installed. Open it from your menu, or type: sunshine-store"
}

main "$@"
