# SPDX-License-Identifier: GPL-3.0-or-later
"""The window's pages for what changes the system: queue, updates and their rules, history, upkeep,
other versions and build files. `ops` does the work; `ui` is the running app module (passed to init)."""
from __future__ import annotations

import threading

from PyQt6.QtCore import QCoreApplication, QEvent, QObject, Qt, QTimer, pyqtSignal, pyqtSlot
from PyQt6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QMenu, QMessageBox, QPlainTextEdit,
                             QPushButton, QSpinBox, QVBoxLayout)

import ops

ui = None
OUTPUT_LIMIT = 4000      # pieces of terminal output kept for the history entry


def init(module) -> None:
    global ui
    ui = module


# ---------------------------------------------------------------- small parts
def plain(text: str, name: str = "", wrap: bool = True):
    """A label for text from outside (package names, versions, messages): never read as markup."""
    label = ui.lbl("", name, wrap=wrap)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setText(text)
    if wrap:
        label.setMinimumWidth(1)       # a long path or message cannot be word-wrapped: it must not widen the page
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return label


def button(text: str, act=None, name: str = "pill", tip: str = "") -> QPushButton:
    b = QPushButton(text.replace("&", "&&"))
    b.setObjectName(name)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setAccessibleName(tip or text)
    if tip:
        b.setToolTip(tip)
    if act:
        b.clicked.connect(lambda *_: act())
    return b


def bar(*widgets):
    row = ui.FlowRow()
    for w in widgets:
        row.add(w)
    for w in widgets:
        w.ensurePolished()
    row.setMinimumHeight(max((w.sizeHint().height() for w in widgets), default=0))
    return row


def box(*widgets) -> QFrame:
    frame = QFrame()
    frame.setObjectName("boxed")
    v = QVBoxLayout(frame)
    v.setContentsMargins(14, 10, 14, 10)
    v.setSpacing(6)
    for w in widgets:
        v.addWidget(w)
    return frame


def code(text: str, height: int = 360) -> QPlainTextEdit:
    """Plain text only: build files and command output are never rendered."""
    view = QPlainTextEdit()
    view.setReadOnly(True)
    view.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth if ui.LAYOUT.id == ui.mobile.ID
                         else QPlainTextEdit.LineWrapMode.NoWrap)
    view.setStyleSheet("font-family: monospace;")
    view.setPlainText(text)
    view.setMinimumHeight(height)
    view.setMinimumWidth(0)
    return view


def confirm(store, title: str, text: str, yes: str = "Run") -> bool:
    dialog = QDialog(store)
    dialog.setWindowTitle(title)
    v = QVBoxLayout(dialog)
    v.addWidget(plain(title, "h3"))
    view = code(text, 200)
    view.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
    v.addWidget(view, 1)
    row = QHBoxLayout()
    row.addStretch(1)
    no, ok = button("Cancel", dialog.reject), button(yes, dialog.accept, "primary")
    no.setDefault(True)
    row.addWidget(no)
    row.addWidget(ok)
    v.addLayout(row)
    dialog.resize(min(640, max(320, store.width() - 16)), min(480, store.height() - 40))
    return dialog.exec() == QDialog.DialogCode.Accepted


def settle(page) -> None:
    """A page filled while on screen is not always given its new height: ask the scroll area to look again."""
    QTimer.singleShot(0, lambda: QCoreApplication.sendEvent(page, QEvent(QEvent.Type.LayoutRequest)))


def load(page, produce, show) -> None:
    """Fill a page with what `produce` finds, unless the page was rebuilt or left meanwhile."""
    page.fill_no = number = getattr(page, "fill_no", 0) + 1

    def done(result):
        if page.fill_no == number:
            show(result)
    ui.spawn(produce, on_done=done)


