# SPDX-License-Identifier: GPL-3.0-or-later
"""The engine's queue, history, update rules, versions and upkeep, as the window and the terminal use them.

No interface code here. Anything that changes the system is run by a `runner` the front end gives:

    runner(argv, title) -> (exit code, output lines)     raises KeyboardInterrupt when the user stops it

so commands appear in the window's terminal or the real one. Every run is snapshotted (when UNI's snapper
setting says so) and written to UNI's history.
"""
from __future__ import annotations

import dataclasses
import os
import time
from dataclasses import dataclass, field
from datetime import date, timedelta

import engine  # noqa: F401  (finds UNI)
from uni import backends as unib, config, detect, queue as uniq, transaction
from uni.engine import (actions, addons, appimage, backend as bk, buildfiles, files, history, preview, rules, system, updates,
                        upkeep, versions)

# what a front end can expect to go wrong; every one of them carries a message fit to show
ERRORS = (uniq.QueueBusy, config.ConfigError, files.FileError, rules.RulesError, unib.BackendError, buildfiles.BuildFileError,
          transaction.UnsafeCommand, ValueError, OSError)
WINDOWS = bk.WINDOWS
ORIGIN = "store"


def native() -> str:
    return system.family() or system.native()


def backends() -> dict:
    return unib.make_backends(config.load())


def priv() -> str:
    """What puts a command in front of root: the terminal store uses UNI's own setting."""
    return config.load()["general"]["sudo"]


def foreign(changes) -> list[str]:
    base = native()
    return sorted({c.source for c in changes if detect.is_foreign(c.source, base)})


# ---------------------------------------------------------------- the queue
def the_queue() -> uniq.Queue:
    return uniq.Queue()


def _labels_file():
    return config.state_dir() / "store-labels.json"


def _labels() -> dict:
    """Names and icons of queued apps: UNI's queue keeps references only. Losing them costs only looks."""
    try:
        data = files.load(_labels_file(), "store-labels")
        return dict(data["labels"]) if data else {}
    except (files.FileError, KeyError, TypeError, ValueError):
        return {}


def _remember(changes) -> None:
    kept = _labels()
    kept.update({f"{c.source} {c.ref}": [c.label, c.icon] for c in changes})
    files.save(_labels_file(), "store-labels", {"labels": dict(list(kept.items())[-2000:])})


def _action(change) -> uniq.Action:
    remote = "flathub" if change.source == "flatpak" and not change.remove else None
    return uniq.Action("remove" if change.remove else "install", change.source, change.ref, remote)


def _change(entry, labels: dict):
    known = labels.get(f"{entry.source} {entry.ref}")
    label, icon = known if isinstance(known, list) and len(known) == 2 else (entry.ref, "")
    return actions.Change(entry.source, entry.ref, label, entry.op == "remove", icon)


def _extras(cfg: dict) -> list:
    """Changes in the store's own settings: those not yet moved, and the few UNI's queue cannot hold
    (a reference with spaces, as some Windows programs have)."""
    found = []
    for raw in cfg.get("queue", []):
        try:
            found.append(actions.Change(**raw))
        except TypeError:
            continue
    return found


def _holdable(change) -> bool:
    try:
        uniq._check(_action(change))
    except ValueError:
        return False
    return True


def add(cfg: dict, changes, save) -> None:
    """Queue these changes. `save(cfg)` writes the store's settings when they had to change."""
    changes = list(changes)
    if not changes:
        return
    keys = {c.key for c in changes}
    held = [c for c in changes if _holdable(c)]
    _remember(held)
    if held:
        the_queue().add(*[_action(c) for c in held], origin=ORIGIN)
    kept = [c for c in _extras(cfg) if c.key not in keys] + [c for c in changes if not _holdable(c)]
    _set_extras(cfg, kept, save)


def _set_extras(cfg: dict, kept: list, save) -> None:
    new = [dataclasses.asdict(c) for c in kept]
    if new != cfg.get("queue", []):
        cfg["queue"] = new
        save(cfg)


def migrate(cfg: dict, save) -> None:
    """Items queued by an older store move into UNI's queue. Nothing is dropped: on any error they stay."""
    old = _extras(cfg)
    if any(_holdable(c) for c in old):
        add(cfg, old, save)


