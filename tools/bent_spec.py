"""bent_spec.py - Found & Lost's BENT page: the pedal's DSP board after a circuit bender got to it (drawn by
tools/bent_board.py, the family's shared board; this file only says what is on Found & Lost's board).

The board is the two-channel DSP: the DSP chip U1 on its crystal Y1, the delay / reverb SRAM U2 kept alive by a coin
cell BT1, the stereo codec U3, the output buffer U4, and the two mode toggles S1 / S2 soldered to the board. The bends:
  XTAL       a pot hot-glued across the crystal            -> the wet is sample-and-held at a slowed, jittery clock
  ADDR SLIP  a bodge wire on the SRAM's address lines      -> the read jumps and loops a short slice a few times
  LOST       a cold joint on the output buffer             -> whole blocks of the wet drop out
  FOUND      the SRAM's coin cell never let go             -> ghosts of the last 8 seconds come back, half / double / backwards
  MODE HOP   an alligator lead shorting the toggle pins    -> the channels hop between their modes and A / B
  X-TALK     a bodge wire between the codec's L and R      -> each channel bleeds into the other's input
  BITS       the word size: 24 (stock) / 12 / 8
  BEND       the toggle that switches all of it in (down = the stock pedal)
Sage solder mask (the pedal's own green), a lost key with a luggage tag hidden in the copper (lost, then found), REV GC-13.

The sage mask and the key are registered here, not in bent_board.py, so that file stays identical in every plugin
(MoodRing's copy is the master).
"""

import math

import bent_board as bb

# ---- Found & Lost's own mask and mascot (sage + key, REV GC-13), added to the shared board's tables at import
bb.MASKS.setdefault("sage", dict(sub=(12, 36, 26), pour=(40, 92, 62), hi=(54, 114, 78), hi2=(84, 146, 102),
                                 hatch=(74, 138, 94), panel=(6, 24, 16), line=(214, 234, 200),
                                 dim=(184, 212, 176), edge=(2, 18, 10), bevel=(60, 122, 84)))

_mascot_mask = bb.mascot_mask


def _key_mask(kind, x, y, s=1.0):
    """An old key on a ring with a luggage tag: lost, then found (Found & Lost's mascot)."""
    if kind != "key":
        return _mascot_mask(kind, x, y, s)
    from PIL import Image, ImageDraw
    m = Image.new("L", (bb.W * bb.K, bb.H * bb.K), 0)
    d = ImageDraw.Draw(m)
    extras, dots = [], []

    def T(px, py):
        return (x + px * s, y + py * s)

    def ell(cx, cy, rx, ry, fill=255):
        ax, ay = T(cx, cy)
        bb._ell(d, ax, ay, rx * s, ry * s, fill)

    def poly(points, fill=255):
        d.polygon(bb.pts([T(*q) for q in points]), fill=fill)

    def rrect(x0, y0, x1, y1, r, fill=255):
        (ax, ay), (bx, by) = T(x0, y0), T(x1, y1)
        d.rounded_rectangle([bb.P(ax), bb.P(ay), bb.P(bx), bb.P(by)], radius=bb.P(r * s), fill=fill)

    ell(56, 60, 44, 44); ell(56, 60, 24, 24, 0)                              # the bow
    for k in range(6):                                                       # a scalloped edge on the bow
        a = math.radians(k * 60 + 30)
        ell(56 + math.cos(a) * 40, 60 + math.sin(a) * 40, 9, 9)
    ell(56, 60, 24, 24, 0)
    rrect(96, 52, 250, 68, 6)                                                # the shaft
    rrect(206, 66, 218, 96, 2); rrect(226, 66, 238, 88, 2); rrect(242, 66, 250, 100, 2)   # the bit (teeth)
    ell(120, 60, 8, 12)                                                      # collar
    # the luggage tag, hanging off the bow on a string
    poly([(20, 130), (48, 112), (118, 112), (118, 176), (48, 176)])
    ell(38, 144, 6, 6, 0)                                                    # the tag's eyelet
    extras.append((bb.bezier(T(38, 144), T(10, 120), T(14, 96), T(30, 88), 24), 2.0))    # the string
    for k in range(3):                                                       # writing on the tag (lost & found)
        extras.append(([T(62, 128 + k * 14), T(108 - k * 10, 128 + k * 14)], 1.4))
    return m, extras, dots


bb.mascot_mask = _key_mask

Y1 = (112, 252)     # DSP crystal
XP = (200, 214)     # the XTAL pot
U1 = (300, 330)     # DSP
U2 = (476, 238)     # SRAM
U4 = (812, 236)     # output buffer
BT = (1078, 236)    # coin cell
U3 = (452, 432)     # codec
S1, S2 = (104, 430), (176, 430)   # the two mode toggles


