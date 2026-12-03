#!/bin/sh
# Sunshine Store bootstrap for Linux and Android (Termux). Windows has its own: bootstrap.ps1.
#
#   curl -fsSL https://raw.githubusercontent.com/tak0dan/sunshine-store/v0.11.0/bootstrap.sh | sh
#
# It looks at the system and its tools, says what it is going to do, asks, installs only the tools the
# installation itself needs, and then hands over: to the AUR on Arch-based systems, to this release's
# install.sh everywhere else. SUNSTORE_YES=1 answers yes (for installations nobody is watching).
#
# Everything is inside one { } group that the shell has to read to the end before it runs any of it,
# so a download that was cut off runs nothing.

{
sunshine_bootstrap() {
    set -eu
    release=v0.11.0      # this release; tests/test_packaging.py keeps it equal to VERSION in src/app.py
    raw=https://raw.githubusercontent.com/tak0dan/sunshine-store
    aur=https://aur.archlinux.org/sunshine-store.git
    say() { printf '==> %s\n' "$*"; }
    die() { printf 'error: %s\n' "$*" >&2; exit 1; }
    has() { command -v "$1" >/dev/null 2>&1; }

    # ---- which system
    kernel=$(uname -s 2>/dev/null) || kernel=unknown
    case $kernel in
        Linux) ;;
        Darwin) die "Sunshine Store does not run on macOS yet: macOS support has not been built. Nothing was changed." ;;
        MINGW*|MSYS*|CYGWIN*|Windows*)
            die "on Windows use PowerShell: irm $raw/$release/bootstrap.ps1 | iex" ;;
        *) die "Sunshine Store supports Linux, Android (Termux) and Windows, not $kernel. Nothing was changed." ;;
    esac
    ids=$( . "${OS_RELEASE:-/etc/os-release}" 2>/dev/null && printf '%s %s' "${ID:-}" "${ID_LIKE:-}" ) || ids=
    name=$( . "${OS_RELEASE:-/etc/os-release}" 2>/dev/null && printf '%s' "${PRETTY_NAME:-${ID:-}}" ) || name=
    base=
    case ${PREFIX:-} in
        *com.termux*) base=pkg name="Android (Termux)" ;;
        *)  [ -z "${ANDROID_ROOT:-}" ] || [ -z "${ANDROID_DATA:-}" ] || die "on Android, install Termux and run this inside it." ;;
    esac
    if [ -z "$base" ]; then
        for id in $ids; do                  # the same table as UNI's installer: the base decides, not a stray command
            case $id in
                arch) base=pacman ;;
                debian|ubuntu) base=apt ;;
                fedora|rhel|centos) base=dnf ;;
                suse|sles|opensuse*) base=zypper ;;
                void) base=xbps ;;
            esac
            [ -n "$base" ] && break
        done
    fi
    if [ -z "$base" ]; then
        if has apt-get; then base=apt; elif has dnf; then base=dnf; elif has zypper; then base=zypper
        elif has xbps-install; then base=xbps
        else die "no supported package manager found (apt, dnf, zypper, xbps, pacman or Termux's pkg) on ${name:-this system}. Nothing was changed."; fi
    fi
    if [ "$(id -u)" = 0 ] && [ -n "${SUDO_USER:-}" ] && [ "${SUDO_USER:-}" != root ]; then
        die "run this without sudo: the store is installed for your user, and asks for a password only when it needs one."
    fi
    say "System: ${name:-unknown Linux} (package manager: $base)"

    # ---- which tools
    missing=
    want() { missing="$missing $*"; }
    if [ "$base" = pacman ]; then
        helper=
        if has paru; then helper=paru; elif has yay; then helper=yay; fi
        if [ -z "$helper" ]; then
            [ "$(id -u)" != 0 ] || die "building from the AUR does not work as root; run this as your user."
            has git || want git
            pacman -Qq base-devel >/dev/null 2>&1 || want base-devel
            say "AUR helper: none (the package is built with makepkg)"
        else
            say "AUR helper: $helper"
        fi
    else
        has curl || has wget || want curl
        if [ "$base" != pkg ] && [ ! -s /etc/ssl/certs/ca-certificates.crt ] && [ ! -s /etc/pki/tls/certs/ca-bundle.crt ] &&
           [ ! -s /etc/ssl/ca-bundle.pem ]; then want ca-certificates; fi
        has tar || want tar
        has gzip || want gzip
        has sed || want sed
        has awk || want gawk
        has grep || want grep
        { has sort && has mktemp; } || want coreutils
    fi
    as_root=
    if [ "$base" != pkg ] && [ "$(id -u)" != 0 ]; then
        as_root=sudo
        has sudo || [ -z "$missing" ] || die "sudo is not installed. As root, install:$missing - then run this again."
    fi

    # ---- say it, then ask
    [ -z "$missing" ] || say "Missing tools, to be installed with $base:$missing"
    if [ "$base" = pacman ]; then
        say "Plan: install the sunshine-store package from the AUR (the AUR provides its current release)"
    else
        say "Plan: install Sunshine Store $release for your user; its installer asks before adding system packages (Python and the like)"
    fi
    # "curl | sh" leaves no keyboard on standard input, so the question goes to the terminal
    tty=
    if (: </dev/tty) 2>/dev/null; then tty=/dev/tty; fi
    if [ -z "${SUNSTORE_YES:-}" ]; then
        [ -n "$tty" ] || die "there is no terminal to ask on. Nothing was changed. To go ahead unattended, set SUNSTORE_YES=1."
        printf 'Continue? [y/N] ' >"$tty"
        answer=
        read -r answer <"$tty" || answer=
        case $answer in
            y|Y|yes|Yes|YES) ;;
            *) say "Nothing was changed."; exit 0 ;;
        esac
    fi
    input=${tty:-/dev/null}
    yes=; quiet=; noconfirm=
    if [ -n "${SUNSTORE_YES:-}" ]; then yes=-y; quiet=--non-interactive; noconfirm=--noconfirm; input=/dev/null; fi

    # $missing, $as_root and the yes flags are split into words on purpose
    if [ -n "$missing" ]; then
        case $base in
            pacman) $as_root pacman -S --needed $noconfirm $missing <"$input" ;;
            apt)    $as_root apt-get update && $as_root apt-get install $yes $missing <"$input" ;;
            dnf)    $as_root dnf install $yes $missing <"$input" ;;
            zypper) $as_root zypper $quiet install $missing <"$input" ;;
            xbps)   $as_root xbps-install -S $yes $missing <"$input" ;;
            pkg)    pkg install $yes $missing <"$input" ;;
        esac || die "the missing tools could not be installed:$missing"
    fi

    work=$(mktemp -d)
    trap 'rm -rf "$work"' EXIT
    trap 'exit 130' HUP INT TERM

    if [ "$base" = pacman ]; then
        if [ -n "$helper" ]; then
            "$helper" -S --needed $noconfirm sunshine-store <"$input"
        else
            git clone --quiet --depth 1 "$aur" "$work/sunshine-store"
            (cd "$work/sunshine-store" && makepkg -si $noconfirm <"$input")
        fi
        say "Sunshine Store is installed. Open it from your menu, or type: sunshine-store"
        return 0
    fi

    ref=${SUNSTORE_REF:-$release}
    if [ -n "${SUNSTORE_SOURCE:-}" ]; then
        cp "$SUNSTORE_SOURCE/install.sh" "$work/install.sh"
    else
        say "Downloading the installer of $ref"
        if has curl; then curl -fsSL --proto '=https' --proto-redir '=https' "$raw/$ref/install.sh" -o "$work/install.sh"
        else wget -qO "$work/install.sh" "$raw/$ref/install.sh"; fi || die "could not download the installer. Nothing of the store was changed."
    fi
    # a cut-off answer or a sign-in page must not run
    [ "$(head -c 2 "$work/install.sh")" = '#!' ] && [ "$(tail -n 1 "$work/install.sh")" = 'main "$@"' ] ||
        die "the download is not a complete installer. Nothing of the store was changed."
    if [ -n "${SUNSTORE_YES:-}" ]; then export UNI_YES=1; fi
    SUNSTORE_REF=$ref sh "$work/install.sh" </dev/null
}

sunshine_bootstrap "$@"
}
