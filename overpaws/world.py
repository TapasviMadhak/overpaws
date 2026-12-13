"""The pets' little world: behaviour, movement and moods. Pure Python, no GUI, so it is easy to test.

Coordinates are logical pixels inside the usable screen area (panels excluded); y grows downwards
and a pet's (x, y) is the point between its feet.
"""
import json
import math
import os
import random
import time

from .config import STATE, STATE_DIR

ORDER = ("yuzu", "coco", "mochi")      # window stacking: later = on top (Mochi can sit on Yuzu)
INFO = {
    "coco": dict(kind="dog", speed=95, run=260, says=["Woof!", "Arf!", "Boof", "*wag wag*", "Woof woof!"],
                 food="🍖", treat="🦴", toy="⚽", slot=(-62, 46)),
    "mochi": dict(kind="cat", speed=80, run=230, says=["Meow~", "Mrrp?", "Nya!", "Purr…", "Mew"],
                  food="🐟", treat="🐟", toy="🧶", slot=(64, 42)),
    "yuzu": dict(kind="capy", speed=45, run=110, says=["…", "Hm.", "*chill*", "Okay.", "*munch*"],
                 food="🍉", treat="🍉", toy="⚽", slot=(4, 92)),
}


class Pet:
    def __init__(self, key, name, x, y):
        self.key, self.name, self.info = key, name, INFO[key]
        self.kind = self.info["kind"]
        self.x, self.y, self.z, self.vz = x, y, 0.0, 0.0
        self.face, self.view = random.choice((-1, 1)), "side"
        self.state, self.timer = "idle", random.uniform(0.5, 2)
        self.tx, self.ty = x, y
        self.anim, self.spin, self.t = 0.0, 0.0, random.uniform(0, 9)
        self.blink_at, self.blinking = time.monotonic() + 2, 0.0
        self.bubble, self.bubble_until = "", 0.0
        self.hover = False
        self.ride_on = None
        self.prop, self.prop_x, self.prop_y, self.food = None, 0.0, 0.0, 0.0
        self.parts = []
        self.stats = {"hunger": 30.0, "happy": 70.0, "energy": 80.0, "pets": 0, "fed": 0, "played": 0}
        self.greet_with = None
        self.moving = False

    def say(self, text, secs=2.2):
        self.bubble, self.bubble_until = text, time.monotonic() + secs

    def particle(self, kind, dx, dy, vx, vy, life):
        if len(self.parts) < 24:
            self.parts.append([kind, self.x + dx, self.y + dy, vx, vy, life, life])


class Ball:
    def __init__(self, kind, x, y, vx, vy):
        self.kind, self.x, self.y, self.vx, self.vy = kind, x, y, vx, vy
        self.z, self.vz = 10.0, 120.0
        self.held_by, self.rest = None, 0.0