def coin_cell(d, x, y, r=30):
    """A CR2032 in its holder: the SRAM's backup battery."""
    d.rounded_rectangle([bb.P(x - r - 8), bb.P(y - r + 4), bb.P(x + r + 8), bb.P(y + r - 4)], radius=bb.P(6),
                        fill=(24, 24, 26), outline=(70, 70, 74), width=bb.PW(1))
    d.ellipse([bb.P(x - r), bb.P(y - r), bb.P(x + r), bb.P(y + r)], fill=(176, 178, 184), outline=(92, 94, 100), width=bb.PW(1.5))
    d.ellipse([bb.P(x - r * 0.82), bb.P(y - r * 0.82), bb.P(x + r * 0.82), bb.P(y + r * 0.82)], outline=(140, 142, 148), width=bb.PW(1))
    d.arc([bb.P(x - r + 4), bb.P(y - r + 4), bb.P(x + r - 4), bb.P(y + r - 4)], 200, 290, fill=(232, 234, 240), width=bb.PW(2))
    f = bb.sys_font("arialbd.ttf", 11)
    d.text((bb.P(x), bb.P(y - 6)), "+ CR2032", font=f, fill=(60, 62, 68), anchor="mm")
    d.text((bb.P(x), bb.P(y + 8)), "3V", font=f, fill=(60, 62, 68), anchor="mm")


def parts(d, lyr):
    _ = lyr
    # the crystal and the XTAL pot hot-glued across it
    bb.crystal(d, Y1[0], Y1[1], "24.576")
    bb.silk_text(d, (Y1[0] - 12, Y1[1] - 34), "Y1", 13)
    bb.ceramic(d, Y1[0] - 44, Y1[1] + 30, 9, "22p")
    bb.ceramic(d, Y1[0] + 40, Y1[1] + 30, 9, "22p")
    bb.pot(d, XP[0], XP[1], 24, "XTAL")
    # U1 the DSP
    bb.dip(d, U1[0], U1[1], 20, 184, 60, ["FL-DSP 2CH", "LEFT | RIGHT"], print_size=14)
    bb.silk_text(d, (U1[0] - 112, U1[1] - 6), "U1", 14)
    bb.electrolytic(d, 150, 334, 14, "C1 100u")
    # U2 the SRAM and its coin cell
    bb.dip(d, U2[0], U2[1], 28, 190, 46, ["SRAM 256K", "A0 .. A14"], print_size=13)
    bb.silk_text(d, (U2[0] - 116, U2[1] - 6), "U2", 14)
    coin_cell(d, BT[0], BT[1])
    bb.silk_text(d, (BT[0] - 12, BT[1] + 40), "BT1", 13)
    bb.glass_diode(d, 980, 236, (196, 110, 60), (30, 30, 30))
    # U4 the output buffer, with its cold joint
    bb.dip(d, U4[0], U4[1], 8, 86, 40, ["OUT", "BUF"], print_size=13)
    bb.silk_text(d, (U4[0] - 64, U4[1] - 6), "U4", 14)
    bb.film_box(d, 900, 222, 44, 20, "1u")
    bb.resistor(d, 680, 740, 214)
    bb.silk_text(d, (700, 190), "R7", 13)
    # U3 the codec
    bb.dip(d, U3[0], U3[1], 16, 150, 44, ["CODEC", "L  |  R"], print_size=13)
    bb.silk_text(d, (U3[0] - 96, U3[1] - 6), "U3", 14)
    # the two mode toggles soldered to the board (the pedal's 1-2-3 and 4-5-6)
    bb.silk_text(d, (S1[0] - 18, S1[1] + 22), "S1 1-2-3", 12)
    bb.silk_text(d, (S2[0] - 10, S2[1] + 22), "S2 4-5-6", 12)
    bb.led(d, 640, 440, 8, (190, 214, 70))
    bb.silk_text(d, (626, 456), "D2", 12)


def on_tape(d, lyr):
    _ = lyr
    # BITS: the word size written on masking tape above the switch
    f = bb.sys_font("ariblk.ttf", 13)
    for x, label in ((717, "24"), (801, "12"), (885, "8")):
        d.rounded_rectangle([bb.P(x - 26), bb.P(434), bb.P(x + 26), bb.P(458)], radius=bb.P(4), fill=(30, 30, 32),
                            outline=(92, 92, 96), width=bb.PW(1))
        for k in range({"24": 4, "12": 2, "8": 1}[label]):
            d.rectangle([bb.P(x - 21 + k * 5), bb.P(440), bb.P(x - 18 + k * 5), bb.P(452)], fill=(190, 214, 70))
        d.text((bb.P(x + 13), bb.P(446)), label, font=f, fill=(238, 236, 230), anchor="mm")


