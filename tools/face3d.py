"""Found & Lost's PEDAL / HIDDEN page as a stomp3d scene (0.2.0): the artwork and the hardware, in the flat page's own
positions. The sage-green pedal and its deep green hidden-options panel lie side by side on the desk. make_skin.py --scene
exports it, tools/stomp3d/bake.py bakes it into tools/chassis/. MIT, (c) 2026 GreasyCratez.
"""
import math
import os
import random
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "stomp3d"))
import stomp3d  # noqa: E402
import gc_mark  # noqa: E402
import skin  # noqa: E402

K = stomp3d.K
SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")

FACE = (10, 6, 612, 616)
HID = (658, 6, 612, 616)
STRIP = 204
K1Y, K2Y = 57, 216
KNOB, SMALL = 78, 66
NAME_DY, ALIAS_DY, WIN_DY = 49, 67, 91   # printed name, its second function, the value window: centres below a knob's
WIN_W, WIN_H = 122, 26
TOG_Y, LEG_Y = 354, 397
FLEG_Y = 393                             # the pedal's own legends: 4 up, so that SPREAD has air
HKNOB, HDROP = 66, 4                     # the panel's knobs: smaller and lower, clear of the border line
TILE_Y1, TILE_Y2 = 448, 482
LED_Y, LED_R = 515, 7.5
LIVE_Y, PRE_Y = 539, 567
FS_Y, FS = 575, 72
WV_Y = 482                               # WET VOL
KEY_Y, KEY_D = 530, 74                   # HOLD

SAGE, SAGE_LO = (99, 140, 108), (79, 116, 89)
INK_L, INK_C, INK_R = (206, 243, 146), (246, 245, 226), (236, 243, 92)      # left, centre, right print
INK = (INK_L, INK_C, INK_R)
PRINT_DK, BOLD = (0, 9, 4), .5                   # the second-function print
TILE, TILE_INK = (240, 235, 218), (18, 48, 36)
BADGE = (18, 54, 41)
CONFETTI = [(190, 202, 66), (204, 216, 80), (138, 184, 98), (152, 196, 108), (174, 208, 134), (216, 222, 108)]
GOLD = (238, 200, 78)
HID_C, HID_LO = (20, 66, 53), (10, 42, 35)
HLINE, HTEXT, HSOFT = (214, 226, 90), (240, 238, 220), (166, 190, 104)
HID_HI = (44, 112, 86)


def cx(panel, col):
    return panel[0] + STRIP // 2 + STRIP * col


# --- cut paper ------------------------------------------------------------------------------------------------------
def outline(kind, r, rot):
    a0 = math.radians(rot)
    if kind in ("square", "octagon", "hex"):
        n, f = {"square": (4, 1.25), "octagon": (8, 1.08), "hex": (6, 1.12)}[kind]
        return [(r * f * math.cos(a0 + math.pi / n + k * math.tau / n), r * f * math.sin(a0 + math.pi / n + k * math.tau / n)) for k in range(n)]
    if kind == "flower":
        return [(r * (1 + .11 * math.cos(8 * t)) * math.cos(a0 + t), r * (1 + .11 * math.cos(8 * t)) * math.sin(a0 + t)) for t in (math.tau * k / 160 for k in range(160))]
    if kind == "star":
        out = []
        for k in range(160):
            t = math.tau * k / 160
            rr = r * (.50 + .78 * abs(math.cos(2 * t)) ** 2.6)
            out.append((rr * math.cos(a0 + t), rr * math.sin(a0 + t)))
        return out
    return None


def shape(kind, x, y, r, rot, soft=.10):
    """(mask, left, top): one cut-paper shape at print resolution with softly rounded corners."""
    s2, R = 2, int(r * 1.6 * K) + 4
    m = Image.new("L", (2 * R * s2,) * 2, 0)
    d, c, q = ImageDraw.Draw(m), R * s2, K * s2
    pts = outline(kind, r, rot)
    if pts:
        d.polygon([(c + a * q, c + b * q) for a, b in pts], fill=255)
    elif kind == "pill":
        a = math.radians(rot)
        dx, dy = math.cos(a) * r * .62 * q, math.sin(a) * r * .62 * q
        d.line([(c - dx, c - dy), (c + dx, c + dy)], fill=255, width=int(r * 1.25 * q))
        for s in (-1, 1):
            u = r * .625 * q
            d.ellipse([c + s * dx - u, c + s * dy - u, c + s * dx + u, c + s * dy + u], fill=255)
    else:
        d.ellipse([c - r * q, c - r * q, c + r * q, c + r * q], fill=255)
    if kind in ("square", "octagon", "hex", "star"):
        m = m.filter(ImageFilter.GaussianBlur(r * soft * q)).point(lambda v: max(0, min(255, (v - 112) * 8)))
    m = m.resize((2 * R, 2 * R), Image.LANCZOS)
    return m, int(round(x * K)) - R, int(round(y * K)) - R


