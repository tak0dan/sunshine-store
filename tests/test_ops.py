"""The shared layer over UNI's queue, rules, history and upkeep. Commands are only recorded, never run."""
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UNI = os.path.abspath(os.environ.get("UNI_PATH") or os.path.join(ROOT, "..", "UNI-pkg-manager"))
sys.path[:0] = [os.path.join(ROOT, "src"), UNI, os.path.join(ROOT, "tests")]
import isolated  # noqa: E402
import ops  # noqa: E402

from uni.engine import actions, files  # noqa: E402

Change = actions.Change
SPACED = Change("winget", "ARP\\Machine\\Some Program", "Some Program", True)


class Fake:
    """A backend that is only asked whether something is installed."""
    options: dict = {}

    def __init__(self, source):
        self.id = source

    def installed(self, ref):
        return False


class Ops(unittest.TestCase):
    def setUp(self):
        isolated.isolate(self)
        self.cfg, self.saved, self.ran, self.codes = {}, [], [], {}
        for owner, name, value in ((ops, "backends", lambda: {s: Fake(s) for s in ("pacman", "apt", "brew")}),
                                   (ops.bk, "refresh_installed", lambda: None),
                                   (actions, "plan", self.plan)):
            patch = mock.patch.object(owner, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    @staticmethod
    def plan(changes, remember=True, helper=None):
        return [actions.Step("t", ["do", c.verb, c.source, c.ref], [c]) for c in changes if c.source != "brew"]

    def runner(self, argv, title):
        self.ran.append(argv)
        if "--print-number" in argv:
            return self.codes.get("pre", 0), ["12"]
        return self.codes.get(argv[-1], 0), ["output"]

    def save(self, cfg):
        self.saved.append(list(cfg["queue"]))

    def test_an_older_stores_queue_moves_into_unis_and_nothing_is_lost(self):
        self.cfg["queue"] = [{"source": "appimage", "ref": "a/b", "label": "Nice App", "remove": False, "icon": "x.png"},
                             {"source": "pacman", "ref": "nano", "label": "nano", "remove": True, "icon": ""},
                             {"source": SPACED.source, "ref": SPACED.ref, "label": SPACED.label, "remove": True, "icon": ""}]
        ops.migrate(self.cfg, self.save)
        self.assertEqual(sorted((e.source, e.op, e.origin) for e in ops.entries()),
                         [("appimage", "install", "store"), ("pacman", "remove", "store")])
        self.assertEqual([c["ref"] for c in self.cfg["queue"]], [SPACED.ref], "what UNI cannot hold stays the store's")
        waiting = {c.ref: c for c in ops.pending(self.cfg)}
        self.assertEqual((waiting["a/b"].label, waiting["a/b"].icon, len(waiting)), ("Nice App", "x.png", 3))
        ops.drop(self.cfg, {("pacman", "nano"), SPACED.key}, self.save)
        self.assertEqual([c.ref for c in ops.pending(self.cfg)], ["a/b"])

    def test_a_damaged_queue_file_keeps_the_old_items(self):
        path = ops.the_queue().path
        files.write_text(path, "{ not json")
        self.cfg["queue"] = [{"source": "pacman", "ref": "nano", "label": "nano"}]
        with self.assertRaises(ops.config.ConfigError):
            ops.migrate(self.cfg, self.save)
        self.assertEqual((len(self.cfg["queue"]), self.saved, path.read_text()), (1, [], "{ not json"))

    def test_a_direct_run_is_recorded_and_leaves_the_queue_alone(self):
        ops.add(self.cfg, [Change("pacman", "waiting", "waiting")], self.save)
        result = ops.run_changes([Change("pacman", "now", "now")], self.runner, "sudo")
        self.assertEqual((result.code, result.done), (0, {("pacman", "now")}))
        self.assertEqual([c.ref for c in ops.pending(self.cfg)], ["waiting"])
        entry = ops.history_entries()[0]
        self.assertEqual((entry["op"], entry["origin"], entry["output"]), ("install", "store", ["output"]))
        self.assertEqual([p.name for p in ops.config.state_dir().glob("store-run-*")], [])

    def test_snapshots_go_around_the_run_and_a_failed_one_changes_nothing(self):
        with mock.patch.object(ops.transaction, "snapper_enabled", return_value=True), \
                mock.patch.object(ops.transaction, "is_root", return_value=False):
            ops.run_changes([Change("pacman", "a", "a")], self.runner, "sudo")
            self.assertEqual([a[:4] for a in self.ran],
                             [["sudo", "snapper", "create", "--type"], ["do", "Install", "pacman", "a"],
                              ["sudo", "snapper", "create", "--type"]])
            self.assertEqual(ops.history_entries()[0]["snapshot"], "12")
            self.ran, self.codes = [], {"pre": 1}
            result = ops.run_changes([Change("pacman", "b", "b")], self.runner, "sudo")
        self.assertEqual((len(self.ran), result.code, result.done), (1, 4, set()))

    def test_a_busy_queue_is_said_and_nothing_runs(self):
        ops.add(self.cfg, [Change("pacman", "a", "a")], self.save)
        q = ops.the_queue()
        with ops.files.lock(q.path.with_name(q.path.name + ".run")):
            with self.assertRaises(ops.uniq.QueueBusy):
                ops.run_queue(self.cfg, self.runner, self.save, "sudo")
        self.assertEqual(self.ran, [])

    def test_another_systems_manager_runs_only_when_allowed(self):
        foreign = [Change("apt", "a", "a")]
        self.assertEqual(ops.foreign(foreign), ["apt"])
        real = mock.Mock()
        real.install.return_value = [ops.unib.Step(["apt", "install", "a"], root=True)]
        real.installed.return_value = False
        with mock.patch.object(ops, "backends", return_value={"apt": real}), \
                mock.patch.object(ops.transaction, "is_root", return_value=False):
            self.assertEqual((ops.run_changes(foreign, self.runner, "sudo").code, self.ran), (4, []))
            self.assertEqual(ops.run_changes(foreign, self.runner, "sudo", allow_foreign=True).code, 0)
        self.assertEqual(self.ran[0][0], "sudo")

    def test_a_source_without_store_commands_still_runs_through_unis(self):
        with mock.patch.object(ops, "backends", return_value={"brew": ops.unib.REGISTRY["brew"]()}), \
                mock.patch.object(ops.unib.REGISTRY["brew"], "installed", return_value=False):
            self.assertEqual(ops.run_changes([Change("brew", "jq", "jq")], self.runner, "sudo").code, 0)
        self.assertIn("jq", self.ran[0])

    def test_what_unis_queue_cannot_hold_still_runs(self):
        with mock.patch.object(ops, "backends", return_value={}):
            ops.add(self.cfg, [SPACED], self.save)
            result = ops.run_queue(self.cfg, self.runner, self.save, "sudo")
        self.assertEqual((result.code, self.ran[0][-1], self.cfg["queue"]), (0, SPACED.ref, []))

    def test_history_can_be_queued_again_reverted_and_exported_once(self):
        ops.run_changes([Change("pacman", "a", "a")], self.runner, "sudo")
        entry = ops.history_entries()[0]
        self.assertEqual([c.remove for c in ops.history_changes(entry, False)], [False])
        entry["packages"][0]["before"] = False
        self.assertEqual([c.remove for c in ops.history_changes(entry, True)], [True])
        target = os.path.join(tempfile.mkdtemp(), "h.json")
        self.addCleanup(os.unlink, target)
        ops.export_history(target)
        with self.assertRaises(FileExistsError):
            ops.export_history(target)
        ops.clear_history()
        self.assertEqual(ops.history_entries(), [])

    def test_a_downgrade_can_hold_and_only_a_successful_one(self):
        item = ops.updates.Item("pacman", "nano", "1.0-1", "2.0-1")
        step = [ops.unib.Step(["pacman", "-U", "x"], root=True)]
        self.codes = {"x": 1}
        ops.run_version("pacman", "nano", "1.0-1", step, self.runner, "sudo", hold=True)
        self.assertEqual(ops.rules.load(), [])
        self.codes = {}
        ops.run_version("pacman", "nano", "1.0-1", step, self.runner, "sudo", hold=True)
        self.assertEqual([(r.name, r.kind) for r in ops.rules.load()], [("nano", "hold")])
        ops.remove_rule(ops.rules.load()[0])
        self.assertIn("paused until", ops.add_rule(item, "pause7"))
        ops.add_rule(item, "skip")
        self.assertEqual(sorted(r.kind for r in ops.rules.load()), ["pause", "skip"])

    def test_update_all_passes_on_why_it_cannot(self):
        with mock.patch.object(actions, "update_plan", side_effect=ValueError("rules hold apt packages")):
            with self.assertRaisesRegex(ValueError, "rules hold"):
                ops.update_all(self.cfg)

    def test_a_summary_never_asks_about_names_that_read_as_options(self):
        with mock.patch.object(ops.preview, "summarize") as asked:
            lines = ops.summary([SPACED])
        self.assertFalse(asked.called)
        self.assertIn("Some Program", "\n".join(lines))


if __name__ == "__main__":
    unittest.main()