PRODUCT = "Found & Lost"
TABS = ["PEDAL", "HIDDEN", "DIPS", "MIDI", "BENT"]
ACTIVE = 4
DEMO = {"Xtal": (0.3, "1/2.4"), "Addr Slip": (0.45, "45%"), "Lost": (0.2, "20%"), "Found": (0.7, "70%"),
        "Mode Hop": (0.0, "Off"), "X-Talk": (0.35, "35%"), "Bits": (1, ""), "Bend": (1, "")}

SPEC = dict(
    mask="sage",
    title="FOUND & LOST",
    rev="REV GC-13",
    mascot=("key", 968, 290, 0.62),
    seed=9,
    top=[
        dict(kind="knob", param="Xtal", name="Xtal", to=(XP[0], 190), pad_dx=XP[0] - 23),
        dict(kind="knob", param="Addr Slip", name="Addr Slip", to=(U2[0], 214), pad_dx=U2[0] - 343),
        dict(kind="knob", param="Lost", name="Lost", to=(U4[0], 216), pad_dx=U4[0] - 663),
        dict(kind="knob", param="Found", name="Found", to=(BT[0], 206), pad_dx=BT[0] - 983),
    ],
    bottom=[
        dict(kind="knob", param="Mode Hop", name="Mode Hop", to=(140, 446), pad_dx=140 - 23),
        dict(kind="knob", param="X-Talk", name="X-Talk", to=(U3[0], 454), pad_dx=U3[0] - 343),
        dict(kind="seg", param="Bits", name="Bits", options=["24", "12", "8"]),
        dict(kind="toggle", param="Bend", name="BEND"),
    ],
    traces=[
        [(Y1[0] + 30, Y1[1]), (180, 252), (200, 272), (200, 300), (208, 308)],            # crystal -> DSP clock
        [(U1[0] + 92, 316), (340, 316), (380, 276), (380, 262)],                           # DSP <-> SRAM data
        [(U1[0] + 92, 336), (420, 336), (440, 316), (560, 316), (580, 296), (580, 262)],
        [(U2[0] + 96, 238), (640, 238), (660, 226), (680, 214)],                           # SRAM -> output
        [(740, 214), (760, 236), (U4[0] - 44, 236)],
        [(U4[0] + 44, 236), (878, 236)],
        [(U1[0], U1[1] + 30), (U1[0], 380), (330, 410), (U3[0] - 76, 410)],                # DSP <-> codec
        [(U3[0] + 76, 432), (620, 432), (632, 440)],                                       # codec -> LED
        [(S1[0], S1[1] - 12), (S1[0], 400), (200, 376), (U1[0] - 92, 352)],                # toggles -> DSP
        [(S2[0], S2[1] - 12), (S2[0], 404), (214, 386), (U1[0] - 92, 360)],
        [(BT[0] - 38, 236), (1000, 236)],                                                  # coin cell -> SRAM supply
        [(960, 236), (940, 256), (700, 256), (680, 262), (U2[0] + 96, 262)],
    ],
    parts=parts,
    tape=[(801, 446, 262, 42, 0.8, 41)],
    on_tape=on_tape,
    wires=[
        ((XP[0] - 12, XP[1] + 30), (190, 264), (150, 230), (Y1[0] + 22, Y1[1] - 6), (240, 200, 40)),   # pot across the crystal
        ((U2[0] - 60, U2[1] - 26), (420, 180), (330, 220), (U1[0] + 40, U1[1] - 32), (236, 236, 236)),   # address slip
        ((U3[0] - 40, U3[1] + 24), (420, 480), (500, 480), (U3[0] + 40, U3[1] + 24), (60, 160, 236)),     # codec L <-> R
        ((BT[0] + 10, BT[1] - 32), (1100, 160), (720, 150), (U2[0] + 70, U2[1] - 26), (226, 60, 60)),     # coin cell kept wired
    ],
    leads=[((S1[0] + 6, S1[1] - 10), (S2[0] + 6, S2[1] - 10), 250, 290, (220, 40, 40), 36)],
    toggles=[(S1[0], S1[1], True), (S2[0], S2[1], False)],
    glue=[(XP[0], XP[1] + 4, 30, 24), (BT[0], BT[1], 44, 36)],
    kapton=[(640, 340, 40, 16, -12, 23)],
    sticker=(1200, 420),
    notes=[
        (230, 160, "slow the clock", 19, -3),
        (520, 160, "slip the address", 19, 3),
        (850, 170, "cold joint", 19, -2),
        (1100, 160, "it never forgot", 19, 4),
        (214, 450, "pins shorted", 19, -5),
        (540, 470, "crosstalk", 19, -3),
        (660, 400, "word size", 19, -4, bb.PAINT_RED),
        (1110, 470, "flip it", 20, -5),
    ],
    arrows=[[(870, 196), (850, 214), (836, 230)]],
    circles=[(U4[0] + 30, U4[1] + 2, 30, 26)],
    skulls=[(1236, 170, 10)],
    stars=[(40, 186), (1244, 456)],
    tag=(1010, 432),
    legend=(580, 316),
)