def paper(size, col, hi=.20, lo=.10):
    """A sheet of coloured paper, lit from the top left."""
    g = Image.linear_gradient("L").resize((size, size)).rotate(35, resample=Image.BICUBIC, fillcolor=128)
    a = Image.new("RGB", (size, size), tuple(int(v + (255 - v) * hi) for v in col))
    b = Image.new("RGB", (size, size), tuple(int(v * (1 - lo)) for v in col))
    return Image.composite(b, a, g).convert("RGBA")


class Sheet:
    """Collects cut-paper pieces: ink, shadow, foil and emboss mask, so each is blended once."""

    def __init__(self, size):
        self.ink = Image.new("RGBA", size, (0, 0, 0, 0))
        self.shadow = Image.new("L", size, 0)
        self.foil = Image.new("RGBA", size, (0, 0, 0, 0))
        self.lift = Image.new("L", size, 0)

    def piece(self, kind, x, y, r, rot, col, opacity=1.0, foil=False, shadow=(1.0, 1.7), soft=.10):
        m, l, t = shape(kind, x, y, r, rot, soft)
        self.shadow.paste(255, (l + int(shadow[0] * K), t + int(shadow[1] * K)), m)
        self.lift.paste(255, (l, t), m)
        p = paper(m.width, col)
        p.putalpha(m.point(lambda v: int(v * opacity)))
        self.ink.alpha_composite(p, (max(0, l), max(0, t)))
        if foil:                                                   # a thin veil of metal over the paper: a glint, never brown
            p.putalpha(m.point(lambda v: int(v * .38)))
            self.foil.alpha_composite(p, (max(0, l), max(0, t)))

    def under(self, im, dark, amount, blur=1.1):
        """Composite shadow and pieces UNDER what `im` already holds."""
        sh = Image.new("RGBA", im.size, tuple(dark) + (0,))
        sh.putalpha(self.shadow.filter(ImageFilter.GaussianBlur(blur * K)).point(lambda v: int(v * amount)))
        sh.alpha_composite(self.ink)
        sh.alpha_composite(im)
        im.paste(sh, (0, 0))


WORDS = [("FOUND", TILE_Y1, -17), ("&LOST", TILE_Y2, 15)]
KINDS = ["square", "flower", "circle", "octagon", "square", "flower", "square", "circle", "octagon", "square"]
PITCH, TILE_R = 36, 16.6
RED = (255, 70, 60)


def tiles(pr):
    """FOUND / &LOST on ivory letter tiles: each a raised piece with its own shadow, the letter pressed into it."""
    sh, rnd = Sheet(pr.im.size), random.Random(7)
    letters = Image.new("L", pr.im.size, 0)
    f = ImageFont.truetype(SEMI, int(25 * K))
    f2 = ImageFont.truetype(SEMI, int(24 * K))
    k = 0
    for word, y, dx in WORDS:
        x0 = FACE[0] + FACE[2] / 2 - (len(word) - 1) * PITCH / 2 + dx
        for i, c in enumerate(word):
            kind, rot = KINDS[k], rnd.uniform(-9, 9)
            x, yy = x0 + i * PITCH, y + rnd.uniform(-1.6, 1.6)
            r = TILE_R * (.90 if kind == "square" else 1.0 if kind != "flower" else .98)
            sh.piece(kind, x, yy, r, rot, TILE, shadow=(1.6, 2.8), soft=.08)
            g = Image.new("L", (48 * K,) * 2, 0)
            ImageDraw.Draw(g).text((24 * K, 24 * K), c, font=f if c != "&" else f2, fill=255, anchor="mm")
            bb = g.getbbox()                                       # centre the letter itself, not its line box
            g = ImageChops.offset(g, int(24 * K - (bb[0] + bb[2]) / 2), int(24 * K - (bb[1] + bb[3]) / 2))
            g = g.rotate(-rot * (1 if kind == "square" else .5), resample=Image.BICUBIC)
            letters.paste(255, (int((x - 24) * K), int((yy - 24) * K)), g)
            pr.note(c, (x - 15, yy - 14, x + 15, yy + 14), None, TILE_INK)
            k += 1
    top = Image.new("RGBA", pr.im.size, (0, 0, 0, 0))
    sh.under(top, (6, 26, 16), .62, 1.3)
    ink = Image.new("RGBA", pr.im.size, TILE_INK + (255,))
    ink.putalpha(letters)
    top.alpha_composite(ink)
    pr.im.alpha_composite(top)
    return sh.lift, letters


