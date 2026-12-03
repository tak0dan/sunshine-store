PREFIX ?= /usr
DESTDIR ?=
LIB = $(DESTDIR)$(PREFIX)/lib/sunshine-store
# A checkout of UNI, only needed to run the tests from source. Installing needs UNI installed.
UNI_DIR ?= ../UNI-pkg-manager

# Sunshine Store is the front end of UNI (window and terminal): these are all of its own files.
install:
	install -Dm644 src/app.py        $(LIB)/app.py
	install -Dm644 src/engine.py     $(LIB)/engine.py
	install -Dm644 src/enginever.py  $(LIB)/enginever.py
	install -Dm644 src/layouts.py    $(LIB)/layouts.py
	install -Dm644 src/layouts_ui.py $(LIB)/layouts_ui.py
	install -Dm644 src/skins.py      $(LIB)/skins.py
	install -Dm644 src/mobile.py      $(LIB)/mobile.py
	install -Dm644 src/mobile_ui.py   $(LIB)/mobile_ui.py
	install -Dm644 src/gestures.py    $(LIB)/gestures.py
	install -Dm644 src/nav.py        $(LIB)/nav.py
	install -Dm644 src/ops.py        $(LIB)/ops.py
	install -Dm644 src/ops_ui.py     $(LIB)/ops_ui.py
	install -Dm644 src/ops_tui.py    $(LIB)/ops_tui.py
	install -Dm644 src/system_lang.py $(LIB)/system_lang.py
	install -Dm644 src/term_theme.py $(LIB)/term_theme.py
	install -Dm644 src/perms.py      $(LIB)/perms.py
	install -Dm644 src/tui.py        $(LIB)/tui.py
	install -Dm644 src/updatecheck.py $(LIB)/updatecheck.py
	install -dm755 $(LIB)/art
	install -m644 src/art/*.jpg $(LIB)/art/
	install -Dm644 src/art/NOTICE $(DESTDIR)$(PREFIX)/share/licenses/sunshine-store/NOTICE-images
	install -Dm644 data/sunshine-store.png $(LIB)/sunshine-store.png
	install -dm755 $(DESTDIR)$(PREFIX)/bin
	printf '#!/bin/sh\nexec python3 $(PREFIX)/lib/sunshine-store/app.py "$$@"\n' > $(DESTDIR)$(PREFIX)/bin/sunshine-store
	printf '#!/bin/sh\nexec python3 $(PREFIX)/lib/sunshine-store/tui.py "$$@"\n' > $(DESTDIR)$(PREFIX)/bin/sunshine-store-tui
	chmod 755 $(DESTDIR)$(PREFIX)/bin/sunshine-store $(DESTDIR)$(PREFIX)/bin/sunshine-store-tui
	install -Dm644 data/sunshine-store.desktop $(DESTDIR)$(PREFIX)/share/applications/sunshine-store.desktop
	install -Dm644 data/sunshine-store.png     $(DESTDIR)$(PREFIX)/share/icons/hicolor/256x256/apps/sunshine-store.png

# What only the .deb and .rpm add: the update check at each login (the installers set up their own) and
# the mark that tells the window to point at the release page instead of installing a second copy.
package-extras:
	install -Dm644 packaging/sunshine-store-update.desktop $(DESTDIR)/etc/xdg/autostart/sunshine-store-update.desktop
	install -Dm644 /dev/null $(LIB)/packaged

test:
	UNI_PATH=$(abspath $(UNI_DIR)) QT_QPA_PLATFORM=offscreen python3 -m unittest discover tests

.PHONY: install package-extras test
