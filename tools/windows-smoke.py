"""Run on a Windows CI runner after install.ps1: the installed store against the real winget index.

    python windows-smoke.py <installed app folder> <screenshot folder>
"""
import os
import subprocess
import sys

app_dir, shots = sys.argv[1], sys.argv[2]
sys.path.insert(0, app_dir)
import engine  # noqa: E402,F401
os.makedirs(shots, exist_ok=True)

from uni.engine import actions, index, widgets   # noqa: E402
from uni.engine import backend as bk               # noqa: E402

result = index.refresh(print)
print({s["source"]: (s["state"], s["count"]) for s in index.source_status()})
assert index.exists(), "no catalogue was built"

found = bk.search_all("firefox")
print("search firefox:", [a.label for a in list(found)[:5]])
assert any("winget" in a.items for a in found), "winget results missing"
assert next(iter(list(found)[0].items.values())).name == "Mozilla.Firefox", "Firefox must come first"
for cid in ("internet", "games", "development", "utilities"):
    title, apps = bk.category_apps(cid, "", 30)
    print(f"category {cid}: {len(apps)} apps, first: {[a.label for a in apps[:4]]}")
    assert len(apps) >= 5, cid

store_hits = bk.msstore_search("whatsapp")
print("msstore:", [(k, p.name) for k, p in store_hits][:3])
installed = bk.list_installed(True)
print("installed apps seen:", len(installed), sorted({p.source for p in installed}))
assert installed, "no installed apps listed"
updates = bk.list_updates()
print("updates:", {k: len(v) for k, v in updates.items()})
assert {"winget", "msstore"} <= set(updates), "native Windows update sources missing"
assert set(updates) <= {"winget", "msstore", "npm", "pnpm", "pip"}, "unexpected update source"
for step in actions.plan([actions.Change("winget", "sharkdp.hyperfine", "hyperfine")]):
    print("plan:", step.argv)

for system, items, error in widgets.listing():
    print("widgets:", system.label, [(w.name, w.installed) for w in items], error)
    assert system.id == "windows" and items and not error

# a real install through the store's own planner and its Windows terminal reader
from PyQt6.QtCore import QCoreApplication, QEventLoop, QTimer  # noqa: E402

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PyQt6.QtWidgets import QApplication  # noqa: E402

qt = QApplication.instance() or QApplication([])
import app as ui  # noqa: E402


def run_in_terminal(step):
    reader, loop, out = ui.PipeReader(step.argv), QEventLoop(), []
    reader.data.connect(lambda b: out.append(b))
    code = []
    reader.ended.connect(lambda c: (code.append(c), loop.quit()))
    QTimer.singleShot(240000, loop.quit)
    reader.start()
    loop.exec()
    reader.wait(5000)
    text = b"".join(out).decode(errors="replace")
    print("\n".join(line for line in text.replace("\r", "\n").splitlines() if len(line.strip()) > 3)[-600:])
    assert code and (code[0] == 0 or code[0] in step.ok_codes), f"exit {code}"


for remove in (False, True):
    for step in actions.plan([actions.Change("winget", "sharkdp.hyperfine", "hyperfine", remove)]):
        run_in_terminal(step)
print("installed and removed hyperfine through the store's terminal")

# the window itself, in several layouts and themes
env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
cfg = bk.load_config()
cfg.update(onboarded=True, check_updates=False, interests=["internet", "games", "utilities"])
for name, layout, theme, page, query in (("home", "modern", "sunshine-dusk", "home", ""),
                                         ("gaming", "gaming", "world-cyberpunk", "home", ""),
                                         ("search", "modern", "world-minecraft", "results", "firefox"),
                                         ("settings", "sleek", "midnight", "settings", ""),
                                         ("widgets", "modern", "world-hob", "widgets", ""),
                                         ("installed", "compact", "rose-pine", "installed", "")):
    cfg.update(layout=layout, theme=theme)
    bk.save_config(cfg)
    out = os.path.join(shots, name + ".png")
    proc = subprocess.run([sys.executable, os.path.join(app_dir, "app.py"), "--shot", out, "--page", page, "--query", query,
                           "--layout", layout, "--size", "1280x800", "--wait", "30000" if page == "installed" else "15000"],
                          env=env, capture_output=True, text=True, timeout=180)
    print(name, proc.returncode, proc.stderr[-1500:])
    assert proc.returncode == 0 and os.path.getsize(out) > 10000, name
    assert "Traceback" not in proc.stderr, name
print("SMOKE OK")
