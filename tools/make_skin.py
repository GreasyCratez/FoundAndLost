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

# Geometry: two enclosures side by side, three 204 px strips each (MoodRing's)
FACE_X, HID_X, PANEL_W, STRIP = 10, 658, 612, 204
K1Y, K2Y = 62, 216            # knob centres
KNOB = 88                     # 88 px: one frame (88*88*4 bytes) fits the PNG zlib window, so the strip compresses
NAME_DY, ALIAS_DY, PILL_DY = 12, 28, 38   # printed name / alias centres, value pill top, below the knob's bottom edge
VAL_H = 22
TOG_Y = 360
LEG_Y = TOG_Y + 36
TILE_Y1, TILE_Y2 = 456, 488   # the FOUND / &LOST tile rows
LED_Y = 522
LED = 30
FS_Y = 580
FS = 78
PRE_Y = 584                   # preset toggle
HID_BTN_Y = 548               # HOLD buttons (hidden panel)
WV_Y = 486                    # WET VOL knob (hidden, bottom centre)


def cx_of(panel_x, col):
    return panel_x + STRIP // 2 + STRIP * col


COL_INK = (LBL_L, LBL_C, LBL_R)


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


def chrome(big, r, cx, cy, light=(245, 245, 248), dark=(120, 118, 124)):
    layer = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    g = linear(big, big, light, dark, 60)
    layer.paste(g, (0, 0), circle_mask(big, r, cx, cy))
    return layer


def hex_points(cx, cy, r, rot=0.0):
    return [(cx + r * math.cos(math.radians(60 * k + rot)), cy + r * math.sin(math.radians(60 * k + rot))) for k in range(6)]


def toggle_strip(size, positions):
    """Mini bat toggle seen from above. positions: list of lever directions per frame: -1 left, 0 centre, 1 right."""
    big = size * SS
    c = big / 2
    base = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).polygon(hex_points(c + SS * 2, c + SS * 4, big * 0.34, 30), fill=(4, 18, 10, 120))
    base = Image.alpha_composite(base, sh.filter(ImageFilter.GaussianBlur(SS * 3)))
    nut = linear(big, big, (232, 232, 236), (122, 120, 128), 50)
    m = Image.new("L", (big, big), 0)
    ImageDraw.Draw(m).polygon(hex_points(c, c, big * 0.34, 30), fill=255)
    base.paste(nut, (0, 0), m)
    d = ImageDraw.Draw(base)
    d.polygon(hex_points(c, c, big * 0.34, 30), outline=(90, 88, 96, 255), width=SS)
    base = Image.alpha_composite(base, chrome(big, big * 0.21, c, c, (210, 210, 216), (90, 88, 96)))
    d = ImageDraw.Draw(base)
    d.ellipse([c - big * 0.13, c - big * 0.13, c + big * 0.13, c + big * 0.13], fill=(40, 36, 44, 255))
    strip = Image.new("RGBA", (size, size * len(positions)), (0, 0, 0, 0))
    for fi, pos in enumerate(positions):
        im = base.copy()
        dd = ImageDraw.Draw(im)
        tip = (c + pos * big * 0.30, c)
        if pos:
            for k in range(14, 0, -1):
                t = k / 14
                w_ = big * (0.075 + 0.04 * (1 - t))
                px_ = c + (tip[0] - c) * t
                col = mix((250, 250, 252), (130, 128, 136), 0.25 + 0.5 * (1 - t))
                dd.ellipse([px_ - w_, c - w_, px_ + w_, c + w_], fill=rgba(col))
            dd.ellipse([tip[0] - big * 0.10, tip[1] - big * 0.10, tip[0] + big * 0.10, tip[1] + big * 0.10], fill=(236, 236, 240, 255),
                       outline=(110, 108, 116, 255), width=SS)
            dd.ellipse([tip[0] - big * 0.05, tip[1] - big * 0.07, tip[0] + big * 0.02, tip[1] - big * 0.01], fill=(255, 255, 255, 200))
        else:
            im = Image.alpha_composite(im, chrome(big, big * 0.12, c, c, (255, 255, 255), (130, 128, 136)))
            dd = ImageDraw.Draw(im)
            dd.ellipse([c - big * 0.12, c - big * 0.12, c + big * 0.12, c + big * 0.12], outline=(100, 98, 106, 255), width=SS)
            dd.ellipse([c - big * 0.06, c - big * 0.08, c + big * 0.01, c - big * 0.02], fill=(255, 255, 255, 220))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def stomp(size, pressed=False):
    """3PDT footswitch from above: dark hex nut, chrome ring, domed chrome cap."""
    big = size * SS
    c = big / 2
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([big * 0.04, big * 0.08, big * 0.98, big * 1.0], fill=(4, 18, 10, 150))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(big * 0.03)))
    d = ImageDraw.Draw(im)
    d.polygon(hex_points(c, c, big * 0.48, 0), fill=(150, 150, 156, 255), outline=(80, 80, 86, 255))
    im = Image.alpha_composite(im, chrome(big, big * 0.40, c, c, (238, 238, 242), (96, 94, 102)))
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.40, c - big * 0.40, c + big * 0.40, c + big * 0.40], outline=(70, 68, 76, 255), width=SS)
    capr = big * (0.28 if not pressed else 0.265)
    im = Image.alpha_composite(im, chrome(big, capr, c, c + (SS * 2 if pressed else 0), (252, 252, 254), (140, 138, 146)))
    d = ImageDraw.Draw(im)
    for k, a in enumerate((0.23, 0.17)):
        d.ellipse([c - big * a, c - big * a, c + big * a, c + big * a], outline=(150, 148, 156, 160 - 40 * k), width=SS)
    d.ellipse([c - big * 0.15, c - big * 0.20, c - big * 0.02, c - big * 0.10], fill=(255, 255, 255, 170))
    return downsample(im, size, size)