def entries() -> list:
    return the_queue().items()


def pending(cfg: dict, found: list | None = None) -> list:
    """What is still to be done, as the front ends' changes."""
    labels = _labels()
    queued = [_change(e, labels) for e in (entries() if found is None else found) if e.state in uniq.PENDING]
    keys = {c.key for c in queued}
    return queued + [c for c in _extras(cfg) if c.key not in keys]


def change_of(entry):
    return _change(entry, _labels())


def drop(cfg: dict, keys, save) -> None:
    q = the_queue()
    for e in q.items():
        if (e.source, e.ref) in keys and e.state != "running":
            q.remove(e.id)
    _set_extras(cfg, [c for c in _extras(cfg) if c.key not in keys], save)


# ---------------------------------------------------------------- what would happen
def summary(changes) -> list[str]:
    """The transaction summary as plain lines. Read-only."""
    lines, unsafe = [], []
    for removing in (True, False):
        items = []
        for c in (c for c in changes if c.remove == removing):
            source = "pacman" if removing and c.source == "aur" else c.source      # pacman removes AUR packages
            (items.append((source, c.ref)) if preview.safe_name(c.ref) else unsafe.append(c))
        if items:
            lines += preview.summarize("remove" if removing else "install", items).render()[1:]
    lines += [preview.clean(f"  to {c.verb.lower()}: {c.source} {c.label} (no further details)") for c in unsafe]
    return lines


def commands(changes, remember: bool = True) -> list[str]:
    """The commands these changes would run. ValueError when they cannot run. Foreign managers' commands
    are shown too; whether they may run is asked separately."""
    changes = list(changes)
    available = _available({c.source for c in changes}, remember)
    return [" ".join(s.argv) for s in uniq.compose([_action(c) for c in changes], available)]


# ---------------------------------------------------------------- running
def _installed(source: str, ref: str, real) -> bool:
    if source == "appimage":
        return ref in appimage.load()
    if source == "addon":
        return ref.split(":")[1:2] != [] and ref.split(":")[1] in addons.load()
    if source == "wine":
        return os.path.exists(ref)
    if real is None:
        raise unib.BackendError(source, "cannot tell whether this is installed")
    return real.installed(ref)


class _StoreSource:
    """A source as UNI's queue sees it, making the store's commands (one helper call for what needs root)."""

    def __init__(self, source: str, real, remember: bool):
        self.source, self.real, self.remember = source, real, remember

    def _steps(self, cands, removing: bool) -> list:
        labels = _labels()
        changes = [_change(uniq.Entry(0, "remove" if removing else "install", self.source, c.ref), labels) for c in cands]
        made = [unib.Step(s.argv, label=s.title, ok_codes=s.ok_codes) for s in actions.plan(changes, self.remember)]
        if made:
            return made
        # sources the store has no commands of its own for (brew, nix...): UNI's, as `uni queue run` would
        if self.real is None:
            raise ValueError(f"'{self.source}' cannot {'remove' if removing else 'install'} here")
        return self.real.remove(cands, True, frozenset()) if removing else self.real.install(cands, True)

    def install(self, cands, yes=True):
        return self._steps(cands, False)

    def remove(self, cands, yes=True, flags=frozenset()):
        return self._steps(cands, True)

    def installed(self, ref):
        return _installed(self.source, ref, self.real)


def _available(wanted: set, remember: bool) -> dict:
    real, base = backends(), native()
    found = {}
    for source in wanted:
        if not detect.is_foreign(source, base):
            found[source] = _StoreSource(source, real.get(source), remember)
        elif source in real:
            found[source] = real[source]          # another system's manager runs its own commands
    return found


class Snapshot:
    """One pre/post snapper pair around everything a run does, taken only when something really runs."""

    def __init__(self, runner, label: str, sudo: str):
        self.runner, self.desc, self.sudo, self.number, self.cfg = runner, f"uni: {label}", sudo, None, config.load()

    def _argv(self, kind: str) -> list:
        argv = transaction.snapshot_argv(kind, self.desc, self.number)
        return argv if transaction.is_root() else [self.sudo, *argv]

    def before(self) -> None:
        if self.number is not None or WINDOWS or not transaction.snapper_enabled(self.cfg):
            return
        rc, out = self.runner(self._argv("pre"), "Snapshot before the changes")
        number = next((line.strip() for line in reversed(out) if line.strip().isdigit()), None)
        if rc or number is None:
            raise transaction.UnsafeCommand("snapper pre-snapshot failed; nothing was changed")
        self.number = number

    def after(self) -> None:
        if self.number is not None:
            try:
                self.runner(self._argv("post"), "Snapshot after the changes")
            except KeyboardInterrupt:
                pass                    # the history entry must still be written