# ---------------------------------------------------------------- running
class Job(QObject):
    """`work(runner)` on its own thread; the runner shows each command in the store's terminal and waits."""
    call = pyqtSignal(object)
    done = pyqtSignal(object)

    def __init__(self, store, work, on_done):
        super().__init__(store)
        self.store, self.work, self.on_done = store, work, on_done
        self.call.connect(self.invoke)
        self.done.connect(self.finish)

    @pyqtSlot(object)
    def invoke(self, function):
        function()

    def runner(self, argv: list, title: str):
        answer, ready = {"rc": 1, "lines": [], "stopped": False}, threading.Event()

        def start():
            term = self.store.term

            def ended(rc):
                text = ui.ANSI_RE.sub("", "".join(term.output)).replace("\r", "\n")
                answer.update(rc=rc, lines=[x for x in text.split("\n") if x.strip()], stopped=term.stopped)
                ready.set()
            self.store.toast(title + "…")
            if not term.run(argv, title, on_finished=ended):
                answer["lines"] = ["the command could not be started"]
                ready.set()
        self.call.emit(start)
        ready.wait()
        if answer["stopped"]:
            raise KeyboardInterrupt
        return answer["rc"], answer["lines"]

    def go(self):
        def run():
            try:
                result = self.work(self.runner)
            except BaseException as exc:      # the window must hear of it, whatever it was
                result = exc
            self.done.emit(result)
        threading.Thread(target=run, daemon=True).start()

    @pyqtSlot(object)
    def finish(self, result):
        self.store.chain = None
        try:
            self.on_done(result)
        finally:
            self.deleteLater()


def free(store) -> bool:
    if store.term.busy or store.chain is not None:
        store.toast("Another task is running in the terminal. Wait for it or press Stop there.")
        store.term_btn.setChecked(True)
        return False
    return True


def propose(store, title: str, prepare, work, on_done) -> None:
    """Prepare (read-only, off the window's thread), show what would happen, and only on a yes run `work(runner, plan)`.

    `prepare()` returns (plan, lines of the summary)."""
    if not free(store):
        return
    store.chain = []                    # the terminal is spoken for from here on
    store.toast("Working out what will change…")

    def prepared(found):
        store.toast("")
        if isinstance(found, Exception):
            store.chain = None
            store.toast(str(found))
            return
        plan, lines = found
        if not store.confirm(title, "\n".join(lines) or "The package managers cannot say in advance what changes."):
            store.chain = None
            store.toast("Nothing was changed.")
            return
        if store.cfg.get("auto_terminal", True):
            store.term_btn.setChecked(True)
        Job(store, lambda runner: work(runner, plan), on_done).go()
    ui.spawn(prepare, on_done=prepared)


def allowed_foreign(store, changes):
    """False/True for allow_foreign; None when the user said no to another system's package manager."""
    try:
        others = ops.foreign(changes)
    except ops.ERRORS as exc:
        store.toast(str(exc))
        return None
    if not others:
        return False
    names = ", ".join(ui.SRC_NAME.get(s, s) for s in others)
    yes = store.confirm("Another system's package manager",
                        f"{names} is not this system's package manager. Using it can damage the system: its packages "
                        "are not built for it and the two managers do not know of each other.\n\nUse it anyway?", "Use it anyway")
    return True if yes else None


def change_run(store, changes, work, on_done) -> None:
    """The way every install and removal goes: foreign managers confirmed, summary shown, then run."""
    allow = allowed_foreign(store, changes)
    if allow is None:
        return
    remember = store.cfg.get("remember_auth", True)

    def prepare():
        ops.commands(changes, remember)          # says now why something cannot run
        return None, ops.summary(changes)
    count = len(changes)
    propose(store, f"{count} change" + ("s" if count > 1 else ""), prepare, lambda runner, _: work(runner, allow, remember), on_done)


def run_changes(store, changes, after=None) -> None:
    changes = list(changes)

    def done(result):
        if isinstance(result, BaseException):
            store.toast(str(result))
            return
        store.toast(result.message)
        if after:
            after(result)
    change_run(store, changes, lambda runner, allow, remember: ops.run_changes(changes, runner, "pkexec", remember, allow), done)