def led_strip(size, colours):
    """LED: chrome bezel and a lens per frame (None = dark)."""
    big = size * SS
    c = big / 2
    strip = Image.new("RGBA", (size, size * len(colours)), (0, 0, 0, 0))
    for fi, col in enumerate(colours):
        im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        if col:
            glow = Image.new("RGBA", (big, big), (0, 0, 0, 0))
            ImageDraw.Draw(glow).ellipse([c - big * 0.48, c - big * 0.48, c + big * 0.48, c + big * 0.48], fill=rgba(col, 160))
            im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(big * 0.10)))
        im = Image.alpha_composite(im, chrome(big, big * 0.30, c, c, (240, 240, 244), (90, 88, 96)))
        d = ImageDraw.Draw(im)
        d.ellipse([c - big * 0.30, c - big * 0.30, c + big * 0.30, c + big * 0.30], outline=(50, 50, 56, 255), width=SS)
        lens = col if col else (34, 40, 38)
        d.ellipse([c - big * 0.18, c - big * 0.18, c + big * 0.18, c + big * 0.18], fill=rgba(lens))
        if col:
            d.ellipse([c - big * 0.10, c - big * 0.10, c + big * 0.10, c + big * 0.10], fill=rgba(mix(col, (255, 255, 255), 0.6)))
        d.ellipse([c - big * 0.11, c - big * 0.14, c - big * 0.02, c - big * 0.07], fill=(255, 255, 255, 150))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def label_button(text, on, w, h, colours, size=15):
    """A printed legend that lights up when its position is selected (touch to select)."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    fg, hi_bg = colours
    d = ImageDraw.Draw(big)
    if on:
        d.rounded_rectangle([SS, SS, w * SS - SS, h * SS - SS], radius=min(w, h) * SS // 2 - SS, fill=rgba(hi_bg, 240))
    tracked(d, (w * SS / 2, h * SS / 2), text, font(FONT_SEMI, size * SS), rgba(fg), track=1.2 * SS)
    return downsample(big, w, h)


def round_button(size, label, on, colour, ring=HID_LINE, off_fill=(12, 46, 38), off_text=None, sub=None):
    """Hidden-panel buttons (HOLD)."""
    big = size * SS
    c = big / 2
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    if on:
        glow = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse([big * 0.02, big * 0.02, big * 0.98, big * 0.98], fill=rgba(colour, 150))
        im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(big * 0.06)))
    d = ImageDraw.Draw(im)
    d.ellipse([big * 0.08, big * 0.08, big * 0.92, big * 0.92], fill=rgba(colour) if on else rgba(off_fill),
              outline=rgba(ring), width=int(SS * 2.5))
    fnt = font(FONT_SEMI, int(big * 0.20))
    ink = (14, 40, 30, 255) if on else rgba(off_text or ring)
    tracked(d, (c, c - (big * 0.06 if sub else 0)), label, fnt, ink, track=SS)
    if sub:
        tracked(d, (c, c + big * 0.15), sub, font(FONT_SEMI, int(big * 0.12)), ink, track=SS * 0.6)
    return downsample(im, size, size)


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


TILE_ROWS = [("FOUND", TILE_Y1, -16), ("&LOST", TILE_Y2, 14)]
TILE_KINDS = ["square", "flower", "circle", "octagon", "square", "flower", "square", "circle", "octagon", "square"]
TILE_PITCH, TILE_SIZE = 33, 46


def face_art(w, h):
    """Confetti (face-local x, screen y), RGBA w x h: lime and greens, densest around the tiles, kept off the controls."""
    S2 = 2
    big = Image.new("RGBA", (w * S2, h * S2), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    rnd = random.Random(23)
    cxs = [STRIP // 2 + STRIP * k for k in range(3)]
    keep_out = []
    for cx in cxs:
        keep_out += [(cx - 40, TOG_Y - 40, cx + 40, TOG_Y + 40),              # toggles
                     (cx - 22, LED_Y - 22, cx + 22, LED_Y + 22),              # LEDs
                     (cx - 48, FS_Y - 48, cx + 48, h)]                        # footswitches / preset toggle
    keep_out += [(cxs[0] - 70, LEG_Y - 4, cxs[0] + 70, LEG_Y + 26), (cxs[2] - 70, LEG_Y - 4, cxs[2] + 70, LEG_Y + 26),
                 (cxs[1] - 100, LEG_Y - 4, cxs[1] + 100, LEG_Y + 42),
                 (cxs[1] - 60, PRE_Y - 50, cxs[1] + 60, h), (cxs[0] - 80, FS_Y - 50, cxs[0] - 30, FS_Y - 20),
                 (cxs[2] + 30, FS_Y - 50, cxs[2] + 80, FS_Y - 20)]
    tx0 = w / 2 - 2.5 * TILE_PITCH - 22
    keep_out += [(tx0 - 10, TILE_Y1 - 22, tx0 + 5 * TILE_PITCH + 60, TILE_Y2 + 22)]

    def free(x, y, r):
        for (a, b, c_, e) in keep_out:
            if a - r < x < c_ + r and b - r < y < e + r:
                return False
        return True

    placed = 0
    tries = 0
    while placed < 60 and tries < 6000:
        tries += 1
        # a cloud: dense around the tiles, thinning out upwards and to the sides
        x = rnd.gauss(w / 2, w * 0.17)
        y = rnd.gauss((TILE_Y1 + TILE_Y2) / 2 + 10, 62)
        if not (16 < x < w - 16 and TOG_Y - 30 < y < h - 14):
            continue
        r = rnd.choice((5, 6, 7, 8, 9, 10, 11, 12))
        if not free(x, y, r + 3):
            continue
        kind = rnd.choice(("square", "square", "square", "circle", "flower", "star", "octagon", "pill"))
        col = rnd.choice(CONFETTI)
        a = rnd.randint(150, 235)
        draw_shape(d, kind, x * S2, y * S2, r * S2, rnd.uniform(0, 90), rgba(col, a))
        keep_out.append((x - r * 0.8, y - r * 0.8, x + r * 0.8, y + r * 0.8))
        placed += 1
    return downsample(big, w, h)


def draw_tiles(im, x0):
    """FOUND / &LOST in tiles, centred on the face (the pedal's LOST+ / FOUND, turned round)."""
    rnd = random.Random(7)
    k = 0
    for word, y, dx in TILE_ROWS:
        n = len(word)
        start = x0 + PANEL_W / 2 - (n - 1) * TILE_PITCH / 2 + dx
        for i, ch in enumerate(word):
            kind = "flower" if ch == "&" else TILE_KINDS[k % len(TILE_KINDS)]
            rot = rnd.uniform(-9, 9)
            t = tile_image(ch, kind, TILE_SIZE, rot)
            cx, cy = start + i * TILE_PITCH, y + rnd.uniform(-2.5, 2.5)
            im.alpha_composite(t, (int(cx - TILE_SIZE / 2), int(cy - TILE_SIZE / 2)))
            k += 1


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


def ab_arc(d, cx, cy, r, col, lab):
    """MODIFY's A - B scale: an arc round the knob, A (left half) and B (right half) split at noon."""
    box = [cx - r, cy - r, cx + r, cy + r]
    d.arc(box, 126, 262, fill=rgba(col, 235), width=4)
    d.arc(box, 278, 414, fill=rgba(col, 235), width=4)
    for a, t in ((126, "A"), (414, "B")):
        ax = cx + math.cos(math.radians(a)) * (r + 2)
        ay = cy + math.sin(math.radians(a)) * (r + 2)
        tracked(d, (ax + (-12 if t == "A" else 12), ay + 4), t, lab, rgba(col), track=0)
    d.line([(cx, cy - r - 7), (cx, cy - r + 3)], fill=rgba(col, 200), width=2)     # the noon notch (the dead zone)


def draw_face(im):
    x0, y0, w, h = FACE_X, 6, PANEL_W, HT - 12
    m = enclosure(im, x0, y0, w, h, BODY_HI, BODY_LO, EDGE)
    art = face_art(w, HT)
    layer = Image.new("RGBA", im.size, (0, 0, 0, 0))
    layer.paste(art, (x0, 0))
    full_m = Image.new("L", im.size, 0)
    full_m.paste(m, (x0, y0))
    from PIL import ImageChops
    layer.putalpha(ImageChops.multiply(layer.getchannel("A"), full_m))
    im.alpha_composite(layer)
    draw_tiles(im, x0)
    d = bdraw(im)
    # the red dip switch banks peeking over the top edge
    for xx in (x0 + 196, x0 + 310):
        d.rounded_rectangle([xx, y0 - 4, xx + 104, y0 + 4], radius=3, fill=rgba(DIP_RED))
    lab = font(FONT_SEMI, 22)
    small = font(FONT_SEMI, 13)
    ab = font(FONT_SEMI, 14)
    names = ((("TIME", "ALT"), ("MODIFY", "EQ")), (("MIX", "SPILL"), ("BLEND", "GLUE")), (("TIME", "ALT"), ("MODIFY", "EQ")))
    for col, rows in enumerate(names):
        cx = cx_of(FACE_X, col)
        for (name, alias), ky in zip(rows, (K1Y, K2Y)):
            tracked(d, (cx, ky + KNOB // 2 + NAME_DY), name, lab, rgba(COL_INK[col]), track=2)
            tracked(d, (cx, ky + KNOB // 2 + ALIAS_DY), alias, small, rgba(PRINT_DK), track=1.6)
        if col != 1:
            ab_arc(d, cx, K2Y - 2, KNOB // 2 + 9, (ARC_L, None, ARC_R)[col], ab)
    # toggle captions: the SPREAD hint under the routing legends (the hidden SPREAD toggle lives there)
    tracked(d, (cx_of(FACE_X, 1), LEG_Y + 34), "SPREAD", small, rgba(PRINT_DK), track=1.6)
    # L / R badges beside the footswitches
    for col, t in ((0, "L"), (2, "R")):
        bx = cx_of(FACE_X, col) + (-60 if col == 0 else 60)
        by = FS_Y - 40
        d.ellipse([bx - 13, by - 13, bx + 13, by + 13], fill=rgba(BADGE))
        tracked(d, (bx, by), t, font(FONT_SEMI, 17), rgba(COL_INK[col]), track=0)


def draw_hidden(im, active):
    x0, y0, w, h = HID_X, 6, PANEL_W, HT - 12
    enclosure(im, x0, y0, w, h, HID_BG_TOP, HID_BG_BOT, HID_LINE)
    title = rotated_text("HIDDEN OPTIONS", font(FONT_SEMI, 19), rgba(HID_TEXT if active else HID_LINE), track=4)
    im.alpha_composite(title, ((FACE_X + PANEL_W + HID_X) // 2 - title.width // 2, HT // 2 - title.height // 2))
    d = bdraw(im)
    for col in (1, 2):
        xx = HID_X + STRIP * col
        for yy in range(24, HT - 20, 9):
            d.ellipse([xx - 1, yy, xx + 1, yy + 2], fill=rgba(HID_LINE, 60))
    # a scatter of faint confetti in the corners, so the panel belongs to the pedal
    rnd = random.Random(31)
    for _ in range(16):
        x = rnd.choice((rnd.uniform(HID_X + 16, HID_X + 50), rnd.uniform(HID_X + PANEL_W - 50, HID_X + PANEL_W - 16)))
        y = rnd.uniform(20, HT - 24)
        if TOG_Y - 50 < y < TOG_Y + 80:
            continue
        draw_shape(d, rnd.choice(("square", "circle", "flower", "star")), x, y, rnd.uniform(3, 6), rnd.uniform(0, 90),
                   rgba(rnd.choice(CONFETTI), 70))
    lab = font(FONT_SEMI, 20)
    names = (("L ALT", "L EQ"), ("SPILL", "GLUE"), ("R ALT", "R EQ"))
    under = (("L TIME", "L MODIFY"), ("MIX", "BLEND"), ("R TIME", "R MODIFY"))
    tiny = font(FONT_MED, 12)
    for col in range(3):
        cx = cx_of(HID_X, col)
        for ky, n, u in zip((K1Y, K2Y), names[col], under[col]):
            tracked(d, (cx, ky + KNOB // 2 + NAME_DY), n, lab, rgba(HID_TEXT), track=1.5)
            tracked(d, (cx, ky + KNOB // 2 + ALIAS_DY), "UNDER " + u, tiny, rgba(HID_LINE, 150), track=1.2)
    c0, c1, c2 = cx_of(HID_X, 0), cx_of(HID_X, 1), cx_of(HID_X, 2)
    # EQ: thin <- flat -> dark
    for cx in (c0, c2):
        tracked(d, (cx - 62, K2Y + 40), "DARK", tiny, rgba(HID_LINE), track=1.5)
        tracked(d, (cx + 62, K2Y + 40), "THIN", tiny, rgba(HID_LINE), track=1.5)
    # SPILL: none -> unity; GLUE: off -> squash -> grit
    tracked(d, (c1 - 60, K1Y + 40), "NONE", tiny, rgba(HID_LINE), track=1.5)
    tracked(d, (c1 + 60, K1Y + 40), "UNITY", tiny, rgba(HID_LINE), track=1.5)
    tracked(d, (c1 - 60, K2Y + 40), "OFF", tiny, rgba(HID_LINE), track=1.5)
    tracked(d, (c1 + 60, K2Y + 40), "GRIT", tiny, rgba(HID_LINE), track=1.5)
    # toggle row captions
    cap = font(FONT_SEMI, 15)
    for cx, t in ((c0, "DRY KILL"), (c1, "SPREAD"), (c2, "RES TYPE")):
        tracked(d, (cx, LEG_Y + 36), t, cap, rgba(HID_LINE), track=2)
    # bottom row: the HOLD switches and the WET VOLUME
    for cx, t, s in ((c0, "L HOLD", "1 FREEZE  2 FREEZE  3 PAUSE"), (c2, "R HOLD", "4 INFINITE  5 INF / FRZ  6 RND / STOP")):
        tracked(d, (cx, HID_BTN_Y - 52), t, cap, rgba(HID_LINE), track=2)
        tracked(d, (cx, HID_BTN_Y + 50), s, font(FONT_MED, 11), rgba(HID_LINE, 170), track=0.8)
    tracked(d, (c1, WV_Y + 35 + NAME_DY), "WET VOL", font(FONT_SEMI, 17), rgba(HID_TEXT), track=1.5)


def draw_pedal_tab(active_hidden):
    im = Image.new("RGBA", (W, HT), BG_BOT + (255,))
    im.alpha_composite(linear(W, HT, BG_TOP, BG_BOT, 90).convert("RGBA"))
    draw_face(im)
    draw_hidden(im, active_hidden)
    return im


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
TOG = 66


def legends_for(wg, p, cx, texts, fg, hi, tag, leg_w, y=LEG_Y, size=13, h=24):
    n = len(texts)
    for k, t in enumerate(texts):
        wg.append(dict(kind="legend", param=p, idx=k, n=n, x=int(cx - leg_w * n / 2 + k * leg_w), y=y, w=leg_w, h=h,
                       img="lg_%s_%d" % (tag, k), text=t, fg=fg, hi=hi, size=size))


def face_widgets():
    """PEDAL / HIDDEN tabs (same screen)."""
    wg = []
    face_knobs = (("L Time", "L Modify"), ("Mix", "Blend"), ("R Time", "R Modify"))
    hid_knobs = (("L Alt", "L EQ"), ("Spill", "Glue"), ("R Alt", "R EQ"))
    strips = ("knob_l.png", "knob_c.png", "knob_r.png")
    for col in range(3):
        for r, ky in enumerate((K1Y, K2Y)):
            p = face_knobs[col][r]
            wg.append(dict(kind="knob", param=p, cx=cx_of(FACE_X, col), cy=ky, size=KNOB, strip=strips[col],
                           pill=PILL_DY, pw=112, vcol=TILE, dark=False))
            wg.append(dict(kind="knob", param=hid_knobs[col][r], cx=cx_of(HID_X, col), cy=ky, size=KNOB, strip="knob_c.png",
                           pill=PILL_DY, pw=112, vcol=HID_TEXT, dark=True))
    # the three toggles, each with its printed legends below (touch a legend to select it; drag the lever too)
    for col, (p, legends, lw) in enumerate((("L Mode", ("1", "2", "3"), 36), ("Routing", ("L>R", "L+R", "L<R"), 56),
                                             ("R Mode", ("4", "5", "6"), 36))):
        cx = cx_of(FACE_X, col)
        wg.append(dict(kind="lever", param=p, cx=cx, cy=TOG_Y, strip="tog3_lcr.png", frames=3))
        legends_for(wg, p, cx, legends, COL_INK[col], BADGE, "f%d" % col, lw, size=16 if col != 1 else 14)
    # preset toggle (small) with L / LIVE / R; its LED is the centre LED
    mid = cx_of(FACE_X, 1)
    wg.append(dict(kind="lever", param="Preset", cx=mid, cy=PRE_Y, strip="tog3_small.png", frames=3, size=48))
    for k, (t, x, y, w_) in enumerate((("L", mid - 62, PRE_Y - 12, 34), ("LIVE", mid - 26, LED_Y + 17, 52), ("R", mid + 28, PRE_Y - 12, 34))):
        wg.append(dict(kind="legend", param="Preset", idx=k, n=3, x=x, y=y, w=w_, h=22, img="lg_preset_%d" % k, text=t,
                       fg=LBL_C, hi=BADGE, size=14))
    wg.append(dict(kind="led", param="Preset", cx=mid, cy=LED_Y, size=LED, strip="led_c.png", frames=3))
    # footswitches + LEDs (the skin draws the LEDs straight from the footswitch parameters)
    for col, p, strip in ((0, "L On", "led_l.png"), (2, "R On", "led_r.png")):
        cx = cx_of(FACE_X, col)
        wg.append(dict(kind="led", param=p, cx=cx, cy=LED_Y, size=LED, strip=strip, frames=2))
        wg.append(dict(kind="stomp", param=p, cx=cx, cy=FS_Y, size=FS))
    # hidden toggle row
    c0, c1, c2 = cx_of(HID_X, 0), cx_of(HID_X, 1), cx_of(HID_X, 2)
    wg.append(dict(kind="lever", param="Dry Kill", cx=c0, cy=TOG_Y, strip="tog2_lr.png", frames=2))
    legends_for(wg, "Dry Kill", c0, ("OFF", "KILL"), HID_LINE, HID_HI, "dk", 60)
    wg.append(dict(kind="lever", param="Spread To", cx=c1, cy=TOG_Y, strip="tog3_lcr.png", frames=3))
    legends_for(wg, "Spread To", c1, ("L", "BOTH", "R"), HID_LINE, HID_HI, "sp", 56)
    wg.append(dict(kind="lever", param="Res Type", cx=c2, cy=TOG_Y, strip="tog3_lcr.png", frames=3))
    legends_for(wg, "Res Type", c2, ("HYBRID", "CLEAN", "CLIPPED"), HID_LINE, HID_HI, "rt", 62, size=12)
    # hidden bottom row
    wg.append(dict(kind="button", param="L Hold", cx=c0, cy=HID_BTN_Y, size=80, on="btn_lhold_on.png", off="btn_lhold_off.png"))
    wg.append(dict(kind="button", param="R Hold", cx=c2, cy=HID_BTN_Y, size=80, on="btn_rhold_on.png", off="btn_rhold_off.png"))
    wg.append(dict(kind="knob", param="Wet Vol", cx=c1, cy=WV_Y, size=70, strip="knob_small.png", pill=34, pw=104,
                   vcol=HID_TEXT, dark=True))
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


def lever_def(strip, size, frames):
    children = [focus_child(size, size),
                entry("lever", "Knob", knob_filmstrip_data(strip, frames, drag="Horizontal"), "0 0 %d %d" % (size, size),
                      "No", "Show", "Always")]
    return component_definition(acts("menu overlay"), children, "00000000")


cell_defs_size = {}


def cell_name(wd):
    return "knob_%s_%d_%d_%d" % (wd["strip"].split(".")[0], wd["size"], wd["pill"], wd["pw"]) + ("_dark" if wd["dark"] else "")


def lever_name(wd):
    return "lever_%s_%d" % (wd["strip"].split(".")[0], wd.get("size", TOG))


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
            if k == "knob":
                name = cell_name(wd)
                cw, chh = cell_defs_size[name]
                ch.append(entry(p, name, obj(("version", 1), ("handleName", "Data")),
                                "%d %d %d %d" % (wd["cx"] - cw // 2, wd["cy"] - wd["size"] // 2, cw, chh), "Yes", "Hide", "Always", remap=remap))
            elif k == "lever":
                size = wd.get("size", TOG)
                ch.append(entry(p + " lever", lever_name(wd), obj(("version", 1), ("handleName", "Data")),
                                "%d %d %d %d" % (wd["cx"] - size // 2, wd["cy"] - size // 2, size, size), "Yes", "Hide", "Always", remap=remap))
            elif k in ("legend", "pill"):
                bid, n = (wd["idx"], wd["n"]) if wd["n"] > 1 else (1, 1)
                ch.append(entry("%s %d" % (p, wd["idx"]), "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", bid, n),
                                "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
            elif k in ("stomp", "button"):
                s = wd["size"]
                on, off = (("stomp_on.png", "stomp_off.png") if k == "stomp" else (wd["on"], wd["off"]))
                ch.append(entry(p, "Button", button_data(on, off, 1, 1),
                                "%d %d %d %d" % (wd["cx"] - s // 2, wd["cy"] - s // 2, s, s), "No", "Hide", "Always", remap=remap))
            elif k == "led":
                s = wd["size"]
                strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["strip"]),
                            ("numFrames", wd["frames"]), ("handleName", "Data"))
                ch.append(entry(p + " led", "Image", strip, "%d %d %d %d" % (wd["cx"] - s // 2, wd["cy"] - s // 2, s, s), "No", "Hide", "Always",
                                remap=remap))
            elif k == "dip":
                ch.append(entry(p, "Button", button_data("dip_on.png", "dip_off.png", 1, 1),
                                "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
        return ch

    tabs = []
    specs = [("PEDAL", 0, "bg_pedal.png", widgets_by_tab["face"], [face_qrect(FACE_X, c) for c in range(3)]),
             ("HIDDEN", 1, "bg_hidden.png", widgets_by_tab["face"], [hidden_qrect(c) for c in range(3)]),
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


def face_qrect(panel_x, col):
    return column_qrect(panel_x, col, 6)


def widget_box(wd):
    k = wd["kind"]
    if k == "knob":
        cw = max(wd["size"] + 40, 150)
        return wd["cx"] - cw // 2, wd["cy"] - wd["size"] // 2, cw, wd["size"] + wd["pill"] + VAL_H
    if k in ("lever", "stomp", "button", "led"):
        s = wd.get("size", TOG)
        return wd["cx"] - s // 2, wd["cy"] - s // 2, s, s
    return wd["x"], wd["y"], wd["w"], wd["h"]


def column_qrect(panel_x, col, gap):
    """One strip's controls (a Q-Link bank), with the same gap on every side."""
    x0, x1 = panel_x + STRIP * col, panel_x + STRIP * (col + 1)
    boxes = [widget_box(wd) for wd in face_widgets() if x0 <= (wd.get("cx", wd.get("x", 0) + wd.get("w", 0) // 2)) < x1]
    l = min(b[0] for b in boxes) - gap
    t = min(b[1] for b in boxes) - gap
    r = max(b[0] + b[2] for b in boxes) + gap
    btm = max(b[1] + b[3] for b in boxes) + gap
    return "%d %d %d %d" % (l, t, r - l, btm - t)


def hidden_qrect(col):
    return column_qrect(HID_X, col, 8)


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

    face = [["L Time", "L Modify", "L Mode", "L On"], ["Mix", "Blend", "Routing", "Preset"], ["R Time", "R Modify", "R Mode", "R On"]]
    hidden = [["L Alt", "L EQ", "Dry Kill", "L Hold"], ["Spill", "Glue", "Spread To", "Wet Vol"],
              ["R Alt", "R EQ", "Res Type", "R Hold"]]
    dips = [DIP_BANKS[0][1][0:4], DIP_BANKS[0][1][4:8], DIP_BANKS[1][1][0:4], DIP_BANKS[1][1][4:8]]
    entries = [obj(("Tab", 1), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap(face))),
               obj(("Tab", 2), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap(hidden))),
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
        if k == "knob":
            s = wd["size"]
            fi = int(round(norm_of(p) * 126))
            im.alpha_composite(frame(assets[wd["strip"]], fi, 127), (wd["cx"] - s // 2, wd["cy"] - s // 2))
            py_ = wd["cy"] - s // 2 + s + wd["pill"]
            tracked(d, (wd["cx"], py_ + VAL_H / 2), DEMO_TEXT.get(p, str(DEMO.get(p, ""))), vf, rgba(wd["vcol"]), track=0.5)
        elif k == "lever":
            s = wd.get("size", TOG)
            n = wd["frames"]
            fi = int(round(norm_of(p) * (n - 1)))
            im.alpha_composite(frame(assets[wd["strip"]], fi, n), (wd["cx"] - s // 2, wd["cy"] - s // 2))
        elif k in ("legend", "pill"):
            if wd["n"] > 1:
                on = int(round(norm_of(p) * (wd["n"] - 1))) == wd["idx"]
            else:
                on = norm_of(p) >= 0.5
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (wd["x"], wd["y"]))
        elif k in ("stomp", "button"):
            s = wd["size"]
            on = norm_of(p) >= 0.5
            img = assets["stomp_on.png" if on else "stomp_off.png"] if k == "stomp" else assets[wd["on"] if on else wd["off"]]
            im.alpha_composite(img, (wd["cx"] - s // 2, wd["cy"] - s // 2))
        elif k == "led":
            s = wd["size"]
            fi = int(round(norm_of(p) * (wd["frames"] - 1)))
            im.alpha_composite(frame(assets[wd["strip"]], fi, wd["frames"]), (wd["cx"] - s // 2, wd["cy"] - s // 2))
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
    ap.add_argument("--marker-font", default="sedgwick", help="sedgwick (ships) or a path to a font for mock-ups only")
    a = ap.parse_args()
    if a.marker_font != "sedgwick":
        bent_board.set_marker_font("slopdogz", a.marker_font)
    check_params(a.params)
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    save("knob_l.png", knob_strip(KNOB, LBL_L))
    save("knob_c.png", knob_strip(KNOB, LBL_C))
    save("knob_r.png", knob_strip(KNOB, LBL_R))
    save("knob_small.png", knob_strip(70, LBL_C))
    save("knob_mid.png", knob_strip(MIDI_KNOB, LBL_R))
    save("tog3_lcr.png", toggle_strip(TOG, [-1, 0, 1]))
    save("tog2_lr.png", toggle_strip(TOG, [-1, 1]))
    save("tog3_small.png", toggle_strip(48, [-1, 0, 1]))
    save("stomp_off.png", stomp(FS))
    save("stomp_on.png", stomp(FS, pressed=True))
    save("led_l.png", led_strip(LED, [None, LED_L]))
    save("led_r.png", led_strip(LED, [None, LED_R]))
    save("led_c.png", led_strip(LED, [LED_C, None, LED_C]))
    for wd in face_widgets():
        if wd["kind"] == "legend":
            for on in (0, 1):
                fg = (255, 255, 255) if on else wd["fg"]
                save(wd["img"] + ("_on.png" if on else "_off.png"),
                     label_button(wd["text"], on, wd["w"], wd["h"], (fg, wd["hi"]), wd.get("size", 15)))
    save("btn_lhold_on.png", round_button(80, "HOLD", True, LBL_L, sub="ON"))
    save("btn_lhold_off.png", round_button(80, "HOLD", False, LBL_L, sub="L"))
    save("btn_rhold_on.png", round_button(80, "HOLD", True, LBL_R, sub="ON"))
    save("btn_rhold_off.png", round_button(80, "HOLD", False, LBL_R, sub="R"))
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

    bg_pedal, bg_hidden = draw_pedal_tab(False), draw_pedal_tab(True)
    bg_dips, bg_midi = draw_dips_tab(), draw_midi_tab()
    # Value pills are printed into the backgrounds (an Image widget under the value label was not drawn on the MPC)
    for bg, widgets in ((bg_pedal, face_widgets()), (bg_hidden, face_widgets()), (bg_midi, midi_widgets())):
        for wd in widgets:
            if wd["kind"] == "knob":
                pill = pill_img(wd["pw"], (255, 255, 255, 22) if wd["dark"] else (16, 52, 36, 120))
                bg.alpha_composite(pill, (wd["cx"] - wd["pw"] // 2, wd["cy"] - wd["size"] // 2 + wd["size"] + wd["pill"]))
    for n, im in (("bg_pedal.png", bg_pedal), ("bg_hidden.png", bg_hidden), ("bg_dips.png", bg_dips), ("bg_midi.png", bg_midi)):
        im.convert("RGB").save(os.path.join(a.out, n), optimize=True)

    # BENT page: the circuit-bent board (tools/bent_board.py + tools/bent_spec.py)
    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)

    cell_defs = {}
    for wd in face_widgets() + midi_widgets():
        if wd["kind"] == "knob":
            name = cell_name(wd)
            if name not in cell_defs:
                cd, cw, chh = knob_cell_def(wd["strip"], wd["size"], wd["vcol"], wd["pill"], wd["pw"])
                cell_defs[name] = cd
                cell_defs_size[name] = (cw, chh)
        if wd["kind"] == "lever":
            cell_defs[lever_name(wd)] = lever_def(wd["strip"], wd.get("size", TOG), wd["frames"])
    tui = build_tui({"face": face_widgets(), "dips": dips_widgets(), "midi": midi_widgets()}, cell_defs)
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(tui) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        for name, bg, wg, qr in (("PEDAL", bg_pedal, face_widgets(), face_qrect(FACE_X, 0)),
                                 ("HIDDEN", bg_hidden, face_widgets(), hidden_qrect(1)),
                                 ("DIPS", bg_dips, dips_widgets(), dip_qrect(0)),
                                 ("MIDI", bg_midi, midi_widgets(), midi_qrect())):
            render_preview(bg, wg, assets, qr).convert("RGB").save(os.path.join(a.preview, "%s - %s.png" % (PRODUCT, name)))
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "%s - BENT.png" % PRODUCT))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
