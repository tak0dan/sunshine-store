#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Sunshine Store in the terminal:  sunshine-store-tui   (also: sunshine-store --tui, uni store)

On Android, or with --mobile, it uses a narrow arrangement for 40 to 50 columns (--desktop: never).

The same engine the window uses: catalogue, sources, queue, add-ons, widgets, profiles and
settings. Commands run in the real terminal, so password prompts and package manager questions
work as they always do.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine  # noqa: E402  (checks that files are readable, then finds UNI)
import mobile  # noqa: E402
import perms  # noqa: E402
from uni import detect  # noqa: E402
from uni.engine import (actions, addons, categories, index, news, prefs, themes, themes_extra)  # noqa: E402
from uni.engine import backend as bk, widgets as widgets_engine  # noqa: E402

try:
    from rich.text import Text
    from textual import on, work
    from textual.app import App, ComposeResult
    from textual.binding import Binding
    from textual.containers import Horizontal, Vertical, VerticalScroll
    from textual.screen import ModalScreen
    from textual.theme import Theme
    from textual.widgets import (Button, DataTable, Footer, Header, Input, Label, OptionList, Select, Static, Switch,
                                 TabbedContent, TabPane)
    from textual.widgets.option_list import Option
    import ops  # noqa: E402
    import ops_tui  # noqa: E402
    from ops_tui import Confirm  # noqa: E402
except PermissionError as exc:
    perms.stop([perms.Finding(exc.filename or str(exc), fatal=True)])
except ImportError as exc:      # pragma: no cover
    if (exc.name or "").split(".")[0] == "textual":
        sys.exit(f"The terminal store needs the Python package 'textual' (python-textual or python3-textual): {exc}")
    sys.exit(f"The terminal store cannot start; UNI or Sunshine Store is too old or incomplete, update both: {exc}")

# empty with a UNI that has no language sources yet: the store still runs on its minimum engine
LANGUAGES = getattr(detect, "LANGUAGE_SOURCES", ())
NAMES = {"winget": "winget", "msstore": "MS Store", "aur": "AUR", "pacman": "Pacman", "apt": "APT", "dnf": "DNF", "zypper": "Zypper", "xbps": "XBPS", "pkg": "Termux", "flatpak": "Flatpak",
         "appimage": "AppImage", "snap": "Snap", "wine": "Wine", "addon": "KDE Store",
         "paru": "paru", "yay": "yay", "nix": "Nix", "brew": "Homebrew", "choco": "Chocolatey", "scoop": "Scoop",
         "npm": "npm", "pnpm": "pnpm", "pip": "pip"}
# narrow screens: which columns of a table stay (the rest is in the app's own dialog); the first one kept gets the spare width
NARROW = {"t-explore": (0, 1), "t-search": (0, 1), "t-favourites": (0, 1), "t-installed": (0, 2), "t-updates": (1, 3, 4),
          "t-queue": (1, 0, 4), "t-history": (3, 1, 2), "t-upkeep": (2, 0), "t-addons": (0, 3), "t-widgets": (0, 2), "t-news": (2,), "t-profiles": (0, 1)}
OTHER_CELLS = 12                  # the width of each further column in the narrow arrangement
TOGGLES = (("show_news", "Show news"),
           ("fetch_icons", "Find missing icons"), ("auto_terminal", "Open the window's terminal automatically"),
           ("remember_auth", "Keep my authorisation for a few minutes"), ("check_updates", "Look for updates at start"),
           ("msstore_search", "Search the Microsoft Store"))


def ref_of(pkg) -> str:
    return pkg.app_id if pkg.source in ("flatpak", "appimage") else pkg.name


def textual_theme(t: dict) -> Theme:
    light = int(t["bg"][1:3], 16) * 0.3 + int(t["bg"][3:5], 16) * 0.59 + int(t["bg"][5:7], 16) * 0.11 > 140
    return Theme(name="sun-" + t["id"], primary=t["primary"], secondary=t["accent"], accent=t["primary"], foreground=t["secondary"],
                 background=t["bg"], surface=t["surface"], panel=t["surface"], dark=not light)