# ---------------------------------------------------------------- queue
def load_queue(store) -> None:
    """Read the shared queue again. A damaged or busy file is said, never overwritten."""
    store.queue_error, found = "", []
    try:
        ops.migrate(store.cfg, ui.bk.save_config)
        found = ops.entries()
        store.queue = ops.pending(store.cfg, found)
    except ops.ERRORS as exc:
        store.queue_error = str(exc)
        store.queue = ops._extras(store.cfg)
    store.queue_entries = found


def apply_queue(store) -> None:
    load_queue(store)
    changes = list(store.queue)
    if not changes:
        store.toast(store.queue_error or "There is nothing to run.")
        return

    def done(result):
        if isinstance(result, ops.uniq.QueueBusy):
            store.toast("The queue is already running (in another window or with `uni queue run`).")
        elif isinstance(result, BaseException):
            store.toast(str(result))
        else:
            store.toast("The queue is done." if not result.code else
                        "Not everything worked. What is left stays in the queue; see the terminal.")
        store.sync_queue()

    def work(runner, allow, remember):
        return ops.run_queue(store.cfg, runner, ui.bk.save_config, "pkexec", remember, allow)
    change_run(store, changes, work, done)


def build_queue(store) -> None:
    pg = store.queue_page
    load_queue(store)
    store.sync_queue_button()
    pg.clear()
    pg.fill_no = getattr(pg, "fill_no", 0) + 1
    pg.heading("Queue", "Collect what you want to change, then apply it in one go. " + (
        "Windows may ask for permission for each installer." if ui.bk.WINDOWS else
        "Packages that need your password are installed together, so you are asked once for them."))
    pg.v.addWidget(bar(button("History", lambda: store.go("history"), tip="What was run before")))
    if store.queue_error:
        pg.v.addWidget(plain(store.queue_error, "muted"))
    states = {(e.source, e.ref): e for e in store.queue_entries}
    finished = [e for e in store.queue_entries if e.state not in ops.uniq.PENDING]
    if not store.queue and not finished:
        pg.message("Nothing is queued.\nPress + next to an app, or “Add to queue” on its page.")
        pg.end()
        return
    apply = None
    if store.queue:
        count = len(store.queue)
        apply = button(f"Apply {count} change" + ("s" if count > 1 else ""), store.apply_queue, "primary")
        pg.v.addWidget(bar(apply, button("Clear", lambda: store.unqueue({c.key for c in store.queue}), "danger")))
    for change in store.queue:
        entry = states.get(change.key)
        note = f"  ·  failed: {entry.reason}" if entry is not None and entry.state == "failed" else ""
        row = QHBoxLayout()
        verb = ui.lbl(change.verb)
        verb.setStyleSheet(f"font-weight: 700; color: {ui.DANGER if change.remove else ui.GREEN};")
        verb.setMinimumWidth(70)
        row.addWidget(verb)
        words = QVBoxLayout()
        words.addWidget(plain(change.label, "h3"))
        words.addWidget(plain(f"{ui.SRC_NAME.get(change.source, change.source)}  ·  {change.ref}{note}", "muted"))
        row.addLayout(words, 1)
        row.addWidget(button("✕", lambda k=change.key: store.unqueue({k}), "round", f"Take {change.label} out of the queue"))
        frame = QFrame()
        frame.setObjectName("boxed")
        frame.setLayout(row)
        pg.v.addWidget(frame)
    if finished:
        pg.v.addSpacing(10)
        pg.v.addWidget(ui.lbl("Not waiting any more", "h3"))
        for e in finished:
            change = ops.change_of(e)
            row = [plain(f"{change.verb} {change.label}  ·  {e.state}" + (f": {e.reason}" if e.reason else ""), "muted")]
            if e.state in ops.uniq.FINISHED:
                row.append(bar(button("Retry", lambda i=e.id: edit_queue(store, "retry", i)),
                               button("Remove", lambda i=e.id: edit_queue(store, "remove", i))))
            pg.v.addWidget(box(*row))
        pg.v.addWidget(bar(button("Clear finished", lambda: edit_queue(store, "clear_finished"))))
    if store.queue:
        pg.v.addSpacing(10)
        preview = code("Working out what will change…", 150)
        preview.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        preview.setFixedHeight(150)
        pg.v.addWidget(ui.lbl("What will change", "h3"))
        pg.v.addWidget(preview)
        changes, remember = list(store.queue), store.cfg.get("remember_auth", True)
        try:
            lines = ops.commands(changes, remember)
            pg.v.addWidget(ui.lbl(f"What will run  ·  {len(lines)} command" + ("s" if len(lines) != 1 else ""), "h3"))
            pg.v.addWidget(ui.CopyBox("\n".join(lines), store))
        except ops.ERRORS as exc:
            pg.v.addWidget(plain(str(exc), "muted"))
            apply.setEnabled(False)
        load(pg, lambda: ops.summary(changes),
             lambda found: preview.setPlainText(str(found) if isinstance(found, Exception) else "\n".join(found)))
    pg.end()
    settle(pg)