def _run_steps(steps, label: str, runner, sudo: str, emit) -> int:
    """UNI steps, one after another; the first failure ends them. Root steps get `sudo` in front."""
    for step in steps:
        transaction.check_safe(step)
    rc = 0
    for step in steps:
        for attempt in [step, *step.fallback]:
            argv = attempt.argv
            if attempt.root and not transaction.is_root() and not WINDOWS:
                quiet = ["env", "DEBIAN_FRONTEND=noninteractive"] if sudo == "pkexec" and argv[0] in ("apt", "apt-get") else []
                argv = [sudo, *quiet, *argv]
            rc, out = runner(argv, attempt.label or label)
            for line in out:
                emit(line)
            rc = attempt.result(rc)
            if rc == 0:
                break
        if rc:
            break
    return rc


@dataclass
class Result:
    code: int = 0
    done: set = field(default_factory=set)       # keys of the changes that were made
    notes: list = field(default_factory=list)    # why something did not run

    @property
    def message(self) -> str:
        if self.code == 0:
            return "Done."
        return "Not everything worked. " + ("; ".join(dict.fromkeys(self.notes)) or "The terminal shows what happened.")


def _run(q: uniq.Queue, runner, sudo: str, remember: bool, allow_foreign: bool) -> Result:
    waiting = [e for e in q.items() if e.state in uniq.PENDING]
    result = Result()
    if not waiting:
        return result
    label = f"queue of {len(waiting)}"
    snapshot = Snapshot(runner, label, sudo)

    def execute(steps, step_label, info, emit):
        snapshot.before()
        info["snapshot"] = snapshot.number
        return _run_steps(steps, step_label, runner, sudo, emit)

    refs = {}

    def heard(event):
        if event["type"] == "started":
            refs[event["op"]] = (event["source"], event["name"])
        elif event["type"] == "done" and "ok" in event:
            if event["ok"]:
                result.done.add(refs[event["op"]])
            else:
                result.notes.append(f"{refs[event['op']][1]}: {event['reason']}")

    try:
        result.code = q.run(_available({e.source for e in waiting}, remember), execute, native(), True, allow_foreign,
                            ORIGIN, heard)
    except KeyboardInterrupt:
        result.code, result.notes = 130, ["Stopped; check what is installed."]
    finally:
        snapshot.after()
        bk.refresh_installed()
    return result


def run_queue(cfg: dict, runner, save, sudo: str, remember: bool = True, allow_foreign: bool = False) -> Result:
    """Run what is queued. QueueBusy when `uni queue run` or another window is at it."""
    result = _run(the_queue(), runner, sudo, remember, allow_foreign)
    extra = [c for c in _extras(cfg) if not _holdable(c)]
    if extra and result.code != 130:
        other = run_unqueued(extra, runner, sudo, remember)
        result.code, result.done, result.notes = result.code or other.code, result.done | other.done, result.notes + other.notes
        _set_extras(cfg, [c for c in _extras(cfg) if c.key not in other.done], save)
    return result


def run_changes(changes, runner, sudo: str, remember: bool = True, allow_foreign: bool = False) -> Result:
    """Run these changes now, leaving the user's queue alone. History and snapshots as for the queue."""
    changes = list(changes)
    held = [c for c in changes if _holdable(c)]
    result = Result()
    if held:
        path = config.state_dir() / f"store-run-{os.getpid()}.json"
        private = uniq.Queue(path)
        try:
            _remember(held)
            private.clear()
            private.add(*[_action(c) for c in held], origin=ORIGIN)
            result = _run(private, runner, sudo, remember, allow_foreign)
        finally:
            for leftover in (path, path.with_name(path.name + ".lock"), path.with_name(path.name + ".run.lock")):
                leftover.unlink(missing_ok=True)
    rest = [c for c in changes if not _holdable(c)]
    if rest and result.code != 130:
        other = run_unqueued(rest, runner, sudo, remember)
        result.code, result.done, result.notes = result.code or other.code, result.done | other.done, result.notes + other.notes
    return result


