# Built by tools/build-packages.sh, once per Fedora release (python files live under that release's Python).
# Versions come from the sources: --define "store_version ..", "uni_version ..", "uni_minimum ..", "pkgrel ..".
Name:           sunshine-store
Version:        %{store_version}
Release:        %{pkgrel}%{?dist}
Summary:        App store on top of UNI, as a window and in the terminal
# The code is GPL; the images are not.
License:        GPL-3.0-or-later AND LicenseRef-SunshineOS-Images
URL:            https://github.com/tak0dan/sunshine-store
BuildArch:      noarch
BuildRequires:  python3-devel make
Requires:       uni-pkg >= %{uni_minimum}
Requires:       python3-pyqt6 python3-textual python3-rich qt6-qtsvg
Recommends:     qt6-qtwayland qt6-qtimageformats libnotify google-noto-color-emoji-fonts

%description
Sunshine Store draws; UNI does the work: search, every package source, the queue and the privileged helper.
The images shipped with it are not covered by the GPL (SunshineOS Image License).

%package -n uni-pkg
Version:        %{uni_version}
Summary:        UNI package manager: one engine for native package managers and extra sources
License:        GPL-3.0-or-later
URL:            https://github.com/tak0dan/UNI-pkg-manager
Requires:       python3 >= 3.11, python3-rapidfuzz >= 3, python3-rich >= 13, polkit, bsdtar
Recommends:     python3-pip /usr/bin/npm

%description -n uni-pkg
One command line and engine for native package managers and extra sources.

%install
umask 022
sh %{_sourcedir}/store/packaging/stage-uni.sh %{_sourcedir}/uni %{buildroot} %{python3_sitelib}
make -s -C %{_sourcedir}/store DESTDIR=%{buildroot} PREFIX=/usr install package-extras
%py_byte_compile %{python3} %{buildroot}/usr/lib/sunshine-store
install -Dm644 %{_sourcedir}/store/LICENSE %{buildroot}/usr/share/licenses/sunshine-store/LICENSE
chmod -R u=rwX,go=rX %{buildroot}

%files
%dir /usr/share/licenses/sunshine-store
%license /usr/share/licenses/sunshine-store/NOTICE-images
%license /usr/share/licenses/sunshine-store/LICENSE
/usr/lib/sunshine-store
/etc/xdg/autostart/sunshine-store-update.desktop
/usr/bin/sunshine-store
/usr/bin/sunshine-store-tui
/usr/share/applications/sunshine-store.desktop
/usr/share/icons/hicolor/256x256/apps/sunshine-store.png

%files -n uni-pkg
%dir /usr/share/licenses/uni-pkg
%license /usr/share/licenses/uni-pkg/LICENSE
%{python3_sitelib}/uni
/usr/bin/uni
/usr/bin/sunstore
/usr/bin/uni-cli
/usr/lib/uni
/usr/share/polkit-1/actions/io.github.tak0dan.uni.packages.policy
/usr/lib/systemd/user/uni-catalog.service
/usr/lib/systemd/user/uni-catalog.timer