class AppDetail(ModalScreen):
    BINDINGS = [Binding("escape", "dismiss", "Close")]

    def __init__(self, app_entry):
        super().__init__()
        self.entry = app_entry

    def compose(self) -> ComposeResult:
        store = self.app
        pkg = self.entry.pick(store.order)
        with VerticalScroll(id="dialog"):
            yield Label(Text(self.entry.label, style="bold"), id="title")
            yield Static(Text(pkg.desc or "No description."), id="about")
            yield Label("Install from:")
            options = [(f"{NAMES[s]}  {self.entry.items[s].name} {self.entry.items[s].version}".strip(), s)
                       # a source outside this system's order (saved on another computer) is still listed, last
                       for s in dict.fromkeys([*store.order, *self.entry.items]) if s in self.entry.items]
            yield Select(options, value=pkg.source, allow_blank=False, id="from")
            yield Static("", id="command")
            with Horizontal(classes="buttons"):
                yield Button("Install now", id="now", variant="primary")
                yield Button("Add to queue", id="queue")
                yield Button("Remove", id="remove", variant="error")
                yield Button("Versions", id="versions")
                yield Button("Build files", id="files")
                yield Button("♡ Favourite", id="favourite")
                yield Button("Close", id="close")

    def on_mount(self):
        self.show_command()

    @property
    def chosen(self):
        return self.entry.items[self.query_one("#from", Select).value]

    def show_command(self):
        pkg = self.chosen
        self.query_one("#command", Static).update(Text("$ " + bk.command_for(pkg), style="dim"))
        self.query_one("#remove", Button).display = pkg.installed
        self.query_one("#versions", Button).display = pkg.installed and ops.can_version(pkg.source)
        self.query_one("#files", Button).display = pkg.source in ops.BUILD_SOURCES
        marked = prefs.is_favourite(self.app.cfg, pkg.source, ref_of(pkg))
        self.query_one("#favourite", Button).label = "♥ Favourite" if marked else "♡ Favourite"

    @on(Select.Changed, "#from")
    def picked(self):
        self.show_command()

    @on(Button.Pressed)
    def pressed(self, event):
        pkg, which = self.chosen, event.button.id
        if which == "favourite":
            prefs.toggle_favourite(self.app.cfg, pkg.source, ref_of(pkg), pkg.label)
            bk.save_config(self.app.cfg)
            self.show_command()
            return
        if which == "files":
            ops_tui.show_build_file(self.app, pkg.source, pkg.name)
            return
        self.dismiss(None)
        if which == "versions":
            ops_tui.show_versions(self.app, pkg.source, ref_of(pkg))
        elif which == "now":
            self.app.run_changes([actions.change_for(pkg)])
        elif which == "queue":
            self.app.enqueue(actions.change_for(pkg, pkg.installed))
        elif which == "remove":
            self.app.run_changes([actions.change_for(pkg, True)])


COLUMNS = {"t-explore": ("App", "Sources", "Description"), "t-search": ("App", "Sources", "Description"),
           "t-installed": ("App", "Source", "Version"), "t-updates": ("Source", "Package", "Installed", "New", "Note"),
           "t-queue": ("Action", "App", "Source", "Package", "State"),
           "t-history": ("When", "Operation", "Result", "Packages"), "t-upkeep": ("What", "Source", "Detail"), "t-addons": ("Add-on", "Author", "Downloads", "Installed"),
           "t-widgets": ("Widget", "System", "State", "About"),
           "t-news": ("Date", "From", "Headline"), "t-favourites": ("App", "Sources", "Description"),
           "t-profiles": ("Profile", "Apps", "From")}


