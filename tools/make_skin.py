#!/usr/bin/env python3
"""Found & Lost skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

Built the MoodRing / GenLoss way (same geometry, same widget kinds, same tabs), in the Lost + Found's sage green with
black knobs and coloured pointers, the confetti and the letter tiles, turned round: the tiles spell FOUND & LOST.

Five tabs (function keys):
  PEDAL   the pedal face as three vertical strips, like the real enclosure: left (TIME, MODIFY A-B, the 1-2-3 toggle,
          the L footswitch), centre (MIX, BLEND, the routing toggle, the preset toggle), right (TIME, MODIFY A-B,
          the 4-5-6 toggle, the R footswitch). Each strip is one Q-Link bank (a column of four).
          To its right the HIDDEN OPTIONS panel, each option where it lives on the pedal.
  HIDDEN  the same screen; the Q-Links now drive the three hidden columns (one bank each).
  DIPS    the two red dip switch banks (CONTROL, CUSTOMIZE) on the enclosure's top edge, the knobs standing above them:
          touch switches, and four Q-Link banks of four adjacent switches.
  MIDI    expression, ramp speed, tempo, MIDI channel (one Q-Link row), ramping, clock, preset save and the CC chart.
  BENT    the circuit-bent DSP board (tools/bent_board.py, shared by the family; tools/bent_spec.py):
          Xtal, Addr Slip, Lost, Found on top; Mode Hop, X-Talk, Bits 24/12/8 and the BEND toggle below.

One layout table drives both the TUI.json and the preview renders, so the previews show exactly the geometry the MPC
gets (text is approximate: the MPC draws labels in Titillium Web).

Usage:  make_skin.py <build/params.json> <out skins dir> [--preview <dir>] [--marker-font <path, mock-ups only>]
"""
import argparse
import json
import math
import os
import random
import shutil
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, menu_overlay_data, overlay_component)
import bent_board  # noqa: E402  the BENT page, shared look across the GreasyCratez family
import bent_spec   # noqa: E402
import face3d      # noqa: E402  the PEDAL / HIDDEN page as a 3D scene (tools/stomp3d)
import stomp3d     # noqa: E402
import skin        # noqa: E402  (tools/stomp3d/skin.py)

CHASSIS = os.path.join(HERE, "chassis")
CH = None           # stomp3d.Chassis, loaded in main()

FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")
PRODUCT = "Found & Lost"

# ------------------------------------------------------------------------------------------------------------------
# Parameters: a mirror of src/fl_params.h (checked against build/params.json)
# ------------------------------------------------------------------------------------------------------------------
PARAMS = ["Wet Vol", "L Time", "L Modify", "L Mode", "L On", "Mix", "Blend", "Routing", "Preset", "R Time", "R Modify",
          "R Mode", "R On",
          "L Alt", "Spill", "R Alt", "L EQ", "Glue", "R EQ", "Dry Kill", "Spread To", "Res Type", "L Hold", "R Hold",
          "Ramp L Time", "Ramp L Mod", "Ramp Blend", "Ramp R Mod", "Ramp R Time", "Bounce", "Sweep", "Polarity",
          "Miso", "Spread", "Latch", "L Swap", "R Swap", "Unsync", "Trails", "Bank",
          "Ramping", "Expression", "Exp Active", "Ramp Speed", "Clock", "Tempo", "MIDI Ch", "Save Left", "Save Right",
          "Xtal", "Addr Slip", "Lost", "Found", "Mode Hop", "X-Talk", "Bits", "Bend"]
P = {n: i for i, n in enumerate(PARAMS)}
# Choice parameters whose declared choices ARE the text the screen should show (these get replacementStrings).
# L Mode / R Mode ("1 Reverb", swap-dependent) and the HOLD switches ("Freeze ON") keep the plugin's own text.
CHOICES = {"Routing": ["L>R", "L+R", "L<R"], "Preset": ["Left", "Live", "Right"], "Spread To": ["L", "Both", "R"],
           "Res Type": ["Hybrid", "Clean", "Clipped"], "Sweep": ["Bottom", "Top"], "Polarity": ["Fwd", "Rev"],
           "Ramping": ["Stop", "Run"], "Clock": ["Host", "Free"], "Bits": ["24", "12", "8"]}
STEPS = {"L Mode": 3, "R Mode": 3, "L Hold": 2, "R Hold": 2}     # stepped, no replacement strings
BOOLS = ["L On", "R On", "Dry Kill", "Ramp L Time", "Ramp L Mod", "Ramp Blend", "Ramp R Mod", "Ramp R Time", "Bounce",
         "Miso", "Spread", "Latch", "L Swap", "R Swap", "Unsync", "Trails", "Bank", "Exp Active", "Save Left",
         "Save Right", "Bend"]


def H(name):
    return "Parameter %d" % P[name]


# ------------------------------------------------------------------------------------------------------------------
# Palette: the pedal's sage green, black knobs with coloured pointers, cream tiles, lime confetti
# ------------------------------------------------------------------------------------------------------------------
BODY_HI = (120, 157, 124)     # sage enclosure, light at the top
BODY_LO = (92, 127, 99)       # deeper towards the footswitches
EDGE = (58, 88, 66)
LBL_L = (176, 214, 112)       # left strip print (pale green)
LBL_C = (232, 233, 214)       # centre strip print (cream)
LBL_R = (218, 226, 86)        # right strip print (lime)
PRINT_DK = (28, 70, 50)       # the small second-function print
CAP = (40, 41, 44)            # black knob caps
CAP_HI = (88, 90, 96)
CAP_LO = (14, 14, 16)
ARC_L, ARC_R = (162, 206, 102), (214, 224, 80)
TILE = (236, 232, 218)        # the letter tiles
TILE_INK = (22, 54, 40)
CONFETTI = [(199, 211, 73), (214, 226, 90), (149, 192, 107), (163, 201, 118), (186, 216, 150), (226, 232, 120)]
BADGE = (21, 58, 44)
HID_BG_TOP, HID_BG_BOT = (22, 70, 57), (8, 38, 32)
HID_LINE = (207, 220, 78)
HID_TEXT = (238, 236, 216)
HID_HI = (44, 104, 80)
DIP_RED = (212, 60, 56)
DIP_RED_HI = (232, 88, 80)
DIP_RED_LO = (156, 34, 34)
LED_L, LED_C, LED_R = (172, 244, 112), (255, 238, 176), (232, 244, 84)
BG_TOP, BG_BOT = (20, 32, 27), (6, 13, 11)
W, HT = 1280, 628
SS = 4

FACE_X, HID_X, STRIP = face3d.FACE[0], face3d.HID[0], face3d.STRIP
PILL_DY, VAL_H = 38, 22       # MIDI page: value pill top below the knob's bottom edge, its height
VALUE_COL = (244, 244, 226)


def cx_of(panel_x, col):
    return panel_x + STRIP // 2 + STRIP * col


# ------------------------------------------------------------------------------------------------------------------
# Drawing helpers (GenLoss's)
# ------------------------------------------------------------------------------------------------------------------
def font(path, size):
    return ImageFont.truetype(path, size)


def rgba(rgb, a=255):
    return tuple(rgb) + (a,)


