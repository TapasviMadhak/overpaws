"""Run every test with throw-away settings folders, never the real ones."""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix="overpaws-test-")
for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state")):
    os.environ[var] = os.path.join(TMP, sub)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def env(**extra):
    e = dict(os.environ, PYTHONPATH=ROOT, **extra)
    for k in ("WAYLAND_DISPLAY", "DISPLAY"):
        e.pop(k, None)
    return e