def run_unqueued(changes, runner, sudo: str, remember: bool = True) -> Result:
    result = Result()
    _remember(changes)
    for c in changes:
        try:
            steps = uniq.compose([_action(c)], _available({c.source}, remember))
            rc = recorded("remove" if c.remove else "install", [{"source": c.source, "name": c.ref}], steps, runner, sudo)
        except (ValueError, unib.BackendError) as exc:
            rc = 1
            result.notes.append(str(exc))
        if rc == 0:
            result.done.add(c.key)
        result.code = result.code or rc
        if rc == 130:
            break
    return result


def recorded(op: str, packages: list, steps: list, runner, sudo: str, stop_on_error: bool = True) -> int:
    """Run steps that are not queue actions (update, downgrade, cleaning...) with a snapshot and a history entry."""
    if not steps:
        return 0
    started, output, rc = time.time(), [], 0
    snapshot = Snapshot(runner, op, sudo)
    snapshot.before()
    try:
        for step in steps:
            code = _run_steps([step], step.label or op, runner, sudo, output.append)
            rc = rc or code
            if code and stop_on_error:
                break
    except KeyboardInterrupt:
        rc = 130
    finally:
        snapshot.after()
        history.record(op, packages, [s.argv for s in steps], rc, started, ORIGIN, output, snapshot.number)
        bk.refresh_installed()
    return rc


# ---------------------------------------------------------------- updates and rules
def update_backends(cfg: dict) -> dict:
    """The sources "everything" means here: UNI's, plus the language sources ticked in the store."""
    found = backends()
    for source in bk.enabled_languages(cfg) if getattr(detect, "LANGUAGE_SOURCES", ()) else ():
        if source in found:
            found[source].options = {**found[source].options, "enabled": True}
    return updates.with_helper(found, native())


@dataclass
class Updates:
    offered: list
    hidden: list          # (item, why)
    failed: list          # reports of sources that could not be asked
    rules: list
    problem: str = ""     # why "update everything" cannot run as asked

    @property
    def count(self) -> int:
        return len(self.offered)


def check_updates(cfg: dict, with_plan: bool = False) -> Updates:
    reports = updates.check(update_backends(cfg), native())
    problem, found = "", []
    try:
        found = [r for r in rules.load() if not r.expired(date.today())]
    except rules.RulesError as exc:
        problem = str(exc)
    offered, hidden = rules.apply([i for r in reports for i in r.items], found, date.today())
    if with_plan and not problem:
        try:
            actions.update_plan(cfg.get("remember_auth", True))
        except ValueError as exc:
            problem = str(exc)
    return Updates(offered, hidden, [r for r in reports if not r.ok], found, problem)


def update_all(cfg: dict) -> tuple[list, list[str]]:
    """(UNI steps, summary lines). ValueError says which part cannot be updated without breaking a rule."""
    steps = [unib.Step(s.argv, label=s.title, ok_codes=s.ok_codes) for s in actions.update_plan(cfg.get("remember_auth", True))]
    if not steps:
        raise ValueError("There is nothing to run.")
    available = update_backends(cfg)
    return steps, updates.pending(available, updates.selected(available, native())).render()[1:]


RULE_CHOICES = (("hold", "Hold (never update)"), ("skip", "Skip this version"), ("pause7", "Pause for 7 days"),
                ("pause30", "Pause for 30 days"), ("patch", "Only patch updates"), ("minor", "Only minor and patch updates"))


def add_rule(item, choice: str) -> str:
    kind, value = choice, ""
    if choice == "skip":
        value = item.new
    elif choice.startswith("pause"):
        kind, value = "pause", (date.today() + timedelta(days=int(choice[5:]))).isoformat()
    elif choice in rules.LEVELS:
        kind, value = "level", choice
    rules.add(rules.Rule(item.source, item.name, kind, value))
    text = f"{item.name}: {rules.Rule(rules.source_id(item.source), item.name, kind, value).describe()}"
    if kind == "hold" and item.source in updates.ROLLING:
        text += ". Holding a system package on a rolling system risks a partial upgrade; remove the hold when you can."
    return text