class World:
    def __init__(self):
        self.SW, self.SH = 1536, 864
        self.top = 0                   # extra room kept free at the top (panels are already excluded)
        self.px = 3
        self.dscale = 1.0
        self.move = "follow"
        self.pets = {}
        self.ball = None
        self.menu = None               # (pet key, None, until)
        self.cursor = (self.SW / 2, self.SH / 2)
        self.cursor_moved = 0.0
        self.night = False

    # ---------------------------------------------------------------- geometry
    def clamp(self, p):
        m = 8 * self.px
        p.x = min(max(p.x, m), self.SW - m)
        p.y = min(max(p.y, 22 * self.px), self.SH - 4)
        if self.move == "bottom" and p.state != "held":
            p.y = self.SH - 4

    def rand_point(self, near=None, radius=260):
        m = 30
        if self.move == "bottom":
            return random.uniform(m, self.SW - m), self.SH - 4
        if near:
            x = near[0] + random.uniform(-radius, radius)
            y = near[1] + random.uniform(-radius * 0.6, radius * 0.6)
        else:
            x, y = random.uniform(m, self.SW - m), random.uniform(self.top + 120, self.SH - 10)
        return min(max(x, m), self.SW - m), min(max(y, self.top + 90), self.SH - 6)

    def slot(self, p):
        """where this pet sits around the cursor (below it, so it never covers what you point at)."""
        ox, oy = p.info["slot"]
        sc = self.px / 3
        x, y = self.cursor[0] + ox * sc, self.cursor[1] + oy * sc
        if y > self.SH - 6:            # cursor near the bottom: sit beside it instead
            y = self.cursor[1] + 10
            x = self.cursor[0] + math.copysign(80 + abs(ox) * sc, ox or 1)
        return min(max(x, 30), self.SW - 30), min(max(y, 30 * self.px), self.SH - 4)

    # ---------------------------------------------------------------- AI
    def choose(self, p):
        st = p.stats
        others = [o for o in self.pets.values() if o is not p]
        opts = [("walk", 26), ("sitfront", 24), ("sit", 10), ("idle", 10), ("lie", 8)]
        if st["energy"] < 25 or (self.night and random.random() < 0.4):
            opts.append(("sleep", 60))
        if st["hunger"] > 70:
            opts.append(("beg", 30))
        if p.kind == "dog" and st["energy"] > 50:
            opts += [("zoomies", 8), ("bark", 5)]
        if p.kind == "cat":
            opts += [("bow", 7), ("zoomies", 3)]
            capy = self.pets.get("yuzu")
            if capy and capy.state in ("idle", "sit", "lie", "sitfront", "sleep"):
                opts.append(("ride", 8))
        if p.kind == "capy":
            opts += [("bath", 6), ("sitfront", 10), ("yawn", 5)]
        if others:
            opts.append(("greet", 7))
        r = random.uniform(0, sum(w for _, w in opts))
        for name, w in opts:
            r -= w
            if r <= 0:
                return name
        return "idle"

    def start(self, p, state, timer=None):
        p.state = state
        if state not in ("eat", "bath"):
            p.prop = None
        if p.ride_on and state != "ride":
            p.ride_on = None
        T = {"idle": (1.5, 4), "sit": (4, 9), "sitfront": (5, 12), "lie": (6, 14), "sleep": (30, 70),
             "bow": (1.8, 2.4), "zoomies": (2.6, 3.6), "bark": (1.2, 1.6), "beg": (4, 6), "bath": (15, 30),
             "eat": (4.5, 4.5), "happy": (1.4, 1.8), "yawn": (2, 2.5), "walk": (25, 25), "follow": (30, 30),
             "greet": (20, 20), "ride": (25, 40), "chase": (20, 20), "fetch": (20, 20), "come": (20, 20)}
        lo, hi = T.get(state, (2, 3))
        p.timer = timer if timer is not None else random.uniform(lo, hi)
        if state == "walk":
            p.tx, p.ty = self.rand_point(self.cursor if self.move == "follow" else None)
        elif state == "zoomies":
            p.spin = 0.0
            p.say("!!!" if p.kind == "dog" else "!!", 1.2)
        elif state == "bark":
            p.say(random.choice(p.info["says"]))
        elif state == "beg":
            p.say(p.info["food"] + "?", 3)
        elif state == "bath":
            p.prop, p.prop_x, p.prop_y = "spring", p.x, p.y
            p.say("♨ ahh…", 2.5)
        elif state == "eat":
            p.prop, p.food = "bowl", 1.0
            p.view = "side"
            p.prop_x, p.prop_y = p.x + p.face * 15 * self.px, p.y
        elif state == "bow":
            p.say("~stretch~", 1.6)
        elif state == "yawn":
            p.say("*yawn*", 1.6)
        elif state == "greet":
            others = [o for o in self.pets.values() if o is not p and o.state not in ("held", "zoomies")]
            if not others:
                return self.start(p, "idle")
            p.greet_with = random.choice(others).key
        elif state == "sleep":
            p.say("z", 1.0)

    def interact(self, p, action):
        st = p.stats
        if p.state == "held":
            return
        if action == "pet":
            st["happy"] = min(100, st["happy"] + 6)
            st["pets"] += 1
            for _ in range(3):
                p.particle("heart", random.uniform(-10, 10), -22 * self.px, random.uniform(-15, 15), random.uniform(-45, -30), 1.4)
            if p.state == "sleep":
                p.say("…zz? ❤")
                return
            p.say(random.choice(["❤", p.name + " ❤", random.choice(p.info["says"])]))
            self.start(p, "happy")
            p.vz = 150 if p.kind != "capy" else 70
        elif action == "trick":
            st["happy"] = min(100, st["happy"] + 4)
            if p.kind == "dog":
                self.start(p, "zoomies")
                p.say("Spin!", 1.4)
            elif p.kind == "cat":
                self.start(p, "bow")
            else:
                self.start(p, "yawn")
        elif action == "feed":
            self.start(p, "eat")
            st["fed"] += 1
        elif action == "treat":
            st["hunger"] = max(0, st["hunger"] - 10)
            st["happy"] = min(100, st["happy"] + 8)
            p.say(p.info["treat"] + " " + {"dog": "Yum!", "cat": "Nyom", "capy": "…nice"}[p.kind])
            self.start(p, "happy")
            p.vz = 120 if p.kind != "capy" else 60
        elif action == "play":
            self.throw(p)
            st["played"] += 1
        elif action == "nap":
            self.start(p, "sleep", 45)
        elif action == "wake":
            self.start(p, "sitfront")
            p.say("*yawn*")
        elif action == "bath":
            self.start(p, "bath")
        elif action == "zoomies":
            self.start(p, "zoomies")
        elif action == "call":
            for o in self.pets.values():
                if o is not p and o.state != "held":
                    self.start(o, "come")
                    o.tx = p.x + random.choice((-1, 1)) * random.uniform(40, 70) * self.px / 3
                    o.ty = p.y + random.uniform(-15, 15)
                    o.say("!", 1.2)
            p.say("Friends!")
        elif action == "brush":
            st["happy"] = min(100, st["happy"] + 1.5)
            p.particle("sparkle", random.uniform(-14, 14), -random.uniform(8, 20) * self.px, 0, -20, 0.8)
            if p.state not in ("sleep", "happy") and random.random() < 0.15:
                p.say({"dog": "*happy pant*", "cat": "Purrrr…", "capy": "*melts*"}[p.kind])

    def throw(self, p):
        ang = random.uniform(0, 2 * math.pi)
        if self.move == "bottom":
            ang = 0 if p.x < self.SW / 2 else math.pi
        sp = random.uniform(420, 620)
        self.ball = Ball(p.info["toy"], p.x, p.y - 4, math.cos(ang) * sp, math.sin(ang) * sp * (self.move != "bottom"))
        p.say({"dog": "BALL!", "cat": "!!", "capy": "…ball?"}[p.kind], 1.5)
        for o in self.pets.values():
            if o.state == "held" or o.ride_on:
                continue
            if o is p or o.kind == "dog" or random.random() < 0.5:
                self.start(o, "chase")

    # ---------------------------------------------------------------- movement
    def step_to(self, p, tx, ty, speed, dt):
        dx, dy = tx - p.x, ty - p.y
        d = math.hypot(dx, dy)
        if d < 3:
            p.x, p.y = tx, ty
            return True
        stp = min(d, speed * dt)
        p.x += dx / d * stp
        p.y += dy / d * stp
        if abs(dy) > abs(dx) * 1.15 and self.move != "bottom":
            p.view = "front" if dy > 0 else "back"
        else:
            p.view = "side"
            p.face = 1 if dx > 0 else -1
        p.moving = True
        p.anim += dt * speed / 22
        return False

    def update(self, dt, now):
        hour = time.localtime().tm_hour
        self.night = hour >= 23 or hour < 6
        busy = False
        cursor_active = now - self.cursor_moved < 2.5
        for p in self.pets.values():
            st = p.stats
            p.t += dt
            p.moving = False
            st["hunger"] = min(100, st["hunger"] + dt * 0.006)
            st["happy"] = max(0, st["happy"] - dt * 0.004)
            if p.state in ("sleep", "lie", "bath"):
                st["energy"] = min(100, st["energy"] + dt * (0.6 if p.state == "sleep" else 0.08))
            elif p.state in ("zoomies", "chase", "fetch"):
                st["energy"] = max(0, st["energy"] - dt * 0.1)
            else:
                st["energy"] = max(0, st["energy"] - dt * 0.003)
            if now > p.blink_at:
                p.blinking, p.blink_at = 0.15, now + random.uniform(2, 6)
            p.blinking = max(0.0, p.blinking - dt)
            p.timer -= dt
            if p.z > 0 or p.vz:
                p.vz -= 900 * dt
                p.z = max(0.0, p.z + p.vz * dt)
                if p.z == 0:
                    p.vz = 0
                busy = True
            if p.state == "held":
                busy = True
                continue

            # ---- follow the cursor
            if self.move == "follow" and cursor_active and p.state not in (
                    "eat", "bath", "ride", "chase", "fetch", "zoomies", "happy", "follow", "come", "bow", "yawn"):
                sx, sy = self.slot(p)
                if p.state == "sleep":
                    if math.hypot(self.cursor[0] - p.x, self.cursor[1] - p.y) < 110:
                        self.start(p, "follow")
                        p.say("!? ❤", 1.2)
                elif math.hypot(sx - p.x, sy - p.y) > 34:
                    self.start(p, "follow")

            s = p.state
            if s in ("walk", "follow", "come", "greet", "chase", "fetch"):
                spd = p.info["speed"]
                tx, ty = p.tx, p.ty
                if s == "follow":
                    tx, ty = self.slot(p)
                    d = math.hypot(tx - p.x, ty - p.y)
                    spd = p.info["run"] if d > 220 else p.info["speed"] * 1.3
                elif s == "chase":
                    if not self.ball or self.ball.held_by:
                        self.start(p, "sitfront")
                        continue
                    tx, ty, spd = self.ball.x, self.ball.y, p.info["run"]
                elif s == "fetch":
                    if self.move == "follow":
                        tx, ty = self.slot(p)
                    spd = p.info["run"] * 0.8
                elif s == "greet":
                    o = self.pets.get(p.greet_with)
                    if not o:
                        self.start(p, "idle")
                        continue
                    side = 1 if p.x < o.x else -1
                    tx, ty = o.x - side * 20 * self.px, o.y + 2
                elif s == "come":
                    spd = p.info["speed"] * 1.6
                arrived = self.step_to(p, tx, ty, spd * (self.px / 3), dt)
                busy = True
                if arrived:
                    self.arrive(p, s)
                elif p.timer <= 0:
                    self.start(p, "idle")
            elif s == "ride":
                capy = self.pets.get("yuzu")
                if not capy or capy.state in ("held", "bath", "follow", "walk", "chase", "come"):
                    if p.ride_on:
                        p.ride_on = None
                        p.vz = 160
                    self.start(p, "idle")
                    continue
                if p.ride_on is None:
                    if self.step_to(p, capy.x, capy.y + 1, p.info["speed"] * 1.4 * self.px / 3, dt):
                        p.ride_on = "yuzu"
                        p.vz = 200
                        p.say("*hop*", 1.2)
                        capy.say("…", 1.5)
                        self.start(capy, "lie", 40)
                    busy = True
                else:
                    p.x, p.y, p.face, p.view = capy.x - capy.face * 2 * self.px, capy.y + 1, capy.face, "side"
                    if p.timer <= 0:
                        p.ride_on = None
                        p.y = capy.y + 8 * self.px
                        p.vz = 160
                        self.start(p, "sitfront")
            elif s == "zoomies":
                p.view = "top"
                p.spin += dt * (11 if p.kind == "dog" else 9)
                r = 2 * self.px
                p.x += math.cos(p.spin) * r * dt * 6
                p.y += math.sin(p.spin) * r * dt * 6
                busy = True
                if p.timer <= 0:
                    self.start(p, "sitfront")
                    p.say({"dog": "*pant pant*", "cat": "…what?"}.get(p.kind, "…"), 1.6)
            elif s == "happy":
                if p.kind == "dog" and p.z == 0 and p.timer > 0.6 and random.random() < dt * 2:
                    p.vz = 120
                busy = True
                if p.timer <= 0:
                    self.start(p, "sitfront")
            elif s == "eat":
                p.food = max(0.0, p.timer / 4.5)
                if random.random() < dt * 4:
                    p.particle("crumb", p.prop_x - p.x + random.uniform(-6, 6), -6 * self.px, random.uniform(-30, 30), -40, 0.5)
                st["hunger"] = max(0, st["hunger"] - dt * 12)
                busy = True
                if p.timer <= 0:
                    p.say(random.choice(["Yum!", "Burp", "❤"]))
                    st["happy"] = min(100, st["happy"] + 6)
                    self.start(p, "happy")
            elif s == "sleep":
                if random.random() < dt * 0.6:
                    p.particle("z", p.face * 8 * self.px, -14 * self.px, p.face * 8, -18, 2.2)
                if p.timer <= 0:
                    if st["energy"] > 50:
                        self.start(p, "sitfront")
                        p.say("*yawn*", 1.5)
                    else:
                        p.timer = 20
            elif s == "bath":
                if random.random() < dt * 2.5:
                    p.particle("steam", random.uniform(-30, 30), -4 * self.px, random.uniform(-4, 4), -14, 2.4)
                st["happy"] = min(100, st["happy"] + dt * 0.4)
                if p.timer <= 0:
                    self.start(p, "sitfront")
                    p.say("*refreshed*", 1.6)
            elif p.timer <= 0:
                if s in ("beg", "bark", "bow", "yawn"):
                    self.start(p, "sitfront")
                else:
                    self.start(p, self.choose(p))

            self.clamp(p)
            if p.parts:
                for q in p.parts:
                    q[1] += q[3] * dt
                    q[2] += q[4] * dt
                    if q[0] == "crumb":
                        q[4] += 300 * dt
                    q[5] -= dt
                p.parts = [q for q in p.parts if q[5] > 0]
                busy = True
            if p.bubble_until > now:
                busy = True

        b = self.ball
        if b:
            if b.held_by:
                h = self.pets.get(b.held_by)
                if not h:
                    self.ball = None
                else:
                    b.x, b.y, b.z = h.x + h.face * 9 * self.px * (h.view == "side"), h.y - 1, 9 * self.px
            else:
                b.x += b.vx * dt
                b.y += b.vy * dt
                fr = 0.985 ** (dt * 60)
                b.vx *= fr
                b.vy *= fr
                b.vz -= 700 * dt
                b.z += b.vz * dt
                if b.z < 0:
                    b.z = 0
                    b.vz = -b.vz * 0.5 if abs(b.vz) > 80 else 0
                if b.x < 10 or b.x > self.SW - 10:
                    b.vx = -b.vx * 0.7
                    b.x = min(max(b.x, 10), self.SW - 10)
                if b.y < self.top + 30 or b.y > self.SH - 6:
                    b.vy = -b.vy * 0.7
                    b.y = min(max(b.y, self.top + 30), self.SH - 6)
                if math.hypot(b.vx, b.vy) < 8 and b.z == 0:
                    b.vx = b.vy = 0
                    b.rest += dt
                    if b.rest > 30:
                        self.ball = None
                else:
                    b.rest = 0
                    busy = True
        if self.menu and now > self.menu[2]:
            self.menu = None
        return busy

    def arrive(self, p, s):
        st = p.stats
        if s == "chase":
            self.catch_ball(p)
        elif s == "fetch":
            b = self.ball
            if b and b.held_by == p.key:
                b.held_by = None
                b.x, b.y, b.vx, b.vy, b.z, b.vz = p.x + p.face * 12, p.y + 4, 0, 0, 0, 0
            p.say(random.choice(["Again?", "Again! ❤", "*drops ball*"]), 2)
            st["happy"] = min(100, st["happy"] + 8)
            self.start(p, "sitfront")
        elif s == "greet":
            o = self.pets.get(p.greet_with)
            if o:
                p.face, p.view = (1 if o.x > p.x else -1), "side"
                if o.state in ("idle", "sit", "walk", "lie", "sitfront"):
                    self.start(o, "sit")
                    o.face, o.view = -p.face, "side"
                line = {("dog", "cat"): "*sniff sniff*", ("cat", "dog"): "Hss… jk ❤",
                        ("cat", "capy"): "Mrrp ❤", ("capy", "cat"): "…friend.",
                        ("dog", "capy"): "*boop*", ("capy", "dog"): "*boop*"}
                p.say(line.get((p.kind, o.kind), "Hi!"), 2.2)
                p.particle("heart", (o.x - p.x) / 2, -20 * self.px, 0, -30, 1.3)
                st["happy"] = min(100, st["happy"] + 3)
            self.start(p, "sit")
        elif s == "follow":
            self.start(p, "sitfront")
            p.view = "front"
            if random.random() < 0.25:
                p.say(random.choice(["❤", "*wag*", "Hi!"]) if p.kind == "dog" else random.choice(["Mrrp", "❤", "…"]), 1.4)
        else:
            self.start(p, "sitfront" if s == "come" else "idle")

    def catch_ball(self, p):
        b = self.ball
        if not b or b.held_by:
            self.start(p, "sitfront")
            return
        if math.hypot(b.vx, b.vy) > 70:
            p.timer = max(p.timer, 3)
            return
        b.held_by = p.key
        p.stats["happy"] = min(100, p.stats["happy"] + 10)
        p.stats["played"] += 1
        for o in self.pets.values():
            if o is not p and o.state == "chase":
                self.start(o, "sitfront")
                o.say(random.choice(["aww", "…", "next time!"]), 1.4)
        if p.kind == "dog":
            p.say("Got it!", 1.4)
            self.start(p, "fetch")
            if self.move != "follow":
                p.tx, p.ty = self.rand_point()
        else:
            p.say("Mine.", 1.4)
            b.held_by = None
            self.start(p, "happy")

    # ---------------------------------------------------------------- what to draw
    def look(self, p):
        """-> (view, pose, frame, angle)"""
        s, k = p.state, p.kind
        fr = int(p.anim) % 4
        wag = int(p.t * (8 if s in ("happy", "sitfront", "beg") else 2)) % 2
        if s == "held":
            return "front", "walk", int(p.t * 6) % 2, 0
        if s == "zoomies":
            return "top", "stand", 0, p.spin
        if s == "sleep":
            if k == "capy":
                return "side", "sleep", 0, 0
            return "top", "sleep", 0, 0.6 if p.face > 0 else 3.6
        if p.ride_on:
            return "side", "lie", 0, 0
        if p.moving:
            if p.view == "side":
                return "side", "walk", fr, 0
            return p.view, "walk", fr % 2, 0
        if s in ("sitfront", "beg", "happy") or (s == "idle" and p.view == "front"):
            pose = "happy" if s in ("happy", "beg") else ("blink" if p.blinking > 0 else "sit")
            if k == "capy" and pose == "happy":
                pose = "sit"
            return "front", pose, wag, 0
        if s == "yawn":
            return "front", "yawn", 0, 0
        if s == "eat":
            return "side", "stand", 0, 0
        if s in ("lie", "bath"):
            return "side", "lie", 0, 0
        if s == "bow":
            return "side", "bow" if k == "cat" else "happy", wag, 0
        if s == "bark":
            return "side", "happy", int(p.t * 8) % 2, 0
        if s == "sit":
            return "side", "sit", wag, 0
        return "side", "stand", int(p.t * 1.5) % 2, 0


# ------------------------------------------------------------------ saved moods
def load_state(world, keys):
    try:
        data = json.load(open(STATE))
    except (OSError, ValueError):
        return
    for k in keys:
        p = world.pets.get(k)
        if p and k in data:
            p.stats.update({kk: v for kk, v in data[k].items() if kk in p.stats})
            away = max(0, time.time() - data[k].get("saved", time.time()))
            p.stats["hunger"] = min(100, p.stats["hunger"] + away / 3600 * 6)


def save_state(world):
    try:
        data = json.load(open(STATE))
    except (OSError, ValueError):
        data = {}
    for k, p in world.pets.items():
        data[k] = {**{kk: round(v, 1) if isinstance(v, float) else v for kk, v in p.stats.items()},
                   "saved": time.time()}
    os.makedirs(STATE_DIR, exist_ok=True)
    tmp = STATE + ".tmp"
    json.dump(data, open(tmp, "w"))
    os.replace(tmp, STATE)