def edit_queue(store, what: str, *args) -> None:
    try:
        getattr(ops.the_queue(), what)(*args)
    except ops.ERRORS as exc:
        store.toast(str(exc))
    store.sync_queue()


# ---------------------------------------------------------------- updates
def full_update(store) -> None:
    def done(result):
        store.refresh_update_count()
        if store.nav["updates"].isChecked():
            store.build_updates()
        if isinstance(result, BaseException):
            store.toast(str(result))
        else:
            store.toast("Everything is updated." if not result else "Some updates did not finish. The terminal below shows why.")
    propose(store, "Update everything", lambda: ops.update_all(store.cfg),
            lambda runner, steps: ops.recorded("update", [], steps, runner, "pkexec", stop_on_error=False), done)


def _updates_head(store, pg) -> None:
    pg.heading("Updates", ui.UPDATE_TEXT, "KEEP IT FRESH")
    pg.v.addWidget(bar(button("⟳  Update everything now", store.full_update, "primary"), button("⟳  Check again", store.build_updates)))


def build_updates(store) -> None:
    pg = store.updates_page
    pg.clear()
    _updates_head(store, pg)
    pg.message("Checking what can be updated…")
    pg.end()

    def show(found):
        pg.clear()
        _updates_head(store, pg)
        if isinstance(found, Exception):
            pg.v.addWidget(plain(f"Could not check for updates: {found}", "muted"))
        else:
            _show_updates(store, pg, found)
        pg.end()
    load(pg, lambda: ops.check_updates(store.cfg, with_plan=True), show)


def _show_updates(store, pg, found) -> None:
    store.set_update_count(found.count)
    if found.problem:
        pg.v.addWidget(box(ui.lbl("Update everything cannot run as things are", "h3"), plain(found.problem, "dim")))
    for report in found.failed:
        pg.v.addWidget(plain(f"{ui.SRC_NAME.get(report.source, report.source)}: could not check: {report.error}", "muted"))
    pg.v.addSpacing(6)
    if found.count:
        pg.v.addWidget(ui.lbl(f"{found.count} updates available", "h2"))
    else:
        pg.v.addWidget(ui.lbl("Nothing to update." if found.failed or found.hidden else "Everything is up to date.", "h2"))
    source = None
    for item in found.offered:
        if item.source != source:
            source = item.source
            count = sum(i.source == source for i in found.offered)
            pg.v.addWidget(ui.lbl(f"{ui.SRC_NAME.get(source, source)}  ·  {count}", "h3"))
        note = "  (version unknown until built)" if "version-unknown" in item.flags else ""
        buttons = [button("Rules ▾", tip=f"Hold, skip or pause updates of {item.name}")]
        buttons[0].clicked.connect(lambda _, i=item, b=buttons[0]: rule_menu(store, i).popup(b.mapToGlobal(b.rect().bottomLeft())))
        if ops.can_version(item.source):
            buttons.append(button("Versions…", lambda i=item: store.open_versions(i.source, i.name, i.old),
                                  tip=f"Other versions of {item.name}, downgrade or reinstall"))
        pg.v.addWidget(box(plain(f"{item.name}   {item.old or '?'} → {item.new or '?'}{note}"), bar(*buttons)))
    if found.hidden:
        pg.v.addSpacing(10)
        pg.v.addWidget(ui.lbl(f"Held back by rules  ·  {len(found.hidden)}", "h3"))
        for item, why in found.hidden:
            pg.v.addWidget(box(plain(f"{item.name}   {item.old or '?'} → {item.new or '?'}"),
                               plain(f"{ui.SRC_NAME.get(item.source, item.source)}  ·  {why}", "muted")))
    if found.rules:
        pg.v.addSpacing(10)
        pg.v.addWidget(ui.lbl("Your update rules", "h3"))
        for rule in found.rules:
            pg.v.addWidget(box(plain(f"{ui.SRC_NAME.get(rule.source, rule.source)}  {rule.name}: {rule.describe()}"),
                               bar(button("Remove rule", lambda r=rule: change_rule(store, lambda: ops.remove_rule(r))))))