def remove_rule(rule) -> None:
    rules.remove(rule.source, rule.name, rule.kind)


# ---------------------------------------------------------------- versions
def can_version(source: str) -> bool:
    return source in versions.LISTABLE or source in versions.REINSTALLABLE      # pip lists none: nothing to offer


def _backend(source: str):
    found = update_backends(bk.load_config())
    if source not in found:
        raise ValueError(f"'{source}' is not available on this system")
    return found[source]


def other_versions(source: str, name: str) -> list[str]:
    return versions.available(_backend(source), name) if source in versions.LISTABLE else []


def version_steps(source: str, name: str, version: str | None) -> list:
    """Install exactly `version`, or reinstall what is there when it is None."""
    backend = _backend(source)
    if version is None:
        return versions.reinstall(backend, name, True)
    return versions.install_version(backend, name, version, True)


def run_version(source: str, name: str, version: str | None, steps: list, runner, sudo: str, hold: bool = False) -> int:
    op = "reinstall" if version is None else "downgrade"
    rc = recorded(op, [{"source": source, "name": name, **({"version": version} if version else {})}], steps, runner, sudo)
    if rc == 0 and hold and version:
        rules.add(rules.Rule(source, name, "hold", note=f"after downgrade to {version}"))
    return rc


# ---------------------------------------------------------------- history
def history_entries() -> list[dict]:
    """Newest first."""
    return history.entries()[::-1]


def history_line(entry: dict) -> str:
    names = " ".join(f"{p.get('source')}:{p.get('name')}" for p in entry.get("packages", []))
    when = time.strftime("%Y-%m-%d %H:%M", time.localtime(entry.get("time", 0)))
    return preview.clean(f"{when}  {entry.get('op', '')}  {entry.get('reason', '')}  ({entry.get('origin', '')})  {names[:200]}")


def history_text(entry: dict) -> str:
    head = [history_line(entry)] + ([f"snapshot: {entry['snapshot']}"] if entry.get("snapshot") else [])
    body = [f"$ {c}" for c in entry.get("commands", [])] + entry.get("output", [])
    return "\n".join(preview.clean(str(line)) for line in head + body)


def history_changes(entry: dict, revert: bool) -> list:
    """The changes that run an entry again or undo it, for the queue. ValueError says why it cannot."""
    wanted = (history.revert if revert else history.again)(entry)
    return [actions.Change(source, name, name, op == "remove") for op, source, name in wanted]


def export_history(path: str) -> None:
    import json

    with open(path, "x", encoding="utf-8") as fh:          # never over an existing file
        json.dump({"format": "uni.history", "version": 1, "entries": history.entries()}, fh, indent=1)


def clear_history() -> None:
    history.clear()


# ---------------------------------------------------------------- upkeep
def upkeep_sources() -> list[str]:
    return [s for s in detect.ORDER if s in upkeep.CLEANABLE and s in backends() and not detect.is_foreign(s, native())]


def orphans(source: str) -> list[str]:
    return upkeep.orphans(_backend(source))


def orphan_steps(source: str, names: list) -> list:
    return upkeep.remove_orphans(_backend(source), names, True)


def clean_steps(source: str, keep: int | None = None) -> list:
    return upkeep.clean(_backend(source), keep, True)


def can_keep_versions(source: str) -> bool:
    import shutil

    return source == "pacman" and bool(shutil.which("paccache"))


def leftovers() -> tuple[list[str], int]:
    found, unread = upkeep.leftovers()
    return [preview.clean(p) for p in found], unread


# ---------------------------------------------------------------- build files
BUILD_SOURCES = ("aur", "paru", "yay", "pacman")


def build_file(source: str, name: str, file: str = "PKGBUILD"):
    return buildfiles.fetch(name, source, file)


def build_notes(found) -> list[str]:
    notes = [f"{found.file} of {found.name} ({found.source}, built as {found.base})", found.url]
    notes += [f"Look at line {r['line']}: {r['why']}: {r['text']}" for r in found.warnings]
    return [preview.clean(n) for n in notes]

