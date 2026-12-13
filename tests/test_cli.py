"""Settings file handling and the command line (no display needed)."""
import json
import os
import subprocess
import sys
import unittest

from tests import helpers
from overpaws import config


def cli(*args):
    return subprocess.run([sys.executable, "-m", "overpaws"] + list(args), env=helpers.env(),
                          capture_output=True, text=True, cwd=helpers.ROOT, timeout=30)


class ConfigTest(unittest.TestCase):
    def setUp(self):
        if os.path.exists(config.CONFIG):
            os.remove(config.CONFIG)

    def test_defaults(self):
        c = config.load()
        self.assertEqual(c["size"], "small")
        self.assertEqual(config.active(c), {"coco": "Coco"})

    def test_bad_values_fall_back(self):
        os.makedirs(config.CONFIG_DIR, exist_ok=True)
        with open(config.CONFIG, "w") as f:
            json.dump({"size": "huge", "move": 3, "pets": {"mochi": {"on": "yes", "name": "  "}, "dragon": {}}}, f)
        c = config.load()
        self.assertEqual((c["size"], c["move"]), ("small", "follow"))
        self.assertFalse(c["pets"]["mochi"]["on"])
        self.assertEqual(c["pets"]["mochi"]["name"], "Mochi")
        self.assertNotIn("dragon", c["pets"])

    def test_broken_file(self):
        os.makedirs(config.CONFIG_DIR, exist_ok=True)
        with open(config.CONFIG, "w") as f:
            f.write("{not json")
        self.assertEqual(config.load(), config.DEFAULTS)

    def test_cli_edits(self):
        for args in (("on", "mochi", "yuzu"), ("off", "coco"), ("size", "large"), ("move", "bottom"),
                     ("name", "yuzu", "Captain", "Yuzu")):
            r = cli(*args)
            self.assertEqual(r.returncode, 0, r.stderr)
        c = config.load()
        self.assertEqual(config.active(c), {"mochi": "Mochi", "yuzu": "Captain Yuzu"})
        self.assertEqual((c["size"], c["move"]), ("large", "bottom"))
        self.assertNotEqual(cli("size", "gigantic").returncode, 0)
        self.assertNotEqual(cli("on", "dragon").returncode, 0)
        r = cli("off")
        self.assertFalse(config.load()["enabled"])

    def test_help_and_status(self):
        self.assertIn("usage", cli("help").stdout)
        self.assertEqual(cli("status").returncode, 3)       # not running


class InstallerTest(unittest.TestCase):
    CASES = {"debian": ("", "apt"), "ubuntu": ("debian", "apt"), "linuxmint": ("ubuntu debian", "apt"),
             "fedora": ("", "dnf"), "rocky": ("rhel centos fedora", "dnf"), "arch": ("", "pacman"),
             "manjaro": ("arch", "pacman"), "cachyos": ("arch", "pacman"), "opensuse-tumbleweed": ("opensuse suse", "zypper"),
             "void": ("", "xbps"), "alpine": ("", "apk"), "gentoo": ("", "emerge")}

    def test_distro_detection(self):
        for distro, (like, family) in self.CASES.items():
            path = os.path.join(helpers.TMP, "os-release-" + distro)
            with open(path, "w") as f:
                f.write('ID=%s\nID_LIKE="%s"\n' % (distro, like))
            r = subprocess.run(["sh", os.path.join(helpers.ROOT, "install.sh"), "--print-deps"],
                               env=dict(helpers.env(), OS_RELEASE=path), capture_output=True, text=True)
            self.assertIn("family: " + family, r.stdout, distro)

    def test_shell_syntax(self):
        for script in ("install.sh", "uninstall.sh", "bin/overpaws"):
            r = subprocess.run(["sh", "-n", os.path.join(helpers.ROOT, script)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, script + ": " + r.stderr)


if __name__ == "__main__":
    unittest.main()
