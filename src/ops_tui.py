# SPDX-License-Identifier: GPL-3.0-or-later
"""The terminal store's side of the queue, updates and rules, history, upkeep, versions and build files.
`ops` does the work; `app` is the running StoreTUI. Text from outside is shown as text, never as markup."""
from __future__ import annotations

import os
import subprocess

from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, OptionList, Static
from textual.widgets.option_list import Option

import ops


class Confirm(ModalScreen):
    BINDINGS = [Binding("escape", "no", "No")]

    def __init__(self, question: str, details: str = ""):
        super().__init__()
        self.question, self.details = question, details

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Static(Text(self.question))
            if self.details:
                with VerticalScroll(classes="long"):
                    yield Static(Text(self.details), id="details")
            with Horizontal(classes="buttons"):
                yield Button("No", id="no", variant="primary")
                yield Button("Yes", id="yes")

    def action_no(self):
        self.dismiss(False)

    @on(Button.Pressed)
    def pressed(self, event):
        self.dismiss(event.button.id == "yes")


class Choose(ModalScreen):
    """One of a few things to do. Dismisses with the chosen id, or None."""
    BINDINGS = [Binding("escape", "dismiss(None)", "Close")]

    def __init__(self, title: str, choices: list):
        super().__init__()
        self.heading, self.choices = title, choices

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Label(Text(self.heading, style="bold"))
            yield OptionList(*[Option(Text(label), id=key) for key, label in self.choices], id="choices", classes="long")
            yield Button("Close", id="close")

    @on(OptionList.OptionSelected)
    def picked(self, event):
        self.dismiss(event.option.id)

    @on(Button.Pressed)
    def closed(self):
        self.dismiss(None)


class Reader(ModalScreen):
    BINDINGS = [Binding("escape", "dismiss(None)", "Close")]

    def __init__(self, title: str, text: str, choices: list = ()):
        super().__init__()
        self.heading, self.text, self.choices = title, text, list(choices)

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog", classes="tall"):
            yield Label(Text(self.heading, style="bold"))
            with VerticalScroll(classes="long"):
                yield Static(Text(self.text), id="text")
            with Horizontal(classes="buttons"):
                yield Button("Close", id="close", variant="primary")
                for number, (_key, label) in enumerate(self.choices):
                    yield Button(label, id=f"choice-{number}")

    @on(Button.Pressed)
    def pressed(self, event):
        number = event.button.id.partition("-")[2]
        self.dismiss(self.choices[int(number)][0] if number else None)


def runner(argv: list, title: str):
    """Commands run in the real terminal; only the snapshot number is read back."""
    print(f"\n== {title}\n$ {' '.join(argv)}", flush=True)
    capture = "--print-number" in argv
    try:
        done = subprocess.run(ops.unib.resolve_argv(argv), check=False, text=True,
                              stdout=subprocess.PIPE if capture else None)
    except OSError as exc:
        print(f"error: {exc}")
        return 127, [str(exc)]
    return done.returncode, (done.stdout or "").splitlines()


def hand_over(app, work):
    """Leave the screen, run `work(runner)` in the terminal, wait for Enter, come back. Errors are returned."""
    with app.suspend():
        try:
            result = work(runner)
        except KeyboardInterrupt:
            result = ValueError("Stopped; check what is installed.")
        except ops.ERRORS as exc:
            result = exc
            print(f"error: {exc}")
        try:
            input("\nPress Enter to return to the store…")
        except (EOFError, KeyboardInterrupt):
            pass
    return result


def propose(app, title: str, prepare, work, done) -> None:
    """`prepare()` (read-only) returns (plan, summary lines); only a yes runs `work(runner, plan)`."""
    app.notify("Working out what will change…", timeout=3)

    def ask(found):
        plan, lines = found

        def decided(yes):
            if not yes:
                app.notify("Nothing was changed.")
                return
            result = app.hand_over(lambda run: work(run, plan))
            if isinstance(result, BaseException):
                app.notify(str(result), severity="error", markup=False)
                app.show_queue()
            else:
                done(result)
        app.push_screen(Confirm(title + "?", "\n".join(lines) or "The package managers cannot say in advance what changes."),
                        decided)
    app.in_background(prepare, ask, "propose")


def change_run(app, changes, work) -> None:
    """Foreign managers confirmed, summary shown, then `work(runner, allow_foreign, remember, sudo)`."""
    try:
        others, sudo = ops.foreign(changes), ops.priv()
    except ops.ERRORS as exc:
        app.notify(str(exc), severity="error", markup=False)
        return
    remember = ops.bk.load_config().get("remember_auth", True)

    def go(allow):
        def prepare():
            ops.commands(changes, remember)          # says now why something cannot run
            return None, ops.summary(changes)

        def done(result):
            app.notify(result.message if not result.code else result.message + " What is left stays queued.",
                       severity="warning" if result.code else "information", markup=False)
            app.show_queue()
        count = len(changes)
        propose(app, f"Run {count} change" + ("s" if count > 1 else ""), prepare,
                lambda run, _: work(run, allow, remember, sudo), done)
    if not others:
        go(False)
        return
    app.push_screen(Confirm(f"{', '.join(others)} is not this system's package manager. Using it can damage the system. "
                            "Use it anyway?"), lambda yes: go(True) if yes else app.notify("Nothing was changed."))