class StoreTUI(App):
    TITLE = "Sunshine Store"
    CSS = """
    #dialog { width: 86; max-width: 96%; height: auto; max-height: 90%; border: round $primary; background: $surface; padding: 1 2; }
    ModalScreen { align: center middle; }
    .buttons { height: auto; margin-top: 1; }
    .buttons Button { margin-right: 1; min-width: 10; }
    .long { height: auto; max-height: 20; }
    #dialog.tall { height: 90%; }
    #dialog.tall .long { height: 1fr; max-height: 100%; }
    .hint { color: $text-muted; padding: 0 1; }
    #cats { width: 30; height: 1fr; }
    DataTable { height: 1fr; }
    .row { height: auto; }
    .row Label { padding: 1 1; }
    .row Input { width: 1fr; }
    .row Select { width: 34; }
    #browse { height: 1fr; }
    #peek { display: none; height: auto; max-height: 6; color: $text-muted; padding: 0 1; }
    .-narrow #peek { display: block; }
    .-narrow #tabs { height: 1fr; }          /* or the line under it pushes the screen into scrolling */
    .-narrow #browse { layout: vertical; }
    .-narrow #cats { width: 1fr; height: 35%; }
    .-narrow .row { layout: vertical; }
    .-narrow .row Input, .-narrow .row Select { width: 1fr; }
    .-narrow .row Label { padding: 0 1; }
    .-narrow .hint, .-narrow .row Label { width: 1fr; }
    .-narrow .switch { layout: horizontal; }
    .-narrow #dialog { width: 100%; max-width: 100%; max-height: 100%; padding: 0 1; }
    .-narrow .buttons { layout: grid; grid-size: 2; grid-rows: auto; grid-gutter: 0 1; }
    .-narrow .buttons Button { width: 1fr; margin-right: 0; min-width: 8; }
    """
    BINDINGS = [
        Binding("slash", "focus_search", "Search", key_display="/"),
        Binding("a", "queue_row", "Queue"),
        Binding("i", "install_row", "Install"),
        Binding("f", "favourite_row", "♥"),
        Binding("u", "update_all", "Update all"),
        Binding("r", "refresh", "Refresh"),
        Binding("delete", "drop_row", "Unqueue", show=False),
        Binding("q", "quit", "Quit"),
    ]

    def __init__(self, argv=()):
        super().__init__()
        self.cfg = bk.load_config()
        self.narrow = mobile.narrow_terminal(self.cfg, argv)
        self.order = bk.source_order(self.cfg)
        self.queue = []               # UNI's queue, shared with `uni queue`; read when the screen is up
        self.rows: dict = {}          # table id -> the objects behind its rows
        self.lines: dict = {}         # table id -> how its objects become cells
        self.category = categories.CATEGORIES[0].id
        self._searches = 0

    # ---- layout
    def compose(self) -> ComposeResult:
        yield Header()
        with TabbedContent(id="tabs"):
            with TabPane("Explore", id="explore"):
                with Horizontal(id="browse"):
                    options = []
                    for c in categories.CATEGORIES:
                        options.append(Option(Text(f"{c.emoji} {c.label}", style="bold"), id=c.id))
                        options += [Option(Text(f"    {s.label}"), id=f"{c.id}/{s.id}") for s in c.subs]
                    yield OptionList(*options, id="cats")
                    yield DataTable(id="t-explore", cursor_type="row")
            with TabPane("Search", id="search"):
                yield Input(placeholder="Search apps, games and tools in every source…", id="query")
                yield DataTable(id="t-search", cursor_type="row")
            with TabPane("Installed", id="installed"):
                yield DataTable(id="t-installed", cursor_type="row")
            with TabPane("Updates", id="updates"):
                yield Label("u updates everything. Enter on a line: hold, skip, pause, other versions.", classes="hint")
                yield Static("", id="update-problem", classes="hint")
                yield DataTable(id="t-updates", cursor_type="row")
            with TabPane("Queue", id="queue"):
                with Horizontal(classes="buttons"):
                    yield Button("Apply all", id="apply", variant="primary")
                    yield Button("Clear", id="clear")
                yield Label("Delete takes the selected line out; Enter tries a stopped one again.", classes="hint")
                yield DataTable(id="t-queue", cursor_type="row")
            with TabPane("History", id="history"):
                with Horizontal(classes="row"):
                    yield Input(placeholder="File to export the history to", id="history-path")
                    yield Button("Export", id="export")
                    yield Button("Clear", id="clear-history")
                yield Label("Enter shows an entry, to run it again or revert it.", classes="hint")
                yield DataTable(id="t-history", cursor_type="row")
            if not bk.WINDOWS:
                with TabPane("Upkeep", id="upkeep"):
                    yield Label("Unneeded packages, caches and settings files to merge. Enter acts on a line.", classes="hint")
                    yield DataTable(id="t-upkeep", cursor_type="row")
            with TabPane("Add-ons", id="addons"):
                with Horizontal(classes="row"):
                    yield Select([(f"{k.emoji} {k.label}", k.id) for k in addons.available_kinds()],
                                 value=addons.available_kinds()[0].id, allow_blank=False, id="kind")
                    yield Input(placeholder="Search the KDE Store, then press Enter", id="addon-query")
                yield Label("Enter installs the selected add-on (or removes it, when installed).", classes="hint")
                yield DataTable(id="t-addons", cursor_type="row")
            with TabPane("Widgets", id="widgets"):
                yield Label("Enter turns the selected widget on or off (or installs it).", classes="hint")
                yield DataTable(id="t-widgets", cursor_type="row")
            with TabPane("News", id="news"):
                yield Label("Enter opens the story in your browser.", classes="hint")
                yield DataTable(id="t-news", cursor_type="row")
            with TabPane("Favourites", id="favourites"):
                yield DataTable(id="t-favourites", cursor_type="row")
            with TabPane("Profiles", id="profiles"):
                with Horizontal(classes="row"):
                    yield Input(placeholder="Name of a new profile", id="profile-name")
                    yield Button("Create", id="create", variant="primary")
                with Horizontal(classes="row"):
                    yield Input(placeholder="Path of a profile file to import", id="profile-path")
                    yield Button("Import", id="import")
                yield Label("Enter loads the selected profile.", classes="hint")
                yield DataTable(id="t-profiles", cursor_type="row")
            with TabPane("Settings", id="settings"):
                with VerticalScroll():
                    every = themes_extra.WORLDS + themes_extra.THEMES + themes.THEMES + prefs.user_themes(self.cfg)
                    current = self.cfg.get("theme", themes.DEFAULT_THEME)
                    with Horizontal(classes="row"):
                        yield Label("Theme")
                        yield Select([(t["label"], t["id"]) for t in every],
                                     value=current if current in {t["id"] for t in every} else themes.DEFAULT_THEME,
                                     allow_blank=False, id="theme")
                    with Horizontal(classes="row switch"):
                        yield Switch(self.narrow, id="narrow")
                        yield Label("Mobile layout (narrow; also used by the window)")
                    for key, label in TOGGLES:
                        with Horizontal(classes="row switch"):
                            yield Switch(prefs.get(self.cfg, key), id="s-" + key)
                            yield Label(label)
                    languages = [s for s in bk.SOURCES if s in LANGUAGES]
                    if languages:
                        yield Label("Language packages: your own folders only; pip finds exact names only.", classes="hint")
                        for source in languages:
                            with Horizontal(classes="row switch"):
                                yield Switch(source in prefs.get(self.cfg, "sources"), id="lang-" + source)
                                yield Label(f"{NAMES[source]} packages")
                    yield Label("Source order: select a source and press Enter to move it up.", classes="hint")
                    yield OptionList(id="order")
        yield Static("", id="peek")              # narrow: everything about the selected line, columns left out too
        yield Footer()

    def on_mount(self):
        every = themes_extra.WORLDS + themes_extra.THEMES + themes.THEMES + prefs.user_themes(self.cfg)
        for t in every:
            self.register_theme(textual_theme(t))
        self.apply_theme(self.cfg.get("theme", themes.DEFAULT_THEME))
        self.set_class(self.narrow, "-narrow")
        self.query_one(Footer).compact = self.narrow
        for table in self.tables():
            self.add_columns(table)
        self.show_order()
        self.show_queue()
        if engine.UNREADABLE:
            self.notify(perms.report(engine.UNREADABLE), severity="warning", timeout=60, markup=False)
        if not index.exists():
            self.notify("Preparing the app catalogue. This happens once.")
            self.build_catalogue()
        else:
            self.load_category(self.category)

    def query_one(self, *args, **kwargs):
        # the tables live on the first screen and are filled while a dialog is up in front of it
        return self.screen_stack[0].query_one(*args, **kwargs) if self.screen_stack else super().query_one(*args, **kwargs)

    def tables(self) -> list:
        return [t for t in COLUMNS if self.screen_stack[0].query("#" + t)]

    def add_columns(self, table):
        names = COLUMNS[table]
        keep = NARROW[table] if self.narrow else range(len(names))
        self.query_one("#" + table, DataTable).add_columns(*[names[i] for i in keep])

    def cells(self, table, values) -> list:
        """One row as the table shows it. Cells are plain text, never markup."""
        if not self.narrow:
            return [Text(str(v)) for v in values]
        keep = NARROW[table]
        spare = self.size.width - 3 - (len(keep) - 1) * (OTHER_CELLS + 2)      # cell padding and the scroll bar
        row = [Text(str(values[i])) for i in keep]
        for n, cell in enumerate(row):
            cell.truncate(max(8, spare) if n == 0 else OTHER_CELLS, overflow="ellipsis")
        return row

    @on(DataTable.RowHighlighted)
    def row_highlighted(self, event):
        if self.screen_stack:                       # not while the program is closing
            self.peek(event.data_table.id[2:])

    def peek(self, name):
        item = self.selected(name) if name in self.lines else None
        words = ""
        if self.narrow and item is not None and name == self.query_one("#tabs", TabbedContent).active:
            words = " · ".join(f"{title}: {value}" for title, value in zip(COLUMNS["t-" + name], self.lines[name](item)) if str(value))
        self.query_one("#peek", Static).update(Text(words))

    def on_resize(self):
        if self.narrow and self.is_mounted:
            for name, objects in list(self.rows.items()):
                if name in self.lines:
                    self.fill(name, objects, self.lines[name])

    def apply_theme(self, theme_id):
        name = "sun-" + theme_id
        if name in self.available_themes:
            self.theme = name

    def table(self, name) -> DataTable:
        return self.query_one("#t-" + name, DataTable)

    def fill(self, name, objects, line):
        """Replace a table's rows. `line` turns an object into cells; cells are plain text, never markup."""
        table = self.table(name)
        at = table.cursor_row
        table.clear()
        self.rows[name], self.lines[name] = list(objects), line
        for obj in self.rows[name]:
            table.add_row(*self.cells("t-" + name, line(obj)))
        if self.narrow:
            if at:
                table.move_cursor(row=at)
            if name == self.query_one("#tabs", TabbedContent).active:
                self.peek(name)

    def selected(self, name):
        table, items = self.table(name), self.rows.get(name, [])
        return items[table.cursor_row] if 0 <= table.cursor_row < len(items) else None

    def app_line(self, entry):
        pkg = entry.pick(self.order)
        mark = ("✔ " if entry.installed else "") + entry.label
        return mark[:40], ", ".join(NAMES[s] for s in entry.sources), (pkg.desc or "")[:90]

    # ---- data, read on worker threads
    @work(thread=True)
    def build_catalogue(self):
        try:
            index.refresh(lambda message: self.call_from_thread(self.notify, message))
        except Exception as exc:
            self.call_from_thread(self.notify, f"The catalogue could not be built: {exc}", severity="error")
            return
        self.call_from_thread(self.load_category, self.category)

    def in_background(self, produce, show, group):
        def run():
            try:
                result = produce()
            except Exception as exc:        # a failing source must not end the program
                self.call_from_thread(self.notify, str(exc) or exc.__class__.__name__, severity="error", markup=False)
                return
            self.call_from_thread(show, result)
        self.run_worker(run, thread=True, group=group, exclusive=True)

    def load_category(self, key):
        self.category = key
        top, _, sub = key.partition("/")
        self.in_background(lambda: bk.category_apps(top, sub, 80)[1],
                           lambda apps: self.fill("explore", apps, self.app_line), "explore")

    @on(OptionList.OptionSelected, "#cats")
    def category_picked(self, event):
        self.load_category(event.option.id)

    @on(Input.Submitted, "#query")
    def search(self, event):
        query = event.value.strip()
        if query:
            self._searches += 1
            number = self._searches

            def more(found):            # language packages are asked live, and listed after the programs
                apps, notes = found
                if number != self._searches:
                    return
                self.fill("search", [*self.rows.get("search", []), *apps], self.app_line)
                for note in notes:
                    self.notify(note, markup=False)
                if not self.rows["search"]:
                    self.notify("Nothing found.")

            def show(results):
                self.fill("search", results, self.app_line)
                self.table("search").focus()
                languages = bk.enabled_languages(self.cfg) if LANGUAGES else []
                if languages:
                    self.in_background(lambda: bk.language_search(query, languages), more, "search-languages")
                elif not results:
                    self.notify("Nothing found.")
            self.in_background(lambda: list(bk.search_all(query))[:120], show, "search")

    @on(TabbedContent.TabActivated)
    def tab_opened(self, event):
        tab = event.pane.id
        self.peek(tab)
        if tab == "installed":
            self.in_background(lambda: bk.list_installed(True),
                               lambda pkgs: self.fill("installed", pkgs, lambda p: (p.label, NAMES[p.source], p.version)), tab)
        elif tab == "updates":
            self.load_updates()
        elif tab == "queue":
            self.show_queue()
        elif tab == "history":
            ops_tui.load_history(self)
        elif tab == "upkeep":
            ops_tui.load_upkeep(self)
        elif tab == "widgets":
            self.load_widgets()
        elif tab == "news":
            self.in_background(news.latest, lambda items: self.fill("news", items, lambda i: (i["date"], i["source"], i["title"])), tab)
        elif tab == "favourites":
            marked = prefs.favourites(self.cfg)
            self.in_background(lambda: bk.favourite_apps(marked), lambda apps: self.fill("favourites", apps, self.app_line), tab)
        elif tab == "profiles":
            self.show_profiles()
        elif tab == "addons" and "addons" not in self.rows:
            self.load_addons()

    # ---- rows
    @on(DataTable.RowSelected)
    def row_chosen(self, event):
        name = event.data_table.id[2:]
        item = self.selected(name)
        if item is None:
            return
        if name in ("explore", "search", "favourites"):
            self.push_screen(AppDetail(item))
        elif name == "installed":
            entry = bk.App(item.name)
            entry.items[item.source] = item
            if item.source in self.order:
                self.push_screen(AppDetail(entry))
        elif name == "updates":
            ops_tui.update_chosen(self, item)
        elif name == "queue":
            self.retry(item)
        elif name == "history":
            ops_tui.history_chosen(self, item)
        elif name == "upkeep":
            ops_tui.upkeep_chosen(self, item)
        elif name == "news":
            import webbrowser

            webbrowser.open(item["url"])
        elif name == "addons":
            self.addon_chosen(item)
        elif name == "widgets":
            self.widget_chosen(*item)
        elif name == "profiles":
            self.load_profile(item)

    def current_table(self):
        tab = self.query_one("#tabs", TabbedContent).active
        return tab if tab in ("explore", "search", "installed", "favourites") else None

    def current_package(self):
        name = self.current_table()
        item = self.selected(name) if name else None
        if item is None:
            return None
        return item if isinstance(item, bk.Pkg) else item.pick(self.order)

    def action_focus_search(self):
        self.query_one("#tabs", TabbedContent).active = "search"
        self.query_one("#query", Input).focus()

    def action_queue_row(self):
        pkg = self.current_package()
        if pkg is not None and pkg.source != "wine":
            self.enqueue(actions.change_for(pkg, pkg.installed))

    def action_install_row(self):
        pkg = self.current_package()
        if pkg is not None and pkg.source != "wine":
            self.run_changes([actions.change_for(pkg)])

    def action_favourite_row(self):
        pkg = self.current_package()
        if pkg is not None:
            added = prefs.toggle_favourite(self.cfg, pkg.source, ref_of(pkg), pkg.label)
            bk.save_config(self.cfg)
            self.notify(("Added to favourites: " if added else "Removed from favourites: ") + pkg.label)

    def action_refresh(self):
        self.notify("Refreshing the catalogue…")
        self.build_catalogue()

    # ---- queue and running
    def show_queue(self):
        """Read the shared queue again and show it, with how each line stands."""
        found, states = [], {}
        try:
            ops.migrate(self.cfg, bk.save_config)
            found = ops.entries()
            self.queue = ops.pending(self.cfg, found)
        except ops.ERRORS as exc:
            self.queue = ops._extras(self.cfg)
            self.notify(str(exc), severity="error", markup=False)
        shown = list(self.queue)
        for entry in found:
            states[(entry.source, entry.ref)] = entry.state + (f": {entry.reason}" if entry.reason else "")
            if entry.state not in ops.uniq.PENDING and all(c.key != (entry.source, entry.ref) for c in shown):
                shown.append(ops.change_of(entry))
        self.fill("queue", shown, lambda c: (c.verb, c.label, NAMES.get(c.source, c.source), c.ref, states.get(c.key, "waiting")))
        self.sub_title = f"{len(self.queue)} queued" if self.queue else ""

    def change_queue(self, change, what) -> bool:
        try:
            change(self.cfg, what, bk.save_config)
        except ops.ERRORS as exc:
            self.notify(str(exc), severity="error", markup=False)
            return False
        self.show_queue()
        return True

    def enqueue(self, change):
        if self.change_queue(ops.add, [change]):
            self.notify(f"Queued: {change.verb.lower()} {change.label}", markup=False)

    def retry(self, change):
        try:
            entry = next((e for e in ops.entries() if (e.source, e.ref) == change.key
                          and e.state in ops.uniq.FINISHED), None)
            if entry is not None:
                ops.the_queue().retry(entry.id)
        except ops.ERRORS as exc:
            self.notify(str(exc), severity="error", markup=False)
        self.show_queue()

    def action_drop_row(self):
        if self.query_one("#tabs", TabbedContent).active == "queue":
            item = self.selected("queue")
            if item is not None:
                self.change_queue(ops.drop, {item.key})

    @on(Button.Pressed, "#apply")
    def apply_queue(self):
        ops_tui.apply_queue(self)

    @on(Button.Pressed, "#clear")
    def clear_queue(self):
        if self.change_queue(ops.drop, {c.key for c in self.rows.get("queue", [])}):
            self.notify("The queue is empty.")

    def hand_over(self, work):
        return ops_tui.hand_over(self, work)

    def run_changes(self, changes):
        ops_tui.run_changes(self, changes)

    def action_update_all(self):
        ops_tui.update_all(self)

    def load_updates(self):
        def show(found):
            self.fill("updates", ops_tui.update_rows(found), lambda row: ops_tui.update_line(row, NAMES))
            self.query_one("#update-problem", Static).update(
                Text(("Update everything cannot run: " + found.problem) if found.problem else
                     f"{found.count} updates available." if found.count else "Nothing to update."))
        self.query_one("#update-problem", Static).update(Text("Checking what can be updated…"))
        self.in_background(lambda: ops.check_updates(self.cfg, with_plan=True), show, "updates")

    @on(Button.Pressed, "#export")
    def export_history(self):
        ops_tui.export_history(self, self.query_one("#history-path", Input).value)

    @on(Button.Pressed, "#clear-history")
    def clear_history(self):
        ops_tui.clear_history(self)

    # ---- add-ons
    def load_addons(self):
        kind, query = self.query_one("#kind", Select).value, self.query_one("#addon-query", Input).value.strip()
        self.rows["addons"] = []

        def show(result):
            installed = addons.load()
            self.fill("addons", result[0], lambda a: (a.name[:44], a.author, f"{a.downloads:,}", "✔" if a.id in installed else ""))
        self.in_background(lambda: addons.browse(kind, query, size=40), show, "addons")

    @on(Select.Changed, "#kind")
    def kind_changed(self):
        if self.query_one("#tabs", TabbedContent).active == "addons":
            self.load_addons()

    @on(Input.Submitted, "#addon-query")
    def addon_search(self):
        self.load_addons()

    def addon_chosen(self, addon):
        installed = addon.id in addons.load()
        if not installed and not addon.files:
            self.notify("This add-on has no direct download: " + addon.page)
            return
        warning = ""
        if not installed and addons.BY_ID[addon.kind].runs_code:
            warning = "\n\nIt can contain code that runs on your desktop. Install it only if you trust the author."
        question = (f"Remove “{addon.name}”?" if installed else
                    f"Install “{addon.name}” by {addon.author}?\nFile: {addon.files[0].name}{warning}")

        def decided(yes):
            if yes:
                self.run_changes([actions.addon_change(addon, 0 if installed else addon.files[0].number, installed)])
                self.load_addons()
        self.push_screen(Confirm(question), decided)

    # ---- widgets
    def load_widgets(self):
        def show(found):
            rows = [(system, widget) for system, items, _error in found for widget in items]
            self.fill("widgets", rows, lambda r: (r[1].name, r[0].label,
                                                  "not installed" if not r[1].installed else "on" if r[1].enabled else "off" if r[1].enabled is False else "",
                                                  r[1].about[:70]))
            for _system, _items, error in found:
                if error:
                    self.notify(error, severity="warning")
        self.in_background(widgets_engine.listing, show, "widgets")

    def widget_chosen(self, system, widget):
        if not widget.installed:
            if widget.package:
                self.enqueue(actions.Change(widget.package[0], widget.package[1], widget.name))
            else:
                self.notify(widget.note or "This widget cannot be installed from here.")
            return
        turn_on = not widget.enabled
        try:
            message = system.enable(widget.id) if turn_on else system.disable(widget.id)
        except widgets_engine.WidgetError as exc:
            self.notify(str(exc), severity="warning")
            return
        self.notify(message)
        self.load_widgets()

    # ---- profiles
    def show_profiles(self):
        self.fill("profiles", prefs.list_profiles(prefs.profiles_dir(bk.CONFIG_PATH)),
                  lambda item: (item[1]["name"], len(item[1]["apps"]), item[1]["system"].title()))

    @on(Button.Pressed, "#create")
    def create_profile(self):
        name = self.query_one("#profile-name", Input).value
        if not prefs.clean_text(name):
            self.notify("Give the profile a name first.")
            return
        cfg = dict(self.cfg)

        def save(pkgs):
            apps = [{"source": p.source, "ref": ref_of(p), "label": p.label} for p in pkgs]
            profile = prefs.make_profile(name, cfg, apps)
            prefs.save_profile(profile, prefs.profiles_dir(bk.CONFIG_PATH))
            self.show_profiles()
            self.notify(f"Saved “{profile['name']}” with {len(profile['apps'])} apps.")
        self.notify("Reading your installed apps…")
        self.in_background(lambda: bk.list_installed(True), save, "profile")

    @on(Button.Pressed, "#import")
    def import_profile(self):
        path = os.path.expanduser(self.query_one("#profile-path", Input).value.strip())
        try:
            profile = prefs.import_profile(path)
            prefs.save_profile(profile, prefs.profiles_dir(bk.CONFIG_PATH))
        except prefs.PrefsError as exc:
            self.notify(str(exc), severity="error")
            return
        self.show_profiles()
        self.notify(f"Imported “{profile['name']}”.")

    def load_profile(self, item):
        profile = item[1]

        def decided(yes):
            if not yes:
                return
            prefs.apply_profile(self.cfg, profile)
            bk.save_config(self.cfg)
            self.order = bk.source_order(self.cfg)
            self.apply_theme(self.cfg.get("theme", themes.DEFAULT_THEME))
            self.show_order()

            def offer(pkgs):
                missing, _foreign = prefs.missing_apps(profile, {(p.source, ref_of(p)) for p in pkgs})
                have = {c.key for c in self.queue}
                wanted = [actions.Change(e["source"], e["ref"], e["label"]) for e in missing]
                if self.change_queue(ops.add, [c for c in wanted if c.key not in have]):
                    self.notify(f"Settings loaded. {len(missing)} missing app(s) are in the queue for you to review.")
            self.in_background(lambda: bk.list_installed(False), offer, "profile")
        self.push_screen(Confirm(f"Load “{profile['name']}”? It replaces your settings. Missing apps are only queued."), decided)

    # ---- settings
    def show_order(self):
        box = self.query_one("#order", OptionList)
        at = box.highlighted
        box.clear_options()
        box.add_options([Option(f"{n}. {NAMES[s]}", id=s) for n, s in enumerate(self.order, 1)])
        if at is not None:
            box.highlighted = max(0, at - 1)

    @on(OptionList.OptionSelected, "#order")
    def move_up(self, event):
        order = list(self.order)
        at = order.index(event.option.id)
        if at:
            order[at - 1], order[at] = order[at], order[at - 1]
            self.cfg["hierarchy"] = order
            bk.save_config(self.cfg)
            self.order = bk.source_order(self.cfg)    # the engine keeps some sources below others
            self.show_order()

    @on(Select.Changed, "#theme")
    def theme_changed(self, event):
        if event.value != self.cfg.get("theme", themes.DEFAULT_THEME):
            self.cfg["theme"] = event.value
            bk.save_config(self.cfg)
        self.apply_theme(event.value)

    @on(Switch.Changed)
    def switched(self, event):
        kind, _, name = event.switch.id.partition("-")
        if kind == "narrow":
            if event.value == self.narrow:
                return
            self.narrow = event.value
            if event.value:                             # keep the window's choice to give it back
                if self.cfg.get("layout") not in (None, mobile.ID):
                    self.cfg["layout_before_mobile"] = self.cfg["layout"]
                self.cfg["layout"] = mobile.ID
            else:
                self.cfg["layout"] = self.cfg.pop("layout_before_mobile", "modern")
            self.set_class(self.narrow, "-narrow")
            self.query_one(Footer).compact = self.narrow
            for table in self.tables():
                self.query_one("#" + table, DataTable).clear(columns=True)
                self.add_columns(table)
            for filled, objects in list(self.rows.items()):
                if filled in self.lines:
                    self.fill(filled, objects, self.lines[filled])
        elif kind == "lang":
            on = {s for s in prefs.get(self.cfg, "sources") if s != name} | ({name} if event.value else set())
            self.cfg["sources"] = [s for s in bk.SOURCES if s in on]
        else:
            self.cfg[name] = event.value
        bk.save_config(self.cfg)


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "-h" in argv or "--help" in argv:
        print(__doc__)
        return 0
    StoreTUI(argv).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
