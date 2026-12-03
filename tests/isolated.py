"""UNI's queue, history and rules in a folder of this test's own: never this computer's, and no snapshots."""
import os
import shutil
import tempfile
from unittest import mock


def isolate(tc) -> str:
    folder = tempfile.mkdtemp(prefix="sstore-state-")
    tc.addCleanup(shutil.rmtree, folder, True)
    os.makedirs(os.path.join(folder, "config", "uni"))
    with open(os.path.join(folder, "config", "uni", "config.toml"), "w", encoding="utf-8") as fh:
        fh.write("[safety]\nsnapper = false\n")
    env = mock.patch.dict(os.environ, {"XDG_STATE_HOME": os.path.join(folder, "state"),
                                       "XDG_CONFIG_HOME": os.path.join(folder, "config"),
                                       "UNI_CONFIG": os.path.join(folder, "config", "uni", "config.toml")})
    env.start()
    tc.addCleanup(env.stop)
    # the made-up catalogue is Arch's, whatever system runs the tests
    import ops

    native = mock.patch.object(ops, "native", return_value="pacman")
    native.start()
    tc.addCleanup(native.stop)
    return folder