def rule_menu(store, item) -> QMenu:
    menu = QMenu(store)
    menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    for choice, label in ops.RULE_CHOICES:
        if choice == "skip" and (not item.new or "version-unknown" in item.flags):
            continue
        menu.addAction(label, lambda c=choice: change_rule(store, lambda: ops.add_rule(item, c)))
    return menu


def change_rule(store, change) -> None:
    try:
        said = change()
    except ops.ERRORS as exc:
        store.toast(str(exc))
        return
    store.build_updates()
    store.refresh_update_count()
    store.toast(said or "Rule removed.")


# ---------------------------------------------------------------- history
def build_history(store) -> None:
    pg = store.history_page
    pg.clear()
    pg.heading("History", "What the store and the uni command line ran, newest first.")
    try:
        found = ops.history_entries()
    except ops.ERRORS as exc:
        pg.v.addWidget(plain(str(exc), "muted"))
        found = []
    if not found:
        pg.message("Nothing has been run yet.")
        pg.end()
        return
    pg.v.addWidget(bar(button("Export…", lambda: export_history(store)), button("Clear history", lambda: clear_history(store), "danger")))
    shown = getattr(store, "history_shown", 40)
    for entry in found[:shown]:
        buttons = [button("Details")]
        if entry.get("op") in ("install", "remove"):
            buttons += [button("Run again", lambda e=entry: requeue(store, e, False), tip="Queue the same changes again")]
            if entry.get("rc") == 0:
                buttons += [button("Revert", lambda e=entry: requeue(store, e, True), tip="Queue what undoes this")]
        frame = box(plain(ops.history_line(entry)), bar(*buttons))
        view = None

        def details(_=False, e=entry, f=frame):
            old = f.findChild(QPlainTextEdit)
            if old is not None:
                old.setVisible(old.isHidden())
            else:
                f.layout().addWidget(code(ops.history_text(e), 220))
        buttons[0].clicked.connect(details)
        pg.v.addWidget(frame)
    if len(found) > shown:
        def more():
            store.history_shown = shown + 80
            build_history(store)
        pg.v.addWidget(bar(button(f"Show older ({len(found) - shown} more)", more)))
    pg.end()


def requeue(store, entry: dict, revert: bool) -> None:
    try:
        ops.add(store.cfg, ops.history_changes(entry, revert), ui.bk.save_config)
    except ops.ERRORS as exc:
        store.toast(str(exc))
        return
    store.go("queue")
    store.toast("Queued. Check it, then apply.")


def export_history(store, path: str | None = None) -> None:
    if path is None:
        path, _ = QFileDialog.getSaveFileName(store, "Export the history", "uni-history.json", "JSON (*.json)",
                                              options=QFileDialog.Option.DontConfirmOverwrite)
    if not path:
        return
    try:
        ops.export_history(path)
    except FileExistsError:
        store.toast("That file exists already; nothing was written. Choose a new name.")
        return
    except ops.ERRORS as exc:
        store.toast(str(exc))
        return
    store.toast("History written to " + path)