def argb(rgb, a=255):
    return "%02x%02x%02x%02x" % (a, rgb[0], rgb[1], rgb[2])


def mix(c1, c2, t):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


def bdraw(im):
    """ImageDraw that BLENDS translucent ink into an RGBA image (plain bdraw(im) on an RGBA image
    replaces the pixels, alpha and all, so a 40-alpha fill came out solid once the background was flattened to RGB).
    Shapes blend through the core's blend flag; tracked() lays translucent text on its own layer."""
    d = ImageDraw.Draw(im)
    d.draw = Image.core.draw(d.im, 1)
    d._target = im
    return d


def tracked(d, xy, text, fnt, fill, track=1.5, anchor="mm"):
    """Text with letter spacing. anchor 'mm' = centred on xy."""
    target = getattr(d, "_target", None)
    if target is not None and len(fill) == 4 and fill[3] < 255:
        lyr = Image.new("RGBA", target.size, (0, 0, 0, 0))
        total = tracked(ImageDraw.Draw(lyr), xy, text, fnt, tuple(fill[:3]) + (255,), track, anchor)
        lyr.putalpha(lyr.getchannel("A").point(lambda v, a=fill[3]: v * a // 255))
        target.alpha_composite(lyr)
        return total
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    x = xy[0] - total / 2 if anchor[0] == "m" else (xy[0] - total if anchor[0] == "r" else xy[0])
    asc, desc = fnt.getmetrics()
    y = xy[1] - (asc + desc) / 2 + desc * 0.35 if anchor[1] == "m" else xy[1]
    for ch, w_ in zip(text, widths):
        d.text((x, y), ch, font=fnt, fill=fill)
        x += w_ + track
    return total


def text_width(text, fnt, track):
    tmp = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    return sum(tmp.textlength(ch, font=fnt) for ch in text) + track * (len(text) - 1)


def rotated_text(text, fnt, fill, track=1.5, pad=4):
    """Text rotated 90 degrees counter-clockwise (reads bottom to top), as an RGBA image."""
    tmp = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    widths = [tmp.textlength(ch, font=fnt) for ch in text]
    total = int(sum(widths) + track * (len(text) - 1)) + 2 * pad
    asc, desc = fnt.getmetrics()
    im = Image.new("RGBA", (total, asc + desc + 2 * pad), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    tracked(d, (pad, pad), text, fnt, fill, track, anchor="lt")
    return im.rotate(90, expand=True, resample=Image.BICUBIC)


def downsample(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def radial(size, inner, outer, centre=(0.5, 0.5), power=1.0):
    im = Image.new("RGB", (size, size))
    px = im.load()
    cx, cy = centre[0] * size, centre[1] * size
    r = size / 2
    for y in range(size):
        for x in range(size):
            t = min(1.0, math.hypot(x - cx, y - cy) / r) ** power
            px[x, y] = mix(inner, outer, t)
    return im


def linear(w, h, c1, c2, angle_deg=90):
    """Linear gradient; angle 90 = top to bottom, 0 = left to right."""
    im = Image.new("RGB", (w, h))
    px = im.load()
    a = math.radians(angle_deg)
    dx, dy = math.cos(a), math.sin(a)
    proj = [x * dx + y * dy for x, y in ((0, 0), (w, 0), (0, h), (w, h))]
    lo, hi = min(proj), max(proj)
    for y in range(h):
        for x in range(w):
            px[x, y] = mix(c1, c2, (x * dx + y * dy - lo) / (hi - lo))
    return im


def circle_mask(size, r, cx=None, cy=None):
    m = Image.new("L", (size, size), 0)
    cx = size / 2 if cx is None else cx
    cy = size / 2 if cy is None else cy
    ImageDraw.Draw(m).ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    return m


# ------------------------------------------------------------------------------------------------------------------
# Hardware pieces
# ------------------------------------------------------------------------------------------------------------------
def knob_strip(size, pointer, frames=127, sweep=300.0):
    """The pedal's knob: a black knurled cap with a coloured pointer stripe, fixed top-left lighting."""
    big = size * SS
    base = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([big * 0.06, big * 0.10, big * 0.97, big * 1.0], fill=(4, 18, 10, 150))
    base = Image.alpha_composite(base, sh.filter(ImageFilter.GaussianBlur(big * 0.035)))
    rim_r = big * 0.46
    c, cy = big / 2, big * 0.48
    rim = linear(big, big, (70, 72, 78), (10, 10, 12), 55)
    base.paste(rim, (0, 0), circle_mask(big, rim_r, c, cy))
    d = ImageDraw.Draw(base)
    # knurling: fine diagonal teeth all round the skirt, lit on the upper left
    for k in range(96):
        a = 2 * math.pi * k / 96
        r0, r1 = rim_r * 0.80, rim_r * 0.99
        lit = math.cos(a + 2.3)
        col = (150, 152, 160, int(40 + 70 * max(0.0, lit))) if k % 2 == 0 else (0, 0, 0, 110)
        d.line([(c + math.cos(a) * r0, cy + math.sin(a) * r0), (c + math.cos(a + 0.05) * r1, cy + math.sin(a + 0.05) * r1)],
               fill=col, width=SS)
    d.ellipse([c - rim_r, cy - rim_r, c + rim_r, cy + rim_r], outline=(0, 0, 0, 230), width=int(SS * 1.2))
    top_r = big * 0.34
    top = radial(big, CAP_HI, CAP, centre=(0.40, 0.36), power=0.8)
    base.paste(top, (0, 0), circle_mask(big, top_r, c, cy))
    d = ImageDraw.Draw(base)
    d.ellipse([c - top_r, cy - top_r, c + top_r, cy + top_r], outline=(10, 10, 12, 220), width=int(SS * 1.2))
    d.arc([c - top_r + SS, cy - top_r + SS, c + top_r - SS, cy + top_r - SS], 200, 300, fill=(160, 162, 170, 110), width=SS)
    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))
    for fi in range(frames):
        v = fi / (frames - 1)
        ang = math.radians(-90 - sweep / 2 + sweep * v)
        im = base.copy()
        dd = ImageDraw.Draw(im)
        # the pointer: a painted stripe from the centre over the edge of the cap
        p0 = (c + math.cos(ang) * top_r * 0.05, cy + math.sin(ang) * top_r * 0.05)
        p1 = (c + math.cos(ang) * rim_r * 0.97, cy + math.sin(ang) * rim_r * 0.97)
        w_ = int(big * 0.07)
        dd.line([p0, p1], fill=rgba(mix(pointer, (0, 0, 0), 0.35)), width=w_ + SS * 2)
        dd.line([p0, p1], fill=rgba(pointer), width=w_)
        dd.line([(p0[0] - SS * 0.6, p0[1] - SS * 0.6), (p1[0] - SS * 0.6, p1[1] - SS * 0.6)],
                fill=rgba(mix(pointer, (255, 255, 255), 0.45), 160), width=max(1, w_ // 3))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def pill_button(text, on, w, h, colour, ink=(255, 255, 255)):
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([SS, SS, w * SS - SS, h * SS - SS], radius=h * SS / 2 - SS,
                        fill=rgba(colour) if on else (255, 255, 255, 60), outline=rgba(colour), width=int(SS * 2))
    tracked(d, (w * SS / 2, h * SS / 2), text, font(FONT_SEMI, int(h * SS * 0.46)),
            rgba(ink) if on else rgba(colour), track=SS * 1.2)
    return downsample(big, w, h)


def dip_switch(on, w, h):
    """One slot of a red dip switch bank: a dark recess with a white slider (ON = slider down, as MoodRing draws it)."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    bw, bh = w * SS, h * SS
    d.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=SS * 4, fill=rgba(DIP_RED_LO))
    d.rounded_rectangle([SS * 2, SS * 2, bw - SS * 2, bh - SS * 2], radius=SS * 3, fill=(112, 20, 22, 255))
    sh = int(bh * 0.46)
    y0 = bh - SS * 3 - sh if on else SS * 3
    d.rounded_rectangle([SS * 4, y0 + SS * 2, bw - SS * 4, y0 + sh + SS * 2], radius=SS * 3, fill=(60, 8, 10, 160))
    d.rounded_rectangle([SS * 4, y0, bw - SS * 4, y0 + sh], radius=SS * 3, fill=(248, 246, 244, 255))
    for k in range(3):
        yy = y0 + sh * (0.35 + 0.15 * k)
        d.line([(SS * 8, yy), (bw - SS * 8, yy)], fill=(200, 196, 196, 255), width=SS)
    return downsample(big, w, h)


# ------------------------------------------------------------------------------------------------------------------
# Confetti and letter tiles
# ------------------------------------------------------------------------------------------------------------------
def shape_points(kind, cx, cy, r, rot):
    """Outline of one confetti / tile shape, as a polygon (or None for a circle)."""
    a0 = math.radians(rot)
    if kind == "square":
        return [(cx + r * 1.25 * math.cos(a0 + math.pi / 4 + k * math.pi / 2), cy + r * 1.25 * math.sin(a0 + math.pi / 4 + k * math.pi / 2))
                for k in range(4)]
    if kind == "octagon":
        return [(cx + r * 1.08 * math.cos(a0 + math.pi / 8 + k * math.pi / 4), cy + r * 1.08 * math.sin(a0 + math.pi / 8 + k * math.pi / 4))
                for k in range(8)]
    if kind == "flower":     # scalloped: 8 lobes
        pts = []
        for k in range(96):
            a = a0 + 2 * math.pi * k / 96
            rr = r * (1.0 + 0.13 * math.cos(8 * (a - a0)))
            pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
        return pts
    if kind == "star":       # four-point sparkle with concave sides
        pts = []
        for k in range(64):
            a = a0 + 2 * math.pi * k / 64
            t = abs(math.cos(2 * (a - a0)))
            rr = r * (0.42 + 0.78 * t ** 3)
            pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
        return pts
    if kind == "pill":
        return None
    return None


def draw_shape(d, kind, cx, cy, r, rot, fill, outline=None, width=1):
    pts = shape_points(kind, cx, cy, r, rot)
    if kind == "circle" or pts is None and kind != "pill":
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=fill, outline=outline, width=width)
    elif kind == "pill":     # a capsule, drawn as a fat line
        a = math.radians(rot)
        dx, dy = math.cos(a) * r * 0.7, math.sin(a) * r * 0.7
        d.line([(cx - dx, cy - dy), (cx + dx, cy + dy)], fill=fill, width=int(r * 1.3))
        for sx in (-1, 1):
            d.ellipse([cx + sx * dx - r * 0.65, cy + sx * dy - r * 0.65, cx + sx * dx + r * 0.65, cy + sx * dy + r * 0.65], fill=fill)
    else:
        d.polygon(pts, fill=fill, outline=outline)


def tile_image(letter, kind, size, rot, S2=4):
    """One cream letter tile (RGBA, size x size with room for the rotation), with a soft shadow."""
    big = size * S2
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    r = big * 0.33
    c = big / 2
    draw_shape(ImageDraw.Draw(sh), kind, c + S2 * 1.5, c + S2 * 2.5, r, rot, (8, 30, 18, 120))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(S2 * 1.6)))
    d = ImageDraw.Draw(im)
    draw_shape(d, kind, c, c, r, rot, rgba(TILE))
    fnt = font(FONT_SEMI, int(r * 1.32))
    t = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    tracked(ImageDraw.Draw(t), (c, c + S2 * 0.5), letter, fnt, rgba(TILE_INK), track=0)
    im = Image.alpha_composite(im, t.rotate(-rot * 0.35 if kind != "square" else -rot, resample=Image.BICUBIC, center=(c, c)))
    return downsample(im, size, size)


TILE_KINDS = ["square", "flower", "circle", "octagon", "square", "flower", "square", "circle", "octagon", "square"]


# ------------------------------------------------------------------------------------------------------------------
# Backgrounds
# ------------------------------------------------------------------------------------------------------------------
def enclosure(im, x0, y0, w, h, top, bot, outline, radius=30):
    """Rounded enclosure with a soft drop shadow and an edge highlight."""
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x0 + 3, y0 + 6, x0 + w + 3, y0 + h + 6], radius=radius, fill=(0, 0, 0, 140))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(7)))
    body = linear(w, h, top, bot, 90).convert("RGBA")
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)
    im.paste(body, (x0, y0), m)
    d = bdraw(im)
    d.rounded_rectangle([x0, y0, x0 + w - 1, y0 + h - 1], radius=radius, outline=rgba(outline, 210), width=2)
    d.rounded_rectangle([x0 + 3, y0 + 3, x0 + w - 4, y0 + h - 4], radius=radius - 3, outline=(255, 255, 255, 46), width=1)
    return m


def draw_pedal_tab():
    return CH.background()


# --- DIPS ---------------------------------------------------------------------------------------------------------
DIP_W, DIP_H, DIP_PITCH = 50, 104, 60
DIP_Y = 262
# the pedal's top edge, left to right: CONTROL (CC 61-68), then CUSTOMIZE (CC 71-78)
DIP_BANKS = [
    ("CONTROL", ["Ramp L Time", "Ramp L Mod", "Ramp Blend", "Ramp R Mod", "Ramp R Time", "Bounce", "Sweep", "Polarity"],
     ["L TIME", "L MODIFY", "BLEND", "R MODIFY", "R TIME", "BOUNCE", "SWEEP", "POLARITY"]),
    ("CUSTOMIZE", ["Miso", "Spread", "Latch", "L Swap", "R Swap", "Unsync", "Trails", "Bank"],
     ["MISO", "SPREAD", "LATCH", "L SWAP", "R SWAP", "UNSYNC", "TRAILS", "BANK"]),
]
BLOCK_W = 8 * DIP_PITCH + 22
BLOCK_X = [(W - 2 * BLOCK_W - 56) // 2, (W - 2 * BLOCK_W - 56) // 2 + BLOCK_W + 56]


def dip_x(bank, k):
    return BLOCK_X[bank] + 11 + k * DIP_PITCH + (DIP_PITCH - DIP_W) // 2


DIP_NOTES = [
    ("L TIME ... R TIME", "Knobs that ramp or follow EXPRESSION (speed on the MIDI page)"),
    ("BOUNCE", "On: keeps sweeping back and forth.  Off: one ramp when a channel engages"),
    ("SWEEP", "B: the knob sets the top of the range.  T: the knob sets the bottom"),
    ("POLARITY", "Ramp / expression direction (F forward, R reverse)"),
    ("SAVED", "Every dip is saved with the project and in each preset slot"),
    None, None,
    ("MISO", "Mono in, stereo out"),
    ("SPREAD", "Stereo modes; the hidden SPREAD toggle picks L, both or R"),
    ("LATCH", "Pedal only: here the HOLD buttons always latch"),
    ("L SWAP / R SWAP", "Left plays modes 4-5-6 / right plays modes 1-2-3"),
    ("UNSYNC", "TIME knobs run free instead of following the tempo"),
    ("TRAILS", "Echoes and reverbs ring out when a channel is switched off"),
    ("BANK", "The preset toggle recalls a second pair of slots (four in all)"),
]


def side_knob(im, cx, top, w, h, stripe):
    """A knob seen from the side, standing on its nut: knurled black cylinder with a painted stripe (DIPS tab)."""
    big = Image.new("RGBA", (w * SS, (h + 20) * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    bw, bh = w * SS, h * SS
    body = linear(bw, bh, (64, 66, 72), (12, 12, 14), 0).convert("RGBA")
    shade = linear(bw, bh, (30, 30, 34), (90, 92, 98), 0).convert("RGBA")
    m = Image.new("L", (bw, bh), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, bw - 1, bh - 1], radius=SS * 10, fill=255)
    big.paste(Image.blend(body, shade, 0.35), (0, 0), m)
    d = ImageDraw.Draw(big)
    for k in range(0, bw, SS * 3):        # knurling
        d.line([(k, SS * 6), (k + SS * 6, bh - SS * 4)], fill=(0, 0, 0, 90), width=SS)
        d.line([(k + SS * 6, SS * 6), (k, bh - SS * 4)], fill=(120, 120, 126, 40), width=SS)
    d.rectangle([bw / 2 - SS * 4, SS * 4, bw / 2 + SS * 4, bh - SS * 6], fill=rgba(stripe))
    d.rectangle([bw / 2 - SS * 4, SS * 4, bw / 2 - SS * 2, bh - SS * 6], fill=rgba(mix(stripe, (255, 255, 255), 0.4)))
    # the nut and washer
    d.rounded_rectangle([bw * 0.12, bh - SS * 2, bw * 0.88, bh + SS * 10], radius=SS * 3, fill=(150, 150, 156, 255),
                        outline=(70, 70, 76, 255), width=SS)
    d.rectangle([bw * 0.04, bh + SS * 10, bw * 0.96, bh + SS * 16], fill=(120, 120, 128, 255))
    im.alpha_composite(downsample(big, w, h + 20), (int(cx - w / 2), top))


def draw_dips_tab():
    im = Image.new("RGBA", (W, HT), (0, 0, 0, 255))
    im.alpha_composite(linear(W, HT, BG_TOP, BG_BOT, 90).convert("RGBA"))
    # the three knobs standing above the enclosure's top edge, as in a side view of the pedal
    for k, col in enumerate((LBL_R, LBL_C, LBL_L)):     # seen from the back: R on the left
        side_knob(im, W // 2 + (k - 1) * 230, 4, 104, 66, col)
    enclosure(im, 40, 92, W - 80, HT - 100, mix(BODY_HI, (255, 255, 255), 0.04), BODY_LO, EDGE, radius=22)
    d = bdraw(im)
    tracked(d, (W / 2, 120), "DIP SWITCHES", font(FONT_SEMI, 22), rgba(LBL_C), track=4)
    tracked(d, (W / 2, 142), "THE PEDAL'S TOP EDGE", font(FONT_MED, 13), rgba(PRINT_DK), track=2.4)
    lab = font(FONT_SEMI, 17)
    for b, (bank, _, legends) in enumerate(DIP_BANKS):
        bx = BLOCK_X[b]
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle([bx + 4, DIP_Y - 18 + 8, bx + BLOCK_W + 4, DIP_Y + DIP_H + 40 + 8], radius=8, fill=(0, 20, 8, 130))
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(6)))
        body = linear(BLOCK_W, DIP_H + 58, DIP_RED_HI, DIP_RED, 90).convert("RGBA")
        m = Image.new("L", body.size, 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, body.size[0] - 1, body.size[1] - 1], radius=8, fill=255)
        im.paste(body, (bx, DIP_Y - 18), m)
        d = bdraw(im)
        d.rounded_rectangle([bx, DIP_Y - 18, bx + BLOCK_W - 1, DIP_Y + DIP_H + 39], radius=8, outline=rgba(DIP_RED_LO), width=2)
        for k in range(8):
            x = dip_x(b, k)
            tracked(d, (x + DIP_W / 2, DIP_Y - 8), str(k + 1), font(FONT_SEMI, 14), (255, 225, 220, 230), track=0)
            t = rotated_text(legends[k], lab, rgba(LBL_R), track=1.4)
            im.alpha_composite(t, (int(x + DIP_W / 2 - t.width / 2), DIP_Y - 26 - t.height))
        tracked(d, (bx + BLOCK_W - 26, DIP_Y + DIP_H + 22), "ON", font(FONT_SEMI, 13), (255, 225, 220, 220), track=3)
        tracked(d, (bx + 34, DIP_Y + DIP_H + 22), "1730", font(FONT_SEMI, 11), (255, 210, 200, 150), track=1)
        yy = DIP_Y + DIP_H + 58
        d.line([(bx + 10, yy), (bx + BLOCK_W - 10, yy)], fill=rgba(LBL_R, 220), width=2)
        tracked(d, (bx + BLOCK_W / 2, yy + 18), bank, font(FONT_SEMI, 18), rgba(LBL_R), track=4)
        marks = {"CONTROL": ((6, "B / T"), (7, "F / R")), "CUSTOMIZE": ()}[bank]
        for k, txt in marks:
            tracked(d, (dip_x(b, k) + DIP_W / 2, DIP_Y + DIP_H + 44), txt, font(FONT_SEMI, 12), rgba(LBL_C), track=1)
    for side_x in (BLOCK_X[0] - 30, BLOCK_X[1] + BLOCK_W + 30):
        tracked(d, (side_x, DIP_Y + 18), "OFF", font(FONT_SEMI, 15), rgba(LBL_R), track=1.5)
        tracked(d, (side_x, DIP_Y + DIP_H - 18), "ON", font(FONT_SEMI, 15), rgba(LBL_R), track=1.5)
    nf, bf = font(FONT_MED, 14), font(FONT_SEMI, 14)
    y0 = DIP_Y + DIP_H + 90
    for i, note in enumerate(DIP_NOTES):
        if note is None:
            continue
        k, txt = note
        col, row = i // 7, i % 7
        x = 64 + col * 590
        y = y0 + row * 20
        d.text((x, y), k, font=bf, fill=rgba(LBL_C))
        d.text((x + 132, y), txt, font=nf, fill=rgba(mix(LBL_C, PRINT_DK, 0.15), 235))
    return im


# --- MIDI ---------------------------------------------------------------------------------------------------------
MIDI_ROW_Y = 150
MIDI_X = [106, 286, 466, 646]
MIDI_KNOB = 84
MIDI_PARAMS = ["Expression", "Ramp Speed", "Tempo", "MIDI Ch"]
CC_ROWS = [("14", "L TIME"), ("15", "MIX"), ("16", "R TIME"), ("17", "L MODIFY"), ("18", "BLEND"), ("19", "R MODIFY"),
           ("20", "RAMP SPEED"), ("21", "L MODE 1/2/3"), ("22", "ROUTING"), ("23", "R MODE 4/5/6"), ("24", "L ALT"),
           ("25", "SPILL"), ("26", "R ALT"), ("27", "L EQ"), ("28", "GLUE"), ("29", "R EQ"), ("30", "WET VOL"),
           ("32", "SPREAD L/B/R"), ("33", "RES TYPE"), ("51", "CLOCK"), ("52", "RAMPING"), ("57", "DRY KILL"),
           ("61-68", "CONTROL dips"), ("71-78", "CUSTOMIZE dips"), ("100", "EXPRESSION"), ("102/103", "R / L switch"),
           ("105/106", "L / R hold"), ("CH", "2 by default")]


def draw_midi_tab():
    im = Image.new("RGBA", (W, HT), (0, 0, 0, 255))
    im.alpha_composite(linear(W, HT, BG_TOP, BG_BOT, 90).convert("RGBA"))
    enclosure(im, 10, 6, 740, HT - 12, BODY_HI, BODY_LO, EDGE)
    enclosure(im, 768, 6, 502, HT - 12, HID_BG_TOP, HID_BG_BOT, HID_LINE)
    d = bdraw(im)
    tracked(d, (380, 30), "MIDI  &  RAMP  &  CLOCK", font(FONT_SEMI, 22), rgba(LBL_C), track=4)
    lab = font(FONT_SEMI, 18)
    for x, n in zip(MIDI_X, ("EXPRESSION", "RAMP SPEED", "TEMPO", "MIDI CH")):
        tracked(d, (x, MIDI_ROW_Y + MIDI_KNOB // 2 + 12), n, lab, rgba(LBL_C), track=1.5)
    d.rounded_rectangle([24, 92, 736, 268], radius=22, outline=rgba(PRINT_DK, 170), width=2)
    cap = font(FONT_SEMI, 16)
    for (x, y, t) in ((136, 300, "RAMPING"), (406, 300, "CLOCK"), (626, 300, "EXPRESSION"), (136, 398, "SAVE PRESET SLOT")):
        tracked(d, (x, y), t, cap, rgba(LBL_R), track=2)
    # a few tiles and confetti for the corner
    rnd = random.Random(4)
    for i, ch in enumerate("MIDI"):
        t = tile_image(ch, TILE_KINDS[i * 3 % len(TILE_KINDS)], 40, rnd.uniform(-9, 9))
        im.alpha_composite(t, (470 + i * 30, 412 + (i % 2) * 6))
    d = bdraw(im)
    for _ in range(22):
        x, y = rnd.uniform(410, 720), rnd.uniform(380, 520)
        if 450 < x < 610 and 400 < y < 470:
            continue
        draw_shape(d, rnd.choice(("square", "circle", "flower", "star", "pill")), x, y, rnd.uniform(4, 8), rnd.uniform(0, 90),
                   rgba(rnd.choice(CONFETTI), 200))
    tiny = font(FONT_MED, 13)
    notes = ["Ramping moves the knobs picked by the CONTROL dips; Stop holds the ramp where it is.",
             "Exp On: EXPRESSION moves those knobs instead (no CONTROL dips: it moves MIX).",
             "Clock Host follows the MPC's tempo; Free uses TEMPO. Save stores the sound in the L / R slot."]
    for i, t in enumerate(notes):
        d.text((26, 548 + i * 20), t, font=tiny, fill=rgba(LBL_C))
    tracked(d, (1019, 30), "PEDAL CC MAP", font(FONT_SEMI, 20), rgba(HID_TEXT), track=3)
    tracked(d, (1019, 50), "THE PEDAL'S MIDI CCs  -  TOGGLES: SEND 1 / 2 / 3", font(FONT_MED, 12), rgba(HID_LINE, 200), track=1.5)
    cf, nf = font(FONT_SEMI, 14), font(FONT_MED, 14)
    for i, (c, n) in enumerate(CC_ROWS):
        col, row = i // 14, i % 14
        x = 786 + col * 244
        y = 72 + row * 38
        d.rounded_rectangle([x, y, x + 62, y + 26], radius=6, fill=rgba(HID_LINE, 40))
        tracked(d, (x + 31, y + 13), c, cf, rgba(HID_TEXT), track=0.4)
        d.text((x + 70, y + 4), n, font=nf, fill=rgba(HID_TEXT, 230))
    return im


# ------------------------------------------------------------------------------------------------------------------
# Layout table: every live control, shared by TUI.json and the previews
# ------------------------------------------------------------------------------------------------------------------
def face_widgets():
    """PEDAL / HIDDEN tabs (same screen), in FLAT page positions: tools/face3d.py builds the 3D scene from this table and
    skin.place() moves every control to where it landed on the baked page."""
    F, wg = face3d, []

    def knob(p, x, y, style, size=F.KNOB, win=F.WIN_DY):
        wg.append(dict(kind="knob", param=p, cx=x, cy=y, wy=y + win, size=size, style=style, ww=F.WIN_W, wh=F.WIN_H))

    def toggle(p, x, y, n, s=1.0):
        wg.append(dict(kind="lever", param=p, cx=x, cy=y, pos=(-1, 0, 1) if n == 3 else (-1, 1), s=s, frames=n))

    def legends(p, x, y, texts, widths, fg, hi, tag, size=18, gap=2, h=25, track=1.2):
        """The printed choices under a toggle, side by side round x (touch one to select it; drag the lever too)."""
        x0 = x - (sum(widths) + gap * (len(texts) - 1)) / 2
        for k, (t, w) in enumerate(zip(texts, widths)):
            wg.append(dict(kind="legend", param=p, idx=k, n=len(texts), x=int(round(x0)), y=int(round(y - h / 2)), w=w, h=h, img="lg_%s_%d" % (tag, k), text=t, fg=fg, hi=hi, size=size, track=track))
            x0 += w + gap

    face_knobs = (("L Time", "L Modify"), ("Mix", "Blend"), ("R Time", "R Modify"))
    hid_knobs = (("L Alt", "L EQ"), ("Spill", "Glue"), ("R Alt", "R EQ"))
    for col in range(3):
        for r, ky in enumerate((F.K1Y, F.K2Y)):
            knob(face_knobs[col][r], cx_of(FACE_X, col), ky, ("coal_l", "coal_c", "coal_r")[col])
            knob(hid_knobs[col][r], cx_of(HID_X, col), ky + F.HDROP, "coal_c", F.HKNOB, F.WIN_DY - F.HDROP)
    for col, (p, texts, lw, size) in enumerate((("L Mode", ("1", "2", "3"), 34, 21), ("Routing", ("L>R", "L+R", "L<R"), 54, 18),
                                                ("R Mode", ("4", "5", "6"), 34, 21))):
        toggle(p, cx_of(FACE_X, col), F.TOG_Y, 3)
        legends(p, cx_of(FACE_X, col), F.FLEG_Y, texts, [lw] * 3, F.INK[col], F.BADGE, "f%d" % col, size)
    # preset toggle (small) with L / LIVE / R; its LED is the centre LED: lit on a preset, dark on LIVE
    mid = cx_of(FACE_X, 1)
    toggle("Preset", mid, F.PRE_Y, 3, .75)
    wg.append(dict(kind="led", param="Preset", cx=mid, cy=F.LED_Y, r=F.LED_R, colors=[LED_C], strip="led_c.png", frames=3))
    for k, (t, x, y, w) in enumerate((("L", mid - 48, F.PRE_Y, 32), ("LIVE", mid, F.LIVE_Y, 54), ("R", mid + 48, F.PRE_Y, 32))):
        wg.append(dict(kind="legend", param="Preset", idx=k, n=3, x=x - w // 2, y=y - 12, w=w, h=23, img="lg_preset_%d" % k, text=t, fg=F.INK_C, hi=F.BADGE, size=18))
    for col, p, strip, c in ((0, "L On", "led_l.png", LED_L), (2, "R On", "led_r.png", LED_R)):
        wg.append(dict(kind="led", param=p, cx=cx_of(FACE_X, col), cy=F.LED_Y, r=F.LED_R, colors=[c], strip=strip, frames=2))
        wg.append(dict(kind="stomp", param=p, cx=cx_of(FACE_X, col), cy=F.FS_Y, size=F.FS))
    c0, c1, c2 = (cx_of(HID_X, c) for c in range(3))
    toggle("Dry Kill", c0, F.TOG_Y, 2)
    legends("Dry Kill", c0, F.LEG_Y, ("OFF", "KILL"), (56, 56), F.HLINE, F.HID_HI, "dk", gap=6)
    toggle("Spread To", c1, F.TOG_Y, 3)
    legends("Spread To", c1, F.LEG_Y, ("L", "BOTH", "R"), (40, 58, 40), F.HLINE, F.HID_HI, "sp", gap=6)
    toggle("Res Type", c2, F.TOG_Y, 3)
    legends("Res Type", c2 - 5, F.LEG_Y, ("HYBRID", "CLEAN", "CLIPPED"), (57, 53, 64), F.HLINE, F.HID_HI, "rt", 17, 5, track=0)
    for p, x, side, lit in (("L Hold", c0, "L", (170, 204, 116)), ("R Hold", c2, "R", (204, 210, 104))):
        t = "btn_%shold" % side.lower()
        wg.append(dict(kind="button", param=p, cx=x, cy=F.KEY_Y, size=F.KEY_D, lines=["HOLD", side], sizes=[19, 17], lit=lit, glow=.35,
                       ink=F.HLINE, ink_on=(10, 34, 24), on=t + "_on.png", off=t + "_off.png"))
    knob("Wet Vol", c1, F.WV_Y, "coal_c", F.SMALL, 73)
    return wg


def dips_widgets():
    wg = []
    for b, (_, params, _) in enumerate(DIP_BANKS):
        for k, p in enumerate(params):
            wg.append(dict(kind="dip", param=p, x=dip_x(b, k), y=DIP_Y, w=DIP_W, h=DIP_H))
    return wg


def midi_widgets():
    wg = []
    for x, p in zip(MIDI_X, MIDI_PARAMS):
        wg.append(dict(kind="knob", param=p, cx=x, cy=MIDI_ROW_Y, size=MIDI_KNOB, strip="knob_mid.png", pill=PILL_DY + 2, pw=104,
                       vcol=TILE, dark=False))
    for k, t in enumerate(("STOP", "RUN")):
        wg.append(dict(kind="pill", param="Ramping", idx=k, n=2, x=34 + k * 106, y=322, w=98, h=40, img="pill_ramping_%d" % k, text=t))
    for k, t in enumerate(("HOST", "FREE")):
        wg.append(dict(kind="pill", param="Clock", idx=k, n=2, x=304 + k * 106, y=322, w=98, h=40, img="pill_clock_%d" % k, text=t))
    wg.append(dict(kind="pill", param="Exp Active", idx=1, n=1, x=574, y=322, w=104, h=40, img="pill_exp", text="EXP ON"))
    wg.append(dict(kind="pill", param="Save Left", idx=1, n=1, x=34, y=420, w=98, h=44, img="pill_savel", text="SAVE L"))
    wg.append(dict(kind="pill", param="Save Right", idx=1, n=1, x=140, y=420, w=98, h=44, img="pill_saver", text="SAVE R"))
    return wg


# ------------------------------------------------------------------------------------------------------------------
# TUI
# ------------------------------------------------------------------------------------------------------------------
FONT_NAME = "Titillium Web"
TUI_BG = "ff0e1a16"


def label(kind, colour, height, just="horizontallyCentred verticallyCentred", style="SemiBold", text=None, handle="Data"):
    pairs = [("version", 1),
             ("textStyle", obj(("version", 1),
                               ("font", obj(("version", 1), ("name", FONT_NAME), ("style", style), ("height", float(height)))),
                               ("colour", colour), ("justification", just), ("case", "Original"))),
             ("type", kind), ("handleName", handle)]
    if text is not None:
        pairs.append(("text", text))
    return Obj(pairs)


def focus_child(w, h, accent=(255, 255, 255)):
    return entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "18ffffff"), ("outlineColour", argb(accent)),
                                       ("backgroundInset", 2.0), ("outlineThickness", 1.0)),
                 "0 0 %d %d" % (w, h), "No", "Show", "WhenFocussed")


def acts(overlay, qlink=True, double_click=True):
    a = []
    if qlink:
        a.append(action("Mouse Down", "Q-Link", "Data", ""))
    if double_click:
        a.append(action("Double Click", "Show Overlay", "Data", overlay))
    a.append(action("Enter Pressed", "Show Overlay", "Data", overlay))
    return a


def knob_cell_def(strip, size, vcol, pill_dy, pw):
    """Knob + value readout. The cell is the knob plus a strip below it (the printed name is in the background)."""
    w = max(size + 40, 150)
    h = size + pill_dy + VAL_H
    kx = (w - size) // 2
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(strip, 127), "%d 0 %d %d" % (kx, size, size), "No", "Show", "Always"),
                entry("value", "Label", label("Value", argb(vcol), 20.0), "%d %d %d %d" % ((w - pw) // 2, size + pill_dy - 1, pw, VAL_H),
                      "No", "Show", "Always")]
    return component_definition(acts("knob overlay"), children, "00000000"), w, h


cell_defs_size = {}


def cell_name(wd):
    return "knob_%s_%d_%d_%d" % (wd["strip"].split(".")[0], wd["size"], wd["pill"], wd["pw"]) + ("_dark" if wd["dark"] else "")


def build_tui(widgets_by_tab, cell_defs):
    defs = list(cell_defs.items())
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), TUI_BG)))
    defs.append(("menu overlay", overlay_component("MenuOverlay", menu_overlay_data(), TUI_BG)))

    def children_for(widgets):
        ch = []
        for wd in widgets:
            p = wd["param"]
            remap = [("Data", H(p))]
            k = wd["kind"]
            if skin.baked(wd):
                ch.append(skin.entry_for(wd, H, remap))
            elif k == "knob":
                name = cell_name(wd)
                cw, chh = cell_defs_size[name]
                ch.append(entry(p, name, obj(("version", 1), ("handleName", "Data")),
                                "%d %d %d %d" % (wd["cx"] - cw // 2, wd["cy"] - wd["size"] // 2, cw, chh), "Yes", "Hide", "Always", remap=remap))
            elif k in ("legend", "pill"):
                bid, n = (wd["idx"], wd["n"]) if wd["n"] > 1 else (1, 1)
                ch.append(entry("%s %d" % (p, wd["idx"]), "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", bid, n),
                                "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
            elif k == "dip":
                ch.append(entry(p, "Button", button_data("dip_on.png", "dip_off.png", 1, 1),
                                "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
        return ch

    tabs = []
    specs = [("PEDAL", 0, "bg_pedal.png", widgets_by_tab["face"], [skin.qrect(widgets_by_tab["face"], c, 13 if "Mix" in c else 6, ch=CH) for c in FACE_COLS]),   # 13: takes in the mark
             ("HIDDEN", 1, "bg_pedal.png", widgets_by_tab["face"], [skin.qrect(widgets_by_tab["face"], c, ch=CH) for c in HID_COLS]),
             ("DIPS", 2, "bg_dips.png", widgets_by_tab["dips"], [dip_qrect(g) for g in range(4)]),
             ("MIDI", 3, "bg_midi.png", widgets_by_tab["midi"], [midi_qrect()])]
    for name, fk, bg, widgets, rects in specs:
        tabs.append(obj(("version", 1), ("tabName", name), ("fnKeyIndex", fk), ("fnKeySubIndex", 0),
                        ("componentDefinition", component_definition([], children_for(widgets), TUI_BG, bg_image=bg)),
                        ("qlinkBoundsData", rects)))
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    defs.extend(bdefs.items())
    tabs.append(obj(("version", 1), ("tabName", "BENT"), ("fnKeyIndex", 4), ("fnKeySubIndex", 0),
                    ("componentDefinition", component_definition([], bchildren, TUI_BG, bg_image="bg_bent.png")),
                    ("qlinkBoundsData", brects)))
    replacements = []
    for n, ch in CHOICES.items():
        replacements.append(obj(("key", H(n)), ("value", list(ch))))
    for n in BOOLS:
        replacements.append(obj(("key", H(n)), ("value", ["Off", "On"])))
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in defs]))),
               ("replacementStrings", replacements),
               ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("tabs", tabs))
    return obj(("pageData", page))


FACE_COLS = [["L Time", "L Modify", "L Mode", "L On"], ["Mix", "Blend", "Routing", "Preset"], ["R Time", "R Modify", "R Mode", "R On"]]
HID_COLS = [["L Alt", "L EQ", "Dry Kill", "L Hold"], ["Spill", "Glue", "Spread To", "Wet Vol"], ["R Alt", "R EQ", "Res Type", "R Hold"]]


def dip_qrect(g):
    b, k0 = g // 2, (g % 2) * 4
    x0 = dip_x(b, k0) - 6
    x1 = dip_x(b, k0 + 3) + DIP_W + 6
    return "%d %d %d %d" % (x0, DIP_Y - 6, x1 - x0, DIP_H + 12)


def midi_qrect():
    return "%d %d %d %d" % (MIDI_X[0] - 82, MIDI_ROW_Y - 50, MIDI_X[3] - MIDI_X[0] + 164, 162)


def build_qlinks():
    def qmap(groups):
        m = {}
        for c, params in enumerate(groups):
            for r, p in enumerate(params):
                m[13 + c - 4 * r] = P[p]
        return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))

    def qmap_rows(rows):
        m = {}
        for r, params in enumerate(rows):
            for c, p in enumerate(params):
                m[13 + c - 4 * r] = P[p]
        return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))

    dips = [DIP_BANKS[0][1][0:4], DIP_BANKS[0][1][4:8], DIP_BANKS[1][1][0:4], DIP_BANKS[1][1][4:8]]
    entries = [obj(("Tab", 1), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap(FACE_COLS))),
               obj(("Tab", 2), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap(HID_COLS))),
               obj(("Tab", 3), ("SubTab", 1), ("Bank Direction", "RowTopDown"), ("Q-Links", qmap_rows(dips))),
               obj(("Tab", 4), ("SubTab", 1), ("Bank Direction", "RowTopDown"), ("Q-Links", qmap_rows([MIDI_PARAMS]))),
               obj(("Tab", 5), ("SubTab", 1), ("Bank Direction", "RowTopDown"),
                   ("Q-Links", qmap_rows(bent_board.qlink_rows(bent_spec.SPEC))))]
    prog = qmap_rows([["L Time", "L Modify", "R Time", "R Modify"], ["Mix", "Blend", "L Alt", "R Alt"],
                      ["Spill", "Glue", "L EQ", "R EQ"], ["L Mode", "Routing", "R Mode", "Wet Vol"]])
    return obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", obj(("version", 4), ("map", entries))),
               ("Program Mode Q-Links", prog))


# ------------------------------------------------------------------------------------------------------------------
# Previews
# ------------------------------------------------------------------------------------------------------------------
DEMO = {"Wet Vol": 64, "L Time": 64, "L Modify": 34, "L Mode": 0, "L On": 1, "Mix": 64, "Blend": 64, "Routing": 1,
        "Preset": 1, "R Time": 70, "R Modify": 36, "R Mode": 0, "R On": 1, "L Alt": 64, "Spill": 0, "R Alt": 40,
        "L EQ": 64, "Glue": 30, "R EQ": 50, "Dry Kill": 0, "Spread To": 1, "Res Type": 1, "L Hold": 0, "R Hold": 1,
        "Ramp L Mod": 1, "Bounce": 1, "Spread": 1, "Trails": 1, "Ramping": 1, "Expression": 0, "Exp Active": 0,
        "Ramp Speed": 64, "Clock": 0, "Tempo": 120, "MIDI Ch": 2}
KNOB_RANGE = {"MIDI Ch": (1, 16), "Tempo": (40, 240)}
DEMO_TEXT = {"Wet Vol": "+0.0 dB", "L Time": "Size 50%", "L Modify": "Bloom 6.7 s", "Mix": "50%", "Blend": "L50 R50",
             "R Time": "1/4", "R Modify": "Tape 42%", "L Alt": "Diffuse 50%", "Spill": "None", "R Alt": "Wear 31%",
             "L EQ": "Flat", "Glue": "24%", "R EQ": "Dark 21%", "Expression": "0", "Ramp Speed": "1.7 s",
             "Tempo": "120 BPM", "MIDI Ch": "2"}


def norm_of(p):
    v = DEMO.get(p, 0)
    if p in CHOICES:
        return v / max(1, len(CHOICES[p]) - 1)
    if p in STEPS:
        return v / (STEPS[p] - 1)
    if p in BOOLS:
        return float(v)
    lo, hi = KNOB_RANGE.get(p, (0, 127))
    return (v - lo) / (hi - lo)


def frame(img, k, frames):
    hh = img.height // frames
    return img.crop((0, k * hh, img.width, (k + 1) * hh))


def render_preview(bg, widgets, assets, qrect=None):
    im = bg.copy()
    d = bdraw(im)
    vf = font(FONT_SEMI, 17)
    for wd in widgets:
        p, k = wd["param"], wd["kind"]
        if skin.baked(wd):
            skin.preview(im, wd, assets, norm_of, DEMO_TEXT.get(p, str(DEMO.get(p, ""))), font(FONT_SEMI, 20), VALUE_COL)
        elif k == "knob":
            s = wd["size"]
            fi = int(round(norm_of(p) * 126))
            im.alpha_composite(frame(assets[wd["strip"]], fi, 127), (wd["cx"] - s // 2, wd["cy"] - s // 2))
            py_ = wd["cy"] - s // 2 + s + wd["pill"]
            tracked(d, (wd["cx"], py_ + VAL_H / 2), DEMO_TEXT.get(p, str(DEMO.get(p, ""))), vf, rgba(wd["vcol"]), track=0.5)
        elif k in ("legend", "pill"):
            if wd["n"] > 1:
                on = int(round(norm_of(p) * (wd["n"] - 1))) == wd["idx"]
            else:
                on = norm_of(p) >= 0.5
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (wd["x"], wd["y"]))
        elif k == "dip":
            im.alpha_composite(assets["dip_on.png" if DEMO.get(p, 0) else "dip_off.png"], (wd["x"], wd["y"]))
    if qrect:
        x, y, w, h = map(int, qrect.split())
        d.rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
    return im


# ------------------------------------------------------------------------------------------------------------------
def check_params(params_json):
    with open(params_json, encoding="utf-8") as f:
        params = json.load(f)["params"]
    names = [p["name"] for p in params]
    if names != PARAMS:
        for i, (a, b) in enumerate(zip(names, PARAMS)):
            if a != b:
                sys.exit('make_skin: parameter %d is "%s", the skin expects "%s"' % (i, a, b))
        sys.exit("make_skin: the plugin has %d parameters, the skin expects %d" % (len(names), len(PARAMS)))
    for p in params:
        if p["name"] in CHOICES and p.get("choices") and p["choices"] != CHOICES[p["name"]]:
            sys.exit("make_skin: choices of %s differ: %s" % (p["name"], p["choices"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params")
    ap.add_argument("out")
    ap.add_argument("--preview")
    ap.add_argument("--scene", help="only write the 3D scene for tools/stomp3d/bake.py into this folder")
    ap.add_argument("--marker-font", default="sedgwick", help="sedgwick (ships) or a path to a font for mock-ups only")
    a = ap.parse_args()
    if a.marker_font != "sedgwick":
        bent_board.set_marker_font("slopdogz", a.marker_font)
    check_params(a.params)
    if a.scene:
        face3d.build(face_widgets()).export(a.scene)
        return
    global CH
    CH = stomp3d.Chassis(CHASSIS)
    face = skin.place(CH, face_widgets())
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    save("knob_mid.png", knob_strip(MIDI_KNOB, LBL_R))
    line = dict(width=5.4, edge=(8, 10, 9, 210))
    skin.save_parts(CH, face, save, {"coal_l": dict(line, color=LBL_L), "coal_c": dict(line, color=LBL_C), "coal_r": dict(line, color=LBL_R)}, FONT_SEMI)
    # the preset LED is lit at both ends (L, R) and dark in the middle (LIVE)
    st, n, _ = CH.patch("led", "Preset")
    three = Image.new("RGBA", (st.width, st.height // n * 3), (0, 0, 0, 0))
    for k, f in enumerate((1, 0, 1)):
        three.paste(stomp3d.frame(st, f, n), (0, k * three.height // 3))
    save("led_c.png", three)
    # a HOLD key that is on says so
    for w in face:
        if w["kind"] == "button":
            save(w["on"], stomp3d.frame(CH.text_on_key(w["param"], ["HOLD", "ON"], FONT_SEMI, w["sizes"], w["ink"], w["ink_on"])[0], 1, 2))
    for wd in midi_widgets():
        if wd["kind"] == "pill":
            momentary = wd["param"] in ("Save Left", "Save Right")
            save(wd["img"] + "_on.png", pill_button(wd["text"], not momentary, wd["w"], wd["h"], BADGE, ink=LBL_R))
            save(wd["img"] + "_off.png", pill_button(wd["text"], False, wd["w"], wd["h"], BADGE))
    save("dip_on.png", dip_switch(True, DIP_W, DIP_H))
    save("dip_off.png", dip_switch(False, DIP_W, DIP_H))

    def pill_img(pw, rgba_):
        big = Image.new("RGBA", (pw * SS, VAL_H * SS), (0, 0, 0, 0))
        ImageDraw.Draw(big).rounded_rectangle([0, 0, pw * SS - 1, VAL_H * SS - 1], radius=VAL_H * SS // 2, fill=rgba_)
        return downsample(big, pw, VAL_H)

    bg_pedal = draw_pedal_tab()
    bg_dips, bg_midi = draw_dips_tab(), draw_midi_tab()
    # Value pills are printed into the backgrounds (an Image widget under the value label was not drawn on the MPC)
    for bg, widgets in ((bg_midi, midi_widgets()),):
        for wd in widgets:
            if wd["kind"] == "knob":
                pill = pill_img(wd["pw"], (255, 255, 255, 22) if wd["dark"] else (16, 52, 36, 120))
                bg.alpha_composite(pill, (wd["cx"] - wd["pw"] // 2, wd["cy"] - wd["size"] // 2 + wd["size"] + wd["pill"]))
    for n, im in (("bg_pedal.png", bg_pedal), ("bg_dips.png", bg_dips), ("bg_midi.png", bg_midi)):
        im.convert("RGB").save(os.path.join(a.out, n), optimize=True)

    # BENT page: the circuit-bent board (tools/bent_board.py + tools/bent_spec.py)
    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)

    cell_defs = {}
    for wd in midi_widgets():
        if wd["kind"] == "knob":
            name = cell_name(wd)
            if name not in cell_defs:
                cd, cw, chh = knob_cell_def(wd["strip"], wd["size"], wd["vcol"], wd["pill"], wd["pw"])
                cell_defs[name] = cd
                cell_defs_size[name] = (cw, chh)
    cell_defs.update(skin.defs(face, VALUE_COL))
    tui = build_tui({"face": face, "dips": dips_widgets(), "midi": midi_widgets()}, cell_defs)
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(tui) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        for name, bg, wg, qr in (("PEDAL (clean)", bg_pedal, face, None), ("PEDAL", bg_pedal, face, skin.qrect(face, FACE_COLS[0], ch=CH)),
                                 ("HIDDEN", bg_pedal, face, skin.qrect(face, HID_COLS[1], ch=CH)),
                                 ("DIPS", bg_dips, dips_widgets(), dip_qrect(0)),
                                 ("MIDI", bg_midi, midi_widgets(), midi_qrect())):
            render_preview(bg, wg, assets, qr).convert("RGB").save(os.path.join(a.preview, "%s - %s.png" % (PRODUCT, name)))
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "%s - BENT.png" % PRODUCT))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