def run_changes(app, changes) -> None:
    changes = list(changes)
    change_run(app, changes, lambda run, allow, remember, sudo: ops.run_changes(changes, run, sudo, remember, allow))


def apply_queue(app) -> None:
    app.show_queue()
    if app.queue:
        change_run(app, list(app.queue),
                   lambda run, allow, remember, sudo: ops.run_queue(app.cfg, run, ops.bk.save_config, sudo, remember, allow))


def update_all(app) -> None:
    try:
        sudo = ops.priv()
    except ops.ERRORS as exc:
        app.notify(str(exc), severity="error", markup=False)
        return
    propose(app, "Update everything now", lambda: ops.update_all(app.cfg),
            lambda run, steps: ops.recorded("update", [], steps, run, sudo, stop_on_error=False),
            lambda code: app.notify("Everything is updated." if not code else "Some updates did not finish."))


# ---------------------------------------------------------------- updates
def update_rows(found) -> list:
    rows = [("offered", item, "") for item in found.offered]
    rows += [("hidden", item, why) for item, why in found.hidden]
    rows += [("rule", rule, rule.describe()) for rule in found.rules]
    rows += [("failed", report, "could not check: " + report.error) for report in found.failed]
    return rows


def update_line(row, names: dict) -> tuple:
    kind, thing, note = row
    source = names.get(thing.source, thing.source)
    if kind == "rule":
        return source, thing.name, "", "", "rule: " + note
    if kind == "failed":
        return source, "", "", "", note
    return source, thing.name, thing.old, thing.new, ("held back: " + note if kind == "hidden" else "")


def update_chosen(app, row) -> None:
    kind, thing, note = row
    if kind == "failed":
        app.push_screen(Reader(thing.source, note))
        return
    choices = []
    if kind == "offered":
        choices += [(c, label) for c, label in ops.RULE_CHOICES
                    if c != "skip" or (thing.new and "version-unknown" not in thing.flags)]
    if kind == "rule":
        choices.append(("unrule", "Remove this rule"))
    elif ops.can_version(thing.source):
        choices.append(("versions", "Other versions, downgrade, reinstall"))
    if not choices:
        app.notify(note or "Remove the rule in the list below to offer this update again.", markup=False)
        return

    def decided(choice):
        if choice is None:
            return
        if choice == "versions":
            show_versions(app, thing.source, thing.name)
            return
        try:
            said = ops.remove_rule(thing) if choice == "unrule" else ops.add_rule(thing, choice)
        except ops.ERRORS as exc:
            app.notify(str(exc), severity="error", markup=False)
            return
        app.notify(said or "Rule removed.", markup=False)
        app.load_updates()
    app.push_screen(Choose(thing.name, choices), decided)


# ---------------------------------------------------------------- versions and build files
def show_versions(app, source: str, name: str) -> None:
    def ready(found):
        choices = [("", "Reinstall what is installed")] if source in ops.versions.REINSTALLABLE else []
        choices += [(v, f"Version {v}") for v in found[:60]]
        if not choices:
            app.notify("No other versions found.")
            return

        def decided(choice):
            if choice is None:
                return
            if choice == "":
                version_run(app, source, name, None, False)
                return
            app.push_screen(Choose(f"{name} {choice}", [("hold", "Install and hold at this version"),
                                                        ("once", "Install; the next update replaces it")]),
                            lambda how: how and version_run(app, source, name, choice, how == "hold"))
        app.push_screen(Choose(f"Versions of {name}", choices), decided)
    app.in_background(lambda: ops.other_versions(source, name), ready, "versions")


def version_run(app, source: str, name: str, version: str | None, hold: bool) -> None:
    try:
        sudo = ops.priv()
    except ops.ERRORS as exc:
        app.notify(str(exc), severity="error", markup=False)
        return

    def prepare():
        steps = ops.version_steps(source, name, version)
        return steps, ["These commands will run:", *("  " + " ".join(s.argv) for s in steps)]
    propose(app, f"Reinstall {name}" if version is None else f"Replace {name} with version {version}", prepare,
            lambda run, steps: ops.run_version(source, name, version, steps, run, sudo, hold),
            lambda code: app.notify("Done." if not code else "That did not work."))


