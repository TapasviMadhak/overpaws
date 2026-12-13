"""The on-screen part: one small transparent window per pet, drawing, and mouse input.

Each pet gets its own little window that moves around (much cheaper than one full-screen overlay),
and only the pet itself takes clicks: everything else passes through to the apps below.

Interact: click = pet, double-click = trick, drag = carry, scroll = brush, right-click = menu.
"""
import math
import os
import random
import signal
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GLib, Gtk, Pango, PangoCairo  # noqa: E402
import cairo  # noqa: E402

from . import config  # noqa: E402
from . import pixelart as PA  # noqa: E402
from .pause import Pause  # noqa: E402
from .props import draw_ball, draw_bowl, draw_spring, heart, sparkle  # noqa: E402
from .world import ORDER, Pet, World, load_state, save_state  # noqa: E402

WW, WH = 300, 200          # each pet's window, logical px (multiples of 4)
BW = 44                    # the ball's window


def pixel_size(size, dscale):
    """logical px per art pixel, so that one art pixel is a whole number of screen pixels."""
    return config.SIZES.get(size, 2) / max(dscale, 1.0)


def load_css(css):
    prov = Gtk.CssProvider()
    if hasattr(prov, "load_from_string"):         # GTK >= 4.12
        prov.load_from_string(css)
    else:
        try:
            prov.load_from_data(css, -1)
        except TypeError:
            prov.load_from_data(css.encode())
    Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov,
                                              Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def run(backend, on_status=None):
    """backend: an object from overpaws.backends (already created, not set up yet).
    on_status(reason): called with why the pets are hidden ("" when visible)."""
    backend.setup()
    on_status = on_status or (lambda reason: None)
    on_status("")
    world = World()
    world.SW, world.SH, world.dscale = backend.SW, backend.SH, backend.dscale
    STEP = backend.step
    has_cursor = backend.cursor_source is not None
    loop = GLib.MainLoop()
    S = {"visible": True, "last": time.monotonic(), "rate": 0, "timer": 0, "press": None, "drag": None,
         "last_click": (0.0, None), "click_timer": 0, "want_move": "follow"}
    windows = {}
    ball_win = {}

    load_css("window.overpaws, window.overpaws * { background: transparent; box-shadow: none; }")

    # ------------------------------------------------------------ windows
    def make(w, h):
        win = backend.make_window(w, h)
        area = Gtk.DrawingArea()
        area.set_size_request(w, h)
        win.set_child(area)
        return win, area

    def place(rec, x, y, w, h):
        nx = int(min(max(x, 0), world.SW - w)) // STEP * STEP     # whole device pixels keep the art crisp
        ny = int(min(max(y, 0), world.SH - h)) // STEP * STEP
        if (nx, ny) != (rec["x"], rec["y"]):
            backend.place(rec["win"], nx, ny)
            rec["x"], rec["y"] = nx, ny

    def set_region(rec, rects):
        surf = rec["win"].get_surface()
        if surf is None:
            return
        key = tuple(tuple(int(v) // 4 for v in r) for r in rects)
        if key == rec.get("region"):
            return
        rec["region"] = key
        surf.set_input_region(cairo.Region([cairo.RectangleInt(int(x), int(y), max(1, int(w)), max(1, int(h)))
                                            for x, y, w, h in rects]))

    def add_pet_window(key):
        win, area = make(WW, WH)
        rec = {"win": win, "area": area, "x": -1, "y": -1, "region": None, "key": key, "sprite": (0, 0, 0, 0),
               "menu_hits": []}
        area.set_draw_func(lambda a, cr, w, h, r=rec: draw_pet_window(cr, r))
        click = Gtk.GestureClick(button=0)
        click.connect("pressed", lambda g, n, x, y, r=rec: on_press(g, r, x, y))
        click.connect("released", lambda g, n, x, y, r=rec: on_release(r, x, y))
        area.add_controller(click)
        mo = Gtk.EventControllerMotion()
        mo.connect("leave", lambda c, r=rec: set_hover(r, False))
        mo.connect("motion", lambda c, x, y, r=rec: on_motion(r, x, y))
        area.add_controller(mo)
        sc = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.VERTICAL)
        sc.connect("scroll", lambda c, dx, dy, r=rec: on_scroll(r))
        area.add_controller(sc)
        windows[key] = rec
        p = world.pets[key]
        place(rec, p.x - WW / 2, p.y - WH + 30, WW, WH)
        win.connect("realize", lambda w, r=rec: set_region(r, [(0, 0, 1, 1)]))
        if S["visible"]:
            backend.show(win)
        set_region(rec, [(0, 0, 1, 1)])
        return rec

    def ensure_ball_window():
        if not ball_win:
            win, area = make(BW, BW)
            ball_win.update({"win": win, "area": area, "x": -1, "y": -1, "region": None})
            area.set_draw_func(lambda a, cr, w, h: draw_ball_window(cr))
            click = Gtk.GestureClick(button=0)
            click.connect("pressed", lambda g, n, x, y: kick_ball(x + ball_win["x"], y + ball_win["y"]))
            area.add_controller(click)
        return ball_win

    # ------------------------------------------------------------ drawing
    font = Pango.FontDescription.from_string("Sans Bold 9")
    emoji_font = Pango.FontDescription.from_string("Noto Color Emoji 14")
    small_font = Pango.FontDescription.from_string("Sans Bold 7")

    def text_layout(cr, text, f):
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(f)
        lay.set_text(text, -1)
        return lay

    def bubble(cr, cx, top, text):
        lay = text_layout(cr, text, font)
        tw, th = lay.get_pixel_size()
        w, h = tw + 14, th + 6
        x = min(max(cx - w / 2, 2), WW - w - 2)
        y = max(2, top - h - 6)
        s = 2
        cr.set_source_rgba(0.08, 0.06, 0.08, 0.9)
        cr.rectangle(round(x), round(y + s), w, h - 2 * s)
        cr.rectangle(round(x + s), round(y), w - 2 * s, h)
        cr.fill()
        cr.set_source_rgb(1, 1, 1)
        cr.rectangle(round(x + s), round(y + s), w - 2 * s, h - 2 * s)
        cr.fill()
        tx = round(min(max(cx, x + 8), x + w - 8))
        for i in range(3):
            cr.rectangle(tx - (2 - i) * s, round(y + h - s + i * s), (5 - 2 * i) * s, s)
        cr.fill()
        cr.set_source_rgb(0.14, 0.11, 0.13)
        cr.move_to(round(x + 7), round(y + 3))
        PangoCairo.show_layout(cr, lay)

    def draw_menu(cr, cx, top, p, rec):
        items = menu_items(p)
        bw = 38
        total = len(items) * bw + 8
        x0 = min(max(cx - total / 2, 2), WW - total - 2)
        y0 = max(2, top - 58)
        cr.set_source_rgba(0.09, 0.09, 0.12, 0.94)
        cr.rectangle(round(x0), round(y0 + 3), total, 46)
        cr.rectangle(round(x0 + 3), round(y0), total - 6, 52)
        cr.fill()
        hits = []
        for i, (act, icon, label) in enumerate(items):
            bx = x0 + 4 + i * bw
            hits.append((bx, y0, bw, 52, act))
            lay = text_layout(cr, icon, emoji_font)
            tw, th = lay.get_pixel_size()
            cr.move_to(round(bx + (bw - tw) / 2), round(y0 + 5))
            PangoCairo.show_layout(cr, lay)
            lay = text_layout(cr, label, small_font)
            tw, th = lay.get_pixel_size()
            cr.set_source_rgba(1, 1, 1, 0.88)
            cr.move_to(round(bx + (bw - tw) / 2), round(y0 + 35))
            PangoCairo.show_layout(cr, lay)
        rec["menu_hits"] = hits
        return (x0, y0, total, 52)

    def draw_pet_window(cr, rec):
        p = world.pets.get(rec["key"])
        if p is None:
            return
        now = time.monotonic()
        ox, oy = rec["x"], rec["y"]
        lx, ly = p.x - ox, p.y - oy
        px = world.px
        if p.prop == "bowl":
            draw_bowl(cr, p.prop_x - ox, p.prop_y - oy, px, p.food)
        if p.prop == "spring":
            draw_spring(cr, p.prop_x - ox, p.prop_y - oy + 2 * px, px, p.t)
        view, pose, frame, angle = world.look(p)
        if not p.ride_on and view != "top":
            cr.set_source_rgba(0, 0, 0, 0.18)
            cr.rectangle(round(lx - 7 * px), round(ly - px), 14 * px, 2 * px)
            cr.fill()
        ay = ly - p.z - (12 * px if view == "top" else 0)
        if p.ride_on:
            capy = world.pets.get(p.ride_on)
            ay = ly - (8 * px if capy and capy.state in ("lie", "sleep") else 12 * px)
        if p.state == "bath":
            ay += 3 * px
        w, h, aox, aoy = PA.draw(cr, p.key, view, pose, frame, p.face, lx, ay, px, angle, dscale=world.dscale)
        sx, sy = lx - aox, ay - aoy
        rec["sprite"] = (sx, sy, w, h)
        if p.prop == "spring":
            draw_spring(cr, p.prop_x - ox, p.prop_y - oy + 2 * px, px, p.t, front=True)
        for kind, x, y, vx, vy, life, mx in p.parts:
            a = max(0.0, min(1.0, life / mx * 1.5))
            X, Y = x - ox, y - oy
            sp = max(2, px - 1)
            if kind == "heart":
                heart(cr, X, Y, sp, a)
            elif kind == "sparkle":
                sparkle(cr, X, Y, sp, a)
            elif kind == "crumb":
                cr.set_source_rgba(0.6, 0.36, 0.2, a)
                cr.rectangle(round(X), round(Y), px, px)
                cr.fill()
            elif kind == "steam":
                cr.set_source_rgba(1, 1, 1, 0.4 * a)
                r = round(2 + (mx - life) * 1.5) * px
                cr.rectangle(round(X - r / 2), round(Y - r / 2), r, r)
                cr.fill()
            elif kind == "z":
                cr.set_source_rgba(0.85, 0.9, 1, a)
                for (i, j) in ((0, 0), (1, 0), (2, 0), (1, 1), (0, 2), (1, 2), (2, 2)):
                    cr.rectangle(round(X + i * sp), round(Y + j * sp), sp, sp)
                cr.fill()
        # sprite grids have empty margins: trim the click area to the visible body
        rects = [(sx + w * 0.18, sy + h * 0.18, w * 0.64, h * 0.82)]
        if S["drag"] == p.key:
            rects = [(0, 0, WW, WH)]          # keep getting motion while carried
        top = sy + h * 0.12
        if world.menu and world.menu[0] == p.key:
            rects.append(draw_menu(cr, lx, top, p, rec))
        else:
            rec["menu_hits"] = []
            text = p.bubble if p.bubble_until > now else (p.name if p.hover else "")
            if text:
                bubble(cr, lx, top, text)
        set_region(rec, rects)

    def draw_ball_window(cr):
        b = world.ball
        if not b or b.held_by:
            return
        s = max(2, round(world.px) - 1)
        cr.set_source_rgba(0, 0, 0, 0.18)
        cr.rectangle(22 - 3 * s, 36, 6 * s, s)
        cr.fill()
        draw_ball(cr, b.kind, 22, 32 - min(b.z * 0.5, 16) - 2 * s, s)

    # ------------------------------------------------------------ menu / input
    def menu_items(p):
        k = p.kind
        items = [("feed", p.info["food"], "Feed"), ("play", p.info["toy"], "Play"),
                 ("treat", p.info["treat"] if k != "cat" else "🍤", "Treat"),
                 ("wake", "☀️", "Wake") if p.state == "sleep" else ("nap", "💤", "Nap"),
                 ("zoomies", "🌀", "Zoomies") if k == "dog" else ("trick", "✨", "Trick")]
        if k == "capy":
            items.append(("bath", "♨️", "Spa"))
        if len(world.pets) > 1:
            items.append(("call", "📣", "Call all"))
        return items

    def wake_fast():
        if S["rate"] != 33 and S["visible"]:
            run_loop(True)

    def in_sprite(rec, x, y):
        sx, sy, w, h = rec["sprite"]
        return sx + w * 0.15 <= x <= sx + w * 0.85 and sy + h * 0.15 <= y <= sy + h

    def on_press(g, rec, x, y):
        btn = g.get_current_button()
        p = world.pets.get(rec["key"])
        if not p:
            return
        for bx, by, bw, bh, act in rec.get("menu_hits", []):
            if bx <= x <= bx + bw and by <= y <= by + bh:
                world.menu = None
                world.interact(p, act)
                wake_fast()
                return
        if not in_sprite(rec, x, y):
            world.menu = None
            return
        if btn == 3:
            world.menu = None if world.menu and world.menu[0] == p.key else (p.key, None, time.monotonic() + 8)
            wake_fast()
            return
        S["press"] = (p.key, x + rec["x"], y + rec["y"])
        wake_fast()

    def on_motion(rec, x, y):
        gx, gy = x + rec["x"], y + rec["y"]
        pr = S["press"]
        if S["drag"]:
            # works everywhere, even where the desktop does not tell apps the cursor position
            world.cursor = (gx, gy)
            return
        if pr and math.hypot(gx - pr[1], gy - pr[2]) > 6:
            p = world.pets.get(pr[0])
            if p:
                S["drag"] = p.key
                world.cursor = (gx, gy)
                p.ride_on = None
                world.start(p, "held")
                p.say(random.choice(["!!", "Wheee", "Up we go!"]) if p.kind != "capy" else "…", 1.5)
                if world.ball and world.ball.held_by == p.key:
                    world.ball.held_by = None
            return
        hov = in_sprite(rec, x, y)
        p = world.pets.get(rec["key"])
        if p and p.hover != hov:
            p.hover = hov
            rec["win"].set_cursor(Gdk.Cursor.new_from_name("pointer", None) if hov else None)
            wake_fast()

    def set_hover(rec, on):
        p = world.pets.get(rec["key"])
        if p and not on:
            p.hover = False

    def on_release(rec, x, y):
        pr = S["press"]
        S["press"] = None
        if S["drag"]:
            p = world.pets.get(S["drag"])
            S["drag"] = None
            if p:
                p.z, p.vz = 8 * world.px, 0
                world.start(p, "sitfront" if world.move != "bottom" else "idle", 3)
                p.say({"dog": "*shakes*", "cat": "*lands on feet*", "capy": "…"}[p.kind], 1.4)
                world.cursor_moved = 0      # don't run straight back to the cursor
            return
        if not pr:
            return
        p = world.pets.get(pr[0])
        if not p:
            return
        last_t, last_k = S["last_click"]
        now = time.monotonic()
        if last_k == p.key and now - last_t < 0.35:
            S["last_click"] = (0.0, None)
            if S["click_timer"]:
                GLib.source_remove(S["click_timer"])
                S["click_timer"] = 0
            world.interact(p, "trick")
        else:
            S["last_click"] = (now, p.key)

            def single():
                S["click_timer"] = 0
                if S["last_click"][1] == p.key:
                    world.interact(p, "pet")
                    wake_fast()
                return False
            S["click_timer"] = GLib.timeout_add(300, single)
        wake_fast()

    def on_scroll(rec):
        p = world.pets.get(rec["key"])
        if p and p.hover:
            world.interact(p, "brush")
            wake_fast()
        return True

    def kick_ball(cx, cy):
        b = world.ball
        if not b:
            return
        ang = math.atan2(b.y - cy - 10, b.x - cx) + random.uniform(-0.5, 0.5)
        sp = random.uniform(420, 600)
        b.vx, b.vy, b.vz = math.cos(ang) * sp, math.sin(ang) * sp * (world.move != "bottom"), 160
        for o in world.pets.values():
            if o.state not in ("held", "sleep") and not o.ride_on:
                world.start(o, "chase")
        wake_fast()

    # ------------------------------------------------------------ settings
    def apply_conf():
        c = config.load()
        on = config.active(c)
        if not on:
            save_state(world)
            loop.quit()
            return
        pause.configure(c)
        world.px = pixel_size(c["size"], world.dscale)
        S["want_move"] = c["move"]
        # following needs the cursor position; where the desktop won't share it, roam instead
        world.move = c["move"] if (c["move"] != "follow" or has_cursor) else "roam"
        for k in list(world.pets):
            if k not in on:
                del world.pets[k]
                rec = windows.pop(k, None)
                if rec:
                    rec["win"].destroy()
        new = []
        for k in ORDER:
            if k not in on:
                continue
            if k in world.pets:
                world.pets[k].name = on[k]
                continue
            pet = Pet(k, on[k], *world.cursor)
            if world.move == "follow":
                pet.x, pet.y = world.slot(pet)
            else:
                pet.x, pet.y = world.rand_point()
            pet.x += random.uniform(-40, 40)
            world.clamp(pet)
            world.pets[k] = pet
            new.append(k)
        if new:
            load_state(world, new)
            for k in list(windows):          # rebuild in stacking order (Mochi above Yuzu)
                windows.pop(k)["win"].destroy()
            for k in ORDER:
                if k in world.pets:
                    add_pet_window(k)
            for k in new:
                world.pets[k].say(random.choice(["Hi!", "❤", world.pets[k].name + "!"]), 1.8)

    # ------------------------------------------------------------ main loop
    def poll_cursor(now):
        pos = backend.cursor()
        if pos is None:
            return
        if math.hypot(pos[0] - world.cursor[0], pos[1] - world.cursor[1]) > 3:
            world.cursor_moved = now
        world.cursor = pos

    def tick():
        now = time.monotonic()
        dt = min(0.1, now - S["last"])
        S["last"] = now
        if has_cursor and (world.move == "follow" or S["drag"]):
            poll_cursor(now)
        if S["drag"]:
            p = world.pets.get(S["drag"])
            if p:
                p.x, p.y, p.z = world.cursor[0], world.cursor[1] + 14 * world.px, 0
        busy = world.update(dt, now) or S["drag"] is not None or world.menu is not None
        for k, rec in windows.items():
            p = world.pets.get(k)
            if p:
                place(rec, p.x - WW / 2, p.y - WH + 30, WW, WH)
                rec["area"].queue_draw()
        b = world.ball
        if b and not b.held_by and S["visible"]:
            bw = ensure_ball_window()
            place(bw, b.x - BW / 2, b.y - BW + 6, BW, BW)
            if not bw["win"].get_visible():
                backend.show(bw["win"])
                set_region(bw, [(6, 6, BW - 12, BW - 6)])
            bw["area"].queue_draw()
        elif ball_win and ball_win["win"].get_visible():
            ball_win["win"].set_visible(False)
        backend.tick()
        want = 33 if busy else (100 if world.move == "follow" else 160)
        if want != S["rate"]:
            S["rate"] = want
            S["timer"] = GLib.timeout_add(want, tick)
            return False
        return True

    def run_loop(on):
        if S["timer"]:
            GLib.source_remove(S["timer"])
            S["timer"] = 0
        S["rate"] = 0
        if on:
            S["last"] = time.monotonic()
            S["rate"] = 33
            S["timer"] = GLib.timeout_add(33, tick)

    def on_pause(paused):
        on_status(pause.reason() if paused else "")
        show = not paused
        if show == S["visible"]:
            return
        S["visible"] = show
        for rec in windows.values():
            if show:
                backend.show(rec["win"])
            else:
                rec["win"].set_visible(False)
            rec["region"] = None
        if ball_win:
            ball_win["win"].set_visible(show and world.ball is not None)
        run_loop(show)

    # ------------------------------------------------------------ watchers (inotify / D-Bus / IPC, no busy polling)
    from gi.repository import Gio
    os.makedirs(config.CONFIG_DIR, exist_ok=True)
    conf_mon = Gio.File.new_for_path(config.CONFIG).monitor_file(Gio.FileMonitorFlags.NONE, None)
    conf_pending = [0]

    def conf_changed(*_):
        if conf_pending[0]:
            return

        def go():
            conf_pending[0] = 0
            apply_conf()
            return False
        conf_pending[0] = GLib.timeout_add(150, go)
    conf_mon.connect("changed", conf_changed)

    pause = Pause(on_pause)
    backend.watch_fullscreen(pause.set_fullscreen)
    GLib.timeout_add_seconds(60, lambda: (save_state(world), True)[1])
    try:
        from gi.repository import GLibUnix
        for sg in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            GLibUnix.signal_add(GLib.PRIORITY_DEFAULT, sg, lambda *_: (loop.quit(), False)[1])
    except (ImportError, ValueError, AttributeError):
        for sg in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sg, lambda *_: (loop.quit(), False)[1])

    try:
        if has_cursor:
            poll_cursor(time.monotonic())
        else:
            world.cursor = (world.SW * random.uniform(0.3, 0.7), world.SH * 0.7)
        pause.configure(config.load())      # hidden from the start if a game is already running
        apply_conf()
        if not world.pets:
            return 0
        run_loop(S["visible"])
        loop.run()
    finally:
        save_state(world)
    return 0