def clear_of(sc, gap):
    """f(x, y, r) -> is a disc free of every word, legend, window and piece of hardware?"""
    boxes = [t["box"] for t in sc.print.texts + sc.extra]
    disc = []
    for kind, f in (("knobs", .5), ("stomps", .5), ("leds", 0), ("toggles", 0), ("keys", .5)):
        for o in sc.j[kind]:
            rr = o["d"] * f + 3 if f else o["r"] * 1.6 + 3 if kind == "leds" else 25 * o["s"]
            disc.append((o["x"], o["y"], rr))
            disc.append((o["x"], o["y"] - 7, rr))
            if kind == "toggles":
                disc += [(o["x"] + s * 26, o["y"], 20) for s in (-1, 1)]

    def ok(x, y, r):
        for a, b, c, d in boxes:
            if math.hypot(x - max(a, min(c, x)), y - max(b, min(d, y))) < r + gap:
                return False
        return all(math.hypot(x - a, y - b) > r + q + gap * .4 for a, b, q in disc)
    return ok, disc


def build(widgets):
    """widgets = make_skin.face_widgets(): every live control in flat positions."""
    coal = dict(shape="dome", height=.30, skirt=(30, 31, 34), cap_color=(46, 47, 51), cap=.77, rough=.34, coat=.45)
    sc = stomp3d.Scene(
        slabs=[dict(id="face", rect=list(FACE), height=.95, radius=30, color=SAGE, color2=SAGE_LO, finish="gloss",
                    jacks=[[-1, 330], [-1, 440], [1, 330], [1, 440]], dips=[[206, 312], [320, 426]]),
               dict(id="hidden", rect=list(HID), height=.42, radius=24, color=HID_C, color2=HID_LO, finish="satin", bevel=.07)],
        styles={"coal_l": coal, "coal_c": dict(coal), "coal_r": dict(coal)}, lens_off=(40, 46, 40))
    pr = sc.print
    d = pr.d
    # ---- the pedal
    names = ((("TIME", "ALT"), ("MODIFY", "EQ")), (("MIX", "SPILL"), ("BLEND", "GLUE")), (("TIME", "ALT"), ("MODIFY", "EQ")))
    for col, rows in enumerate(names):
        c = cx(FACE, col)
        for (name, alias), ky in zip(rows, (K1Y, K2Y)):
            pr.text((c, ky + NAME_DY), name, SEMI, 22, INK[col], track=1.8)
            pr.text((c, ky + ALIAS_DY), alias, SEMI, 17.5, PRINT_DK, track=1.8, bold=BOLD)
        if col != 1:                                                 # MODIFY: A to the left of noon, B to the right
            r = 53
            for a0, a1 in ((150, 250), (290, 390)):
                d.arc([c - r, K2Y - r, c + r, K2Y + r], a0, a1, fill=INK[col] + (255,), width=5)
                for a in (a0, a1):
                    x, y = c + (r - 2.5) * math.cos(math.radians(a)), K2Y + (r - 2.5) * math.sin(math.radians(a))
                    d.ellipse([x - 2.5, y - 2.5, x + 2.5, y + 2.5], fill=INK[col] + (255,))
            for s, t in ((-1, "A"), (1, "B")):
                pr.text((c + s * 53, K2Y + 40), t, SEMI, 19, PRINT_DK, track=0, bold=BOLD)
    pr.text((cx(FACE, 1), FLEG_Y + 24), "SPREAD", SEMI, 17.5, PRINT_DK, track=1.8, bold=BOLD)
    for col, t in ((0, "L"), (2, "R")):
        x, y = cx(FACE, col) + (-1 if col == 0 else 1) * 50, FS_Y - 43
        d.ellipse([x - 14, y - 14, x + 14, y + 14], fill=BADGE + (255,))
        pr.text((x, y), t, SEMI, 20, INK[col], track=0)
    pr.mark(gc_mark, cx(FACE, 1), 599, 58, INK_C)
    lift, letters = tiles(pr)
    # ---- the hidden panel: deep green, a thin lime line, paper shapes pressed into the metal
    d.rounded_rectangle([HID[0] + 8, HID[1] + 8, HID[0] + HID[2] - 8, HID[1] + HID[3] - 8], radius=18, outline=HLINE + (255,), width=1.2)
    for c in (1, 2):
        for y in range(28, 600, 9):
            d.ellipse([HID[0] + STRIP * c - 1.1, y, HID[0] + STRIP * c + 1.1, y + 2.2], fill=(96, 132, 82))
    pr.text((HID[0] + 22, 480), "HIDDEN OPTIONS", SEMI, 17.5, HLINE, track=2.6, angle=90)
    c0, c1, c2 = (cx(HID, c) for c in range(3))
    for c, rows in ((c0, (("L ALT", "L TIME"), ("L EQ", "L MODIFY"))), (c1, (("SPILL", "MIX"), ("GLUE", "BLEND"))), (c2, (("R ALT", "R TIME"), ("R EQ", "R MODIFY")))):
        for (n, u), ky in zip(rows, (K1Y, K2Y)):
            pr.text((c, ky + NAME_DY), n, SEMI, 20, HTEXT, track=1.5)
            pr.text((c, ky + ALIAS_DY), "UNDER " + u, SEMI, 17.5, HSOFT, track=.8)
    for c, ky, a, b in ((c0, K2Y, "DARK", "THIN"), (c2, K2Y, "DARK", "THIN"), (c1, K1Y, "NONE", "UNITY"), (c1, K2Y, "OFF", "GRIT")):
        pr.text((c - 62, ky + 32), a, SEMI, 17.5, HLINE, track=.8)
        pr.text((c + 62, ky + 32), b, SEMI, 17.5, HLINE, track=.8)
    for c, t in ((c0, "DRY KILL"), (c1, "SPREAD"), (c2, "RES TYPE")):
        pr.text((c, LEG_Y + 24), t, SEMI, 18, HLINE, track=1.8)
    for c, t, l1, l2 in ((c0, "L HOLD", "1 FREEZE  2 FREEZE", "3 PAUSE"), (c2, "R HOLD", "4 INFINITE  5 INF / FRZ", "6 RND / STOP")):
        pr.text((c, KEY_Y - 53), t, SEMI, 18, HTEXT, track=1.8)
        pr.text((c - 2, KEY_Y + 51), l1, SEMI, 17.5, HSOFT, track=.6)
        pr.text((c - 2, KEY_Y + 70), l2, SEMI, 17.5, HSOFT, track=.6)
    pr.text((c1, WV_Y + 47), "WET VOL", SEMI, 20, HTEXT, track=1.5)
    # ---- hardware from the live table
    on_face = lambda w: w["cx"] < 640  # noqa: E731
    skin.scene(sc, widgets, SEMI, window=lambda w: (18, 50, 37) if on_face(w) else (5, 22, 18),
               rim=lambda w: (58, 92, 68) if on_face(w) else (62, 104, 84), key=(16, 58, 46))
    # ---- confetti, last, so that it can keep clear of every word and every part
    free, _ = clear_of(sc, 4.0)
    sh, rnd = Sheet(pr.im.size), random.Random(41)
    mid, done = FACE[0] + FACE[2] / 2, []
    want = [(17, 5), (13, 9), (10, 15), (7.5, 19), (5.5, 18), (3.6, 9)]
    for r, n in want:                                               # big pieces first, near the name; crumbs drift away
        k = 0
        for _ in range(5000):
            if k == n:
                break
            x, y = rnd.gauss(mid, 118 + (17 - r) * 6), rnd.gauss(468, 52 + (17 - r) * 3)
            if not (FACE[0] + 20 + r < x < FACE[0] + FACE[2] - 20 - r and 330 + r < y < 604 - r) or not free(x, y, r):
                continue
            if any(math.hypot(x - a, y - b) < r + q + 3 for a, b, q in done):
                continue
            kind = rnd.choice(("square", "square", "square", "circle", "flower", "star", "hex", "pill"))
            gold = rnd.random() < .24
            sh.piece(kind, x, y, r * .92, rnd.uniform(0, 90), GOLD if gold else rnd.choice(CONFETTI), foil=gold)
            done.append((x, y, r))
            k += 1
    sh.under(pr.im, (10, 34, 20), .50)
    pr._foil().alpha_composite(sh.foil)
    press, soft = Sheet(pr.im.size), []
    rnd = random.Random(12)
    for _ in range(4000):                                           # the same shapes, tone on tone, on the panel
        if len(soft) == 34:
            break
        r = rnd.choice((5, 6.5, 8, 10))
        x, y = rnd.uniform(HID[0] + 18 + r, HID[0] + HID[2] - 18 - r), rnd.uniform(24 + r, 604 - r)
        if free(x, y, r + 6) and all(math.hypot(x - a, y - b) > r + q + 14 for a, b, q in soft) and min(abs(x - HID[0] - STRIP * c) for c in (1, 2)) > r + 5:
            press.piece(rnd.choice(("square", "circle", "flower", "star", "hex")), x, y, r, rnd.uniform(0, 90), (52, 104, 74), opacity=.75)
            soft.append((x, y, r))
    press.under(pr.im, (4, 20, 14), .0)
    pr.raise_mask(ImageChops.lighter(sh.lift, press.lift), 45)
    pr.raise_mask(lift, 105)
    pr.raise_mask(letters, 40)
    return sc