def show_build_file(app, source: str, name: str, file: str = "PKGBUILD") -> None:
    app.notify(f"Fetching {file}…", timeout=3)

    def ready(found):
        other = found.install_file if file == "PKGBUILD" else "PKGBUILD"
        text = "\n".join(ops.build_notes(found)) + "\n\n" + found.text
        app.push_screen(Reader(f"{file} of {name}", text, [(other, f"Show {other}")] if other else []),
                        lambda chosen: chosen and show_build_file(app, source, name, chosen))
    app.in_background(lambda: ops.build_file(source, name, file), ready, "buildfile")


# ---------------------------------------------------------------- history
def load_history(app) -> None:
    app.in_background(ops.history_entries, lambda found: app.fill("history", found, history_line), "history")


def history_line(entry: dict) -> tuple:
    import time

    names = " ".join(str(p.get("name")) for p in entry.get("packages", []))
    return (time.strftime("%m-%d %H:%M", time.localtime(entry.get("time", 0))), ops.preview.clean(str(entry.get("op", ""))),
            ops.preview.clean(str(entry.get("reason", ""))), ops.preview.clean(names)[:80])


def history_chosen(app, entry: dict) -> None:
    choices = []
    if entry.get("op") in ("install", "remove"):
        choices.append(("again", "Run again (queue)"))
        if entry.get("rc") == 0:
            choices.append(("revert", "Revert (queue)"))

    def decided(choice):
        if choice is None:
            return
        try:
            ops.add(app.cfg, ops.history_changes(entry, choice == "revert"), ops.bk.save_config)
        except ops.ERRORS as exc:
            app.notify(str(exc), severity="error", markup=False)
            return
        app.show_queue()
        app.notify("Queued. Check the Queue tab, then apply.")
    app.push_screen(Reader("History entry", ops.history_text(entry), choices), decided)


def export_history(app, path: str) -> None:
    path = os.path.expanduser(path.strip())
    if not path:
        app.notify("Give the file a name first.")
        return
    try:
        ops.export_history(path)
    except FileExistsError:
        app.notify("That file exists already; nothing was written.", severity="warning")
        return
    except ops.ERRORS as exc:
        app.notify(str(exc), severity="error", markup=False)
        return
    app.notify("History written to " + path, markup=False)


def clear_history(app) -> None:
    def decided(yes):
        if yes:
            try:
                ops.clear_history()
            except ops.ERRORS as exc:
                app.notify(str(exc), severity="error", markup=False)
            load_history(app)
    app.push_screen(Confirm("Delete the whole history, also what the uni command line ran?"), decided)


# ---------------------------------------------------------------- upkeep
def upkeep_rows() -> list:
    """(what, source, detail, data)"""
    rows = []
    sources = ops.upkeep_sources()
    for source in sources:
        if source in ops.upkeep.ORPHANS:
            try:
                names = ops.orphans(source)
                rows.append(("Unneeded", source, f"{len(names)}: {' '.join(names)}" if names else "none", names))
            except ops.ERRORS as exc:
                rows.append(("Unneeded", source, ops.preview.clean(str(exc)), []))
    rows += [("Cache", source, "clean the download cache", None) for source in sources]
    files, unread = ops.leftovers()
    rows += [("Settings file", "", path, path) for path in files]
    if unread:
        rows.append(("Settings file", "", f"{unread} folder(s) need root and were not searched", None))
    return rows


def load_upkeep(app) -> None:
    app.in_background(upkeep_rows, lambda rows: app.fill("upkeep", rows, lambda r: r[:3]), "upkeep")


def upkeep_run(app, op: str, source: str, produce, title: str) -> None:
    try:
        sudo = ops.priv()
    except ops.ERRORS as exc:
        app.notify(str(exc), severity="error", markup=False)
        return

    def prepare():
        steps = produce()
        if not steps:
            raise ValueError("There is nothing to do.")
        return steps, ["These commands will run:", *("  " + " ".join(s.argv) for s in steps)]

    def done(code):
        app.notify("Done." if not code else "That did not work.")
        load_upkeep(app)
    propose(app, title, prepare, lambda run, steps: ops.recorded(op, [{"source": source, "name": source}], steps, run, sudo), done)


def upkeep_chosen(app, row) -> None:
    what, source, detail, data = row
    if what == "Unneeded" and data:
        app.push_screen(Reader(f"Unneeded packages ({source})", "\n".join(data), [("remove", "Remove them…")]),
                        lambda c: c and upkeep_run(app, "orphans", source, lambda: ops.orphan_steps(source, data),
                                                   "Remove unneeded packages"))
    elif what == "Cache":
        keeps = [("3", "Keep the 3 newest versions"), ("1", "Keep the newest version"), ("0", "Remove every cached package")] \
            if ops.can_keep_versions(source) else [("all", "Clean it")]
        app.push_screen(Choose(f"Download cache ({source})", keeps), lambda c: c and upkeep_run(
            app, "clean", source, lambda: ops.clean_steps(source, None if c == "all" else int(c)), "Delete cached downloads"))
    else:
        app.push_screen(Reader(what, detail))
