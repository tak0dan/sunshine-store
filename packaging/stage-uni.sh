#!/bin/sh
# usage: stage-uni.sh UNI_DIR ROOT PYTHON_LIB_DIR
# UNI's files for a distribution package: the same set the AUR recipe installs.
set -eu
uni=$1 root=$2 lib=$3
mkdir -p "$root$lib" "$root/usr/bin"
(cd "$uni" && find uni -type f \( -name '*.py' -o -name '*.toml' -o -name '*.json' \) ! -path '*/__pycache__/*') |
    while read -r file; do install -Dm644 "$uni/$file" "$root$lib/$file"; done
printf '#!/usr/bin/python3\nimport sys\nfrom uni.cli import main\nsys.exit(main())\n' > "$root/usr/bin/uni"
chmod 755 "$root/usr/bin/uni"
ln -s uni "$root/usr/bin/sunstore"
ln -s uni "$root/usr/bin/uni-cli"
install -Dm755 "$uni/uni/engine/helper.py" "$root/usr/lib/uni/sunstore-helper"
install -Dm644 "$uni/packaging/io.github.tak0dan.uni.packages.policy" \
    "$root/usr/share/polkit-1/actions/io.github.tak0dan.uni.packages.policy"
install -Dm644 "$uni/packaging/uni-catalog.service" "$root/usr/lib/systemd/user/uni-catalog.service"
install -Dm644 "$uni/packaging/uni-catalog.timer" "$root/usr/lib/systemd/user/uni-catalog.timer"
install -Dm644 "$uni/LICENSE" "$root/usr/share/licenses/uni-pkg/LICENSE"
