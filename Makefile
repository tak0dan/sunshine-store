PREFIX ?= /usr
DESTDIR ?=
# A checkout (or release tarball) of UNI, the package manager the store is built on.
UNI_DIR ?= ../UNI-pkg-manager
LIB = $(DESTDIR)$(PREFIX)/lib/sunshine-store

install:
	install -Dm644 src/app.py      $(LIB)/app.py
	install -Dm644 src/backend.py  $(LIB)/backend.py
	install -Dm644 src/index.py    $(LIB)/index.py
	install -Dm644 src/catalogue.py $(LIB)/catalogue.py
	install -Dm644 src/sources.py  $(LIB)/sources.py
	install -Dm644 src/identity.py $(LIB)/identity.py
	install -Dm644 data/identities.json $(LIB)/identities.json
	install -Dm644 src/themes.py   $(LIB)/themes.py
	install -Dm644 src/windows.py  $(LIB)/windows.py
	install -Dm644 src/appimage.py $(LIB)/appimage.py
	install -Dm644 src/actions.py  $(LIB)/actions.py
	install -Dm644 src/icons.py    $(LIB)/icons.py
	install -Dm644 src/addons.py   $(LIB)/addons.py
	install -Dm644 src/categories.py $(LIB)/categories.py
	install -Dm644 src/prefs.py    $(LIB)/prefs.py
	install -Dm644 src/themes_extra.py $(LIB)/themes_extra.py
	install -Dm644 src/layouts.py    $(LIB)/layouts.py
	install -Dm644 src/layouts_ui.py $(LIB)/layouts_ui.py
	install -Dm644 src/news.py       $(LIB)/news.py
	install -Dm644 src/skins.py      $(LIB)/skins.py
	install -Dm644 src/tui.py        $(LIB)/tui.py
	install -Dm755 src/sunstore_helper.py $(LIB)/sunstore-helper
	test -f $(UNI_DIR)/uni/queue.py || { echo "UNI not found in $(UNI_DIR): set UNI_DIR=" >&2; exit 1; }
	install -dm755 $(LIB)/vendor/uni/data
	install -m644 $(UNI_DIR)/uni/*.py $(LIB)/vendor/uni/
	install -m644 $(UNI_DIR)/uni/data/* $(LIB)/vendor/uni/data/
	install -dm755 $(DESTDIR)$(PREFIX)/share/polkit-1/actions
	sed 's|@LIBDIR@|$(PREFIX)/lib/sunshine-store|' data/io.github.tak0dan.sunshinestore.policy > $(DESTDIR)$(PREFIX)/share/polkit-1/actions/io.github.tak0dan.sunshinestore.policy
	chmod 644 $(DESTDIR)$(PREFIX)/share/polkit-1/actions/io.github.tak0dan.sunshinestore.policy
	install -dm755 $(DESTDIR)$(PREFIX)/bin
	printf '#!/bin/sh\nexec python3 $(PREFIX)/lib/sunshine-store/app.py "$$@"\n'      > $(DESTDIR)$(PREFIX)/bin/sunshine-store
	printf '#!/bin/sh\nexec python3 $(PREFIX)/lib/sunshine-store/index.py "$$@"\n'    > $(DESTDIR)$(PREFIX)/bin/sunshine-store-index
	printf '#!/bin/sh\nexec python3 $(PREFIX)/lib/sunshine-store/appimage.py "$$@"\n' > $(DESTDIR)$(PREFIX)/bin/sunshine-store-appimage
	printf '#!/bin/sh\nexec python3 $(PREFIX)/lib/sunshine-store/windows.py "$$@"\n' > $(DESTDIR)$(PREFIX)/bin/sunshine-store-windows
	printf '#!/bin/sh\nexec python3 $(PREFIX)/lib/sunshine-store/tui.py "$$@"\n'      > $(DESTDIR)$(PREFIX)/bin/sunshine-store-tui
	chmod 755 $(DESTDIR)$(PREFIX)/bin/sunshine-store-tui
	chmod 755 $(DESTDIR)$(PREFIX)/bin/sunshine-store $(DESTDIR)$(PREFIX)/bin/sunshine-store-index $(DESTDIR)$(PREFIX)/bin/sunshine-store-appimage $(DESTDIR)$(PREFIX)/bin/sunshine-store-windows
	install -Dm644 data/sunshine-store.desktop $(DESTDIR)$(PREFIX)/share/applications/sunshine-store.desktop
	install -Dm644 data/sunshine-store.png     $(DESTDIR)$(PREFIX)/share/icons/hicolor/256x256/apps/sunshine-store.png
	install -Dm644 data/sunshine-store-indexer.service $(DESTDIR)$(PREFIX)/lib/systemd/user/sunshine-store-indexer.service
	install -Dm644 data/sunshine-store-indexer.timer   $(DESTDIR)$(PREFIX)/lib/systemd/user/sunshine-store-indexer.timer

test:
	UNI_PATH=$(abspath $(UNI_DIR)) QT_QPA_PLATFORM=offscreen python3 -m unittest discover tests

.PHONY: install test