def clear_history(store) -> None:
    if not store.confirm("Clear the history", "Delete the whole history, also what the uni command line ran?", "Delete"):
        return
    try:
        ops.clear_history()
    except ops.ERRORS as exc:
        store.toast(str(exc))
    build_history(store)


# ---------------------------------------------------------------- upkeep
def upkeep_run(store, op: str, source: str, produce, title: str) -> None:
    def prepare():
        steps = produce()
        if not steps:
            raise ValueError("There is nothing to do.")
        return steps, ["These commands will run:", *("  " + " ".join(s.argv) for s in steps)]

    def done(result):
        if isinstance(result, BaseException):
            store.toast(str(result))
        else:
            store.toast("Done." if not result else "That did not work. The terminal below shows what happened.")
        if store.stack.currentWidget() is store.upkeep_page:
            build_upkeep(store)
    propose(store, title, prepare,
            lambda runner, steps: ops.recorded(op, [{"source": source, "name": source}], steps, runner, "pkexec"), done)


def build_upkeep(store) -> None:
    pg = store.upkeep_page
    pg.clear()
    pg.heading("Upkeep", "Packages nothing needs any more, download caches, and settings files that updates left beside yours.")
    pg.message("Looking…")
    pg.end()

    def produce():
        sources, found = ops.upkeep_sources(), {}
        for source in sources:
            if source in ops.upkeep.ORPHANS:
                try:
                    found[source] = ops.orphans(source)
                except ops.ERRORS as exc:
                    found[source] = exc
        return sources, found, ops.leftovers()

    def show(result):
        pg.clear()
        pg.heading("Upkeep", "Packages nothing needs any more, download caches, and settings files that updates left beside yours.")
        pg.v.addWidget(bar(button("⟳  Look again", lambda: build_upkeep(store))))
        if isinstance(result, Exception):
            pg.v.addWidget(plain(str(result), "muted"))
            pg.end()
            return
        sources, found, (files, unread) = result
        pg.v.addWidget(ui.lbl("Unneeded packages", "h2"))
        if not found:
            pg.v.addWidget(plain("No package manager here can list them.", "muted"))
        for source, names in found.items():
            name = ui.SRC_NAME.get(source, source)
            if isinstance(names, Exception):
                pg.v.addWidget(box(plain(f"{name}: {names}", "muted")))
            elif not names:
                pg.v.addWidget(box(plain(f"{name}: none", "muted")))
            else:
                remove = button(f"Remove these {len(names)}…", lambda s=source, n=names: upkeep_run(
                    store, "orphans", s, lambda: ops.orphan_steps(s, n), "Remove unneeded packages"), "danger")
                pg.v.addWidget(box(plain(f"{name}  ·  {len(names)}", "h3"), code("\n".join(names), 120), bar(remove)))
        pg.v.addSpacing(10)
        pg.v.addWidget(ui.lbl("Download caches", "h2"))
        for source in sources:
            name = ui.SRC_NAME.get(source, source)
            row, keep = [], None
            if ops.can_keep_versions(source):
                keep = QSpinBox()
                keep.setRange(0, 20)
                keep.setValue(3)
                keep.setPrefix("Keep ")
                keep.setSuffix(" versions")
                keep.setAccessibleName("Versions of each package to keep")
                row.append(keep)
            row.append(button(f"Clean {name}…", lambda s=source, k=keep: clean(store, s, k)))
            pg.v.addWidget(box(bar(*row)))
        pg.v.addSpacing(10)
        pg.v.addWidget(ui.lbl("Settings files waiting to be merged", "h2"))
        if files:
            pg.v.addWidget(plain("An update kept your file and put its own beside it (or the other way round). "
                                 "Compare and merge them by hand.", "dim"))
            pg.v.addWidget(code("\n".join(files), 160))
        else:
            pg.v.addWidget(plain("None found under /etc.", "muted"))
        if unread:
            pg.v.addWidget(plain(f"{unread} folder(s) can only be read by root and were not searched.", "muted"))
        pg.end()
    load(pg, produce, show)


