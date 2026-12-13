"""Every sprite renders, is non-empty, and the preview sheet can be written."""
import os
import unittest

from tests import helpers
from overpaws import pixelart as PA

POSES = {"side": ["stand", "walk", "sit", "lie", "sleep", "happy"], "front": ["sit", "happy", "walk", "blink"],
         "back": ["walk"], "top": ["stand", "sleep"]}


class ArtTest(unittest.TestCase):
    def test_all_sprites(self):
        for key in ("coco", "mochi", "yuzu"):
            for view, poses in POSES.items():
                for pose in poses + (["bow"] if key == "mochi" and view == "side" else []) + \
                        (["yawn"] if key == "yuzu" and view == "front" else []):
                    for frame in range(4):
                        for facing in (1, -1):
                            surf, ox, oy = PA.sprite(key, view, pose, frame, facing, 0.7)
                            self.assertGreater(surf.get_width(), 8, (key, view, pose))
                            data = bytes(surf.get_data())
                            self.assertTrue(any(data[3::4]), "sprite %s/%s/%s is empty" % (key, view, pose))

    def test_sheet(self):
        out = os.path.join(helpers.TMP, "sheet.png")
        PA.sheet(out)
        with open(out, "rb") as f:
            self.assertEqual(f.read(8), b"\x89PNG\r\n\x1a\n")


if __name__ == "__main__":
    unittest.main()
