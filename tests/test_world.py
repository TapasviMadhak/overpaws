"""Run the pets' simulation for a long time in every movement mode: no crash, nobody leaves the screen."""
import random
import unittest

from tests import helpers  # noqa: F401  (isolated settings folders)
from overpaws import pixelart as PA
from overpaws.world import ORDER, Pet, World

ACTIONS = ["pet", "feed", "treat", "trick", "nap", "wake", "play", "call", "brush", "bath", "zoomies"]


class WorldTest(unittest.TestCase):
    def make(self, move, seed):
        random.seed(seed)
        w = World()
        w.SW, w.SH, w.px, w.move = 1536, 824, 2, move
        for k in ORDER:
            w.pets[k] = Pet(k, k.title(), 700, 600)
        return w

    def simulate(self, move, steps, seed=1):
        w = self.make(move, seed)
        now, looks = 1000.0, set()
        for i in range(steps):
            now += 0.033
            if i % 90 == 0:
                w.cursor = (random.uniform(0, w.SW), random.uniform(0, w.SH))
                if random.random() < 0.5:
                    w.cursor_moved = now
            if i % 300 == 0:
                w.interact(random.choice(list(w.pets.values())), random.choice(ACTIONS))
            w.update(0.033, now)
            for p in w.pets.values():
                self.assertTrue(0 <= p.x <= w.SW and 0 <= p.y <= w.SH, (move, p.key, p.x, p.y, p.state))
                look = w.look(p)
                looks.add((p.key,) + look[:2])
                if i % 40 == 0:
                    PA.sprite(p.key, look[0], look[1], look[2], p.face, look[3])
            if move == "bottom":
                for p in w.pets.values():
                    if p.state != "held":
                        self.assertEqual(p.y, w.SH - 4)
        return w, looks

    def test_follow(self):
        w, looks = self.simulate("follow", 30000)
        self.assertGreater(len(looks), 20, "pets should show many different poses")
        self.assertIn(("coco", "top", "stand"), looks, "zoomies = top-view tail chase")
        self.assertIn(("coco", "front", "sit"), looks, "sits facing the user")

    def test_roam(self):
        self.simulate("roam", 12000, seed=2)

    def test_bottom(self):
        self.simulate("bottom", 12000, seed=3)

    def test_follow_sits_below_cursor(self):
        w = self.make("follow", 4)
        del w.pets["mochi"], w.pets["yuzu"]
        w.cursor = (800, 300)
        now = 5000.0
        for _ in range(400):
            now += 0.033
            w.cursor_moved = now
            w.update(0.033, now)
        p = w.pets["coco"]
        sx, sy = w.slot(p)
        self.assertLess(abs(p.x - sx) + abs(p.y - sy), 40)
        self.assertGreater(p.y, w.cursor[1], "pets sit below the cursor, never on top of it")


if __name__ == "__main__":
    unittest.main()