def clean(store, source: str, keep) -> None:
    count = None if keep is None else keep.value()
    upkeep_run(store, "clean", source, lambda: ops.clean_steps(source, count), "Delete cached downloads")


# ---------------------------------------------------------------- an app page: other versions, build files
def detail_tabs(pkg) -> list[tuple[str, object]]:
    """Extra tabs an app page gets for this package."""
    found = []
    if pkg.installed and ops.can_version(pkg.source):
        found.append(("Versions", versions_tab))
    if pkg.source in ops.BUILD_SOURCES:
        found.append(("Build files", files_tab))
    return found


def versions_tab(store, body, pkg) -> None:
    source, name = pkg.source, pkg.name if pkg.source != "flatpak" else pkg.app_id
    body.v.addWidget(plain("Put another version in place, or install this one again.", "dim"))
    if source in ops.versions.REINSTALLABLE:
        body.v.addWidget(bar(button("Reinstall", lambda: version_run(store, pkg, source, name, None))))
    if source not in ops.versions.LISTABLE:
        body.v.addWidget(plain("This source cannot list other versions.", "muted"))
        body.end()
        return
    hold = QCheckBox("Hold the chosen version afterwards")
    hold.setChecked(True)
    body.v.addWidget(hold)
    waiting = plain("Looking for versions…", "muted")
    body.v.addWidget(waiting)
    body.end()

    def show(found):
        if isinstance(found, Exception) or not found:
            waiting.setText(str(found) if found else "No other versions found." + (
                " (pacman can only go back to what is still in its cache.)" if source == "pacman" else ""))
            return
        waiting.setText(f"{len(found)} versions")
        at = body.v.indexOf(waiting) + 1
        for number, version in enumerate(found[:60]):
            use = button("Use this version", lambda v=version: version_run(store, pkg, source, name, v, hold.isChecked()),
                         tip=f"Install version {version} of {name}")
            body.v.insertWidget(at + number, box(plain(version), bar(use)))
    load(body, lambda: ops.other_versions(source, name), show)


def version_run(store, pkg, source: str, name: str, version: str | None, hold: bool = False) -> None:
    title = f"Reinstall {name}" if version is None else f"Replace {name} with version {version}"

    def prepare():
        steps = ops.version_steps(source, name, version)
        lines = ["These commands will run:", *("  " + " ".join(s.argv) for s in steps)]
        if version is not None and not hold:
            lines.append("The next update will replace it again.")
        return steps, lines

    def done(result):
        if isinstance(result, BaseException):
            store.toast(str(result))
        else:
            store.toast("Done." if not result else "That did not work. The terminal below shows what happened.")
    propose(store, title, prepare,
            lambda runner, steps: ops.run_version(source, name, version, steps, runner, "pkexec", hold), done)


def files_tab(store, body, pkg) -> None:
    body.v.addWidget(plain("The build script, as it is online now. Read it before installing; nothing in it is run here.", "dim"))
    body.end()
    show_file(store, body, pkg, "PKGBUILD")


def show_file(store, body, pkg, file: str) -> None:
    while body.v.count() > 1:
        item = body.v.takeAt(1)
        if item.widget():
            item.widget().deleteLater()
    waiting = plain(f"Fetching {file}…", "muted")
    body.v.addWidget(waiting)
    body.end()

    def show(found):
        if isinstance(found, Exception):
            waiting.setText(str(found))
            return
        waiting.setText("\n".join(ops.build_notes(found)))
        at = body.v.indexOf(waiting) + 1
        others = [f for f in dict.fromkeys(["PKGBUILD", found.install_file]) if f and f != file]
        if others:
            body.v.insertWidget(at, bar(*[button(f"Show {f}", lambda f=f: show_file(store, body, pkg, f)) for f in others]))
            at += 1
        body.v.insertWidget(at, code(found.text, 360))
    load(body, lambda: ops.build_file(pkg.source, pkg.name, file), show)
