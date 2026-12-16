#!/usr/bin/env python3
"""Sofa Fluff Denial: a golden retriever, proudly innocent, amid exploded
sofa-cushion fluff. Pure-stdlib deterministic cartoon renderer.

Draws vector shapes into a 2048x2048 buffer (2x supersampling), box-
downsamples to 1024x1024 for clean edges, and writes a PNG to
/output/entry.png (falling back to ./entry.png when /output is absent).
"""
import math
import os
import struct
import zlib

SS = 2                      # supersample factor
W = H = 1024 * SS           # drawing buffer size
buf = bytearray(W * H * 3)


def _span(y, x0, x1, col):
    """Fill one horizontal run, clipped to the buffer."""
    if y < 0 or y >= H:
        return
    x0 = max(0, int(x0))
    x1 = min(W - 1, int(x1))
    if x1 < x0:
        return
    i = (y * W + x0) * 3
    buf[i:i + (x1 - x0 + 1) * 3] = bytes(col) * (x1 - x0 + 1)


def rect(x, y, w, h, col):
    for yy in range(int(y * SS), int((y + h) * SS)):
        _span(yy, x * SS, (x + w) * SS - 1, col)


def ellipse(cx, cy, rx, ry, col):
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    for yy in range(int(cy - ry), int(cy + ry) + 1):
        t = (yy - cy) / ry
        if abs(t) > 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        _span(yy, cx - dx, cx + dx, col)


def circle(cx, cy, r, col):
    ellipse(cx, cy, r, r, col)


def rrect(x, y, w, h, r, col):
    """Rounded rectangle via per-row corner inset."""
    for yy in range(int(y * SS), int((y + h) * SS)):
        ly = yy / SS - y
        inset = 0.0
        if ly < r:
            inset = r - math.sqrt(max(0.0, r * r - (r - ly) ** 2))
        elif ly > h - r:
            d = ly - (h - r)
            inset = r - math.sqrt(max(0.0, r * r - d * d))
        _span(yy, (x + inset) * SS, (x + w - inset) * SS - 1, col)


def poly(points, col):
    """Filled polygon, even-odd scanline."""
    pts = [(x * SS, y * SS) for x, y in points]
    ys = [p[1] for p in pts]
    n = len(pts)
    for yy in range(int(min(ys)), int(max(ys)) + 1):
        xs = []
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 <= yy < y2) or (y2 <= yy < y1):
                xs.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _span(yy, xs[i], xs[i + 1], col)


def line(x1, y1, x2, y2, width, col):
    """Thick round-capped segment: stamp circles along it."""
    dist = math.hypot(x2 - x1, y2 - y1)
    steps = max(2, int(dist / max(1.0, width * 0.35)))
    for i in range(steps + 1):
        t = i / steps
        circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, width / 2, col)


def polyline(points, width, col):
    for a, b in zip(points, points[1:]):
        line(a[0], a[1], b[0], b[1], width, col)


def arc(cx, cy, rx, ry, a0, a1, width, col):
    """Elliptical arc stroke; angles in degrees, 0 = east, CCW positive
    in math convention but screen y is flipped, so use screen angles."""
    steps = max(8, int(abs(a1 - a0) / 3))
    prev = None
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
        if prev:
            line(prev[0], prev[1], p[0], p[1], width, col)
        prev = p


def outlined_ellipse(cx, cy, rx, ry, fill, outline, ow=5):
    ellipse(cx, cy, rx + ow, ry + ow, outline)
    ellipse(cx, cy, rx, ry, fill)


def outlined_rrect(x, y, w, h, r, fill, outline, ow=5):
    rrect(x - ow, y - ow, w + 2 * ow, h + 2 * ow, r + ow, outline)
    rrect(x, y, w, h, r, fill)


def outlined_poly(points, fill, outline, ow=5):
    poly(points, fill)
    polyline(points + [points[0]], ow * 1.6, outline)


# ---------------------------------------------------------------- palette
INK = (58, 40, 32)            # warm dark brown outline
WALL = (250, 231, 199)
WALL_SH = (242, 213, 171)
FLOOR = (196, 138, 88)
FLOOR_D = (172, 114, 68)
RUG = (214, 96, 84)
RUG_D = (188, 74, 66)
SOFA = (38, 138, 140)         # teal
SOFA_D = (27, 105, 110)
SOFA_L = (72, 170, 168)
CUSHION = (250, 190, 84)      # mustard throw pillow
FLUFF = (255, 253, 247)
FLUFF_SH = (216, 222, 232)
GOLD = (238, 172, 74)         # retriever coat
GOLD_D = (203, 128, 44)
GOLD_L = (252, 205, 122)
CREAM = (255, 238, 205)
NOSE = (44, 34, 34)
PINK = (244, 138, 150)
RED = (214, 58, 58)
WHITE = (255, 255, 255)

# ------------------------------------------------------------- tiny font
# 5x7 pixel font, rows top to bottom, for the speech bubble only.
FONT = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "C": [".####", "#....", "#....", "#....", "#....", "#....", ".####"],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "G": [".####", "#....", "#....", "#.###", "#...#", "#...#", ".###."],
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "I": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"],
    "K": ["#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"],
    "L": ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    "N": ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "W": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"],
    ".": [".....", ".....", ".....", ".....", ".....", ".##..", ".##.."],
    " ": ["....."] * 7,
}


def text_width(s, scale):
    return len(s) * 6 * scale - scale


def draw_text(s, cx, y, scale, col):
    """Centred text; each font pixel is a soft dot for a hand-lettered feel."""
    x = cx - text_width(s, scale) / 2
    for ch in s:
        glyph = FONT.get(ch, FONT[" "])
        for row, line_s in enumerate(glyph):
            for c, px in enumerate(line_s):
                if px == "#":
                    circle(x + c * scale + scale / 2,
                           y + row * scale + scale / 2,
                           scale * 0.62, col)
        x += 6 * scale


# ----------------------------------------------------------------- fluff
def puff(cx, cy, r):
    """One cloud of cushion stuffing: shaded base, bright lobes."""
    for dx, dy, rr in ((-0.55, 0.18, 0.62), (0.0, 0.30, 0.72),
                       (0.55, 0.18, 0.62), (-0.30, -0.18, 0.66),
                       (0.30, -0.18, 0.66), (0.0, -0.38, 0.60)):
        circle(cx + dx * r, cy + dy * r + r * 0.10, rr * r, FLUFF_SH)
    for dx, dy, rr in ((-0.55, 0.12, 0.60), (0.0, 0.22, 0.70),
                       (0.55, 0.12, 0.60), (-0.30, -0.24, 0.64),
                       (0.30, -0.24, 0.64), (0.0, -0.44, 0.58)):
        circle(cx + dx * r, cy + dy * r, rr * r, FLUFF)


def fluff_bit(cx, cy, r):
    ellipse(cx, cy + 3, r, r * 0.62, FLUFF_SH)
    ellipse(cx, cy, r, r * 0.62, FLUFF)


def sparkle(cx, cy, r, col=(255, 196, 64)):
    poly([(cx, cy - r), (cx + r * 0.28, cy - r * 0.28), (cx + r, cy),
          (cx + r * 0.28, cy + r * 0.28), (cx, cy + r),
          (cx - r * 0.28, cy + r * 0.28), (cx - r, cy),
          (cx - r * 0.28, cy - r * 0.28)], col)


# ------------------------------------------------------------------ room
def draw_room():
    rect(0, 0, 1024, 1024, WALL)
    rect(0, 668, 1024, 356, FLOOR)
    rect(0, 656, 1024, 14, WALL_SH)                    # skirting line
    for i, y in enumerate((724, 792, 868, 952)):       # floor boards
        rect(0, y, 1024, 6, FLOOR_D)
        for x in range((i * 173) % 340, 1024, 340):
            rect(x, y - 56, 6, 56, FLOOR_D)
    ellipse(512, 896, 452, 118, RUG_D)                 # rug
    ellipse(512, 888, 452, 118, RUG)
    ellipse(512, 888, 392, 92, (226, 122, 106))
    ellipse(512, 888, 330, 70, RUG)
    # crooked picture frame, knocked askew by the "accident"
    outlined_poly([(66, 92), (268, 62), (292, 238), (90, 268)],
                  (170, 216, 226), INK, 6)
    outlined_poly([(92, 112), (246, 88), (264, 218), (110, 242)],
                  (214, 240, 244), (140, 96, 60), 4)
    circle(178, 168, 30, (255, 196, 64))               # sun in picture
    poly([(104, 234), (168, 168), (214, 234)], (96, 168, 104))
    poly([(168, 234), (222, 182), (258, 234)], (74, 146, 90))
    # wall clock, also crooked, hands at "just now"
    outlined_ellipse(356, 128, 52, 52, WHITE, INK, 5)
    line(356, 128, 356, 92, 8, INK)
    line(356, 128, 384, 142, 8, INK)
    circle(356, 128, 7, RED)


# ------------------------------------------------------------------ sofa
def draw_sofa():
    ellipse(512, 806, 452, 52, (150, 92, 56))          # ground shadow
    # backrest and back cushions
    outlined_rrect(118, 292, 788, 356, 64, SOFA, INK, 6)
    outlined_rrect(152, 322, 340, 252, 48, SOFA_L, SOFA_D, 4)
    outlined_rrect(532, 322, 340, 252, 48, SOFA_L, SOFA_D, 4)
    for x in (322, 702):                               # cushion buttons
        circle(x, 448, 10, SOFA_D)
    # seat base
    outlined_rrect(132, 596, 760, 168, 40, SOFA_D, INK, 6)
    # left seat cushion: intact, smugly neat
    outlined_rrect(168, 566, 322, 96, 34, SOFA_L, INK, 5)
    line(196, 614, 462, 614, 6, SOFA_D)
    # right seat cushion: exploded
    outlined_rrect(534, 566, 322, 96, 34, SOFA_L, INK, 5)
    hole = [(612, 574), (668, 596), (706, 566), (742, 606), (800, 578),
            (824, 626), (782, 646), (806, 668), (736, 660), (700, 686),
            (664, 650), (606, 662), (628, 622), (588, 610)]
    poly(hole, (18, 66, 72))
    polyline(hole + [hole[0]], 7, INK)
    # torn fabric flaps curling out of the hole
    outlined_poly([(648, 592), (700, 540), (724, 596), (682, 622)],
                  SOFA, INK, 4)
    outlined_poly([(760, 640), (836, 616), (830, 680), (766, 676)],
                  SOFA, INK, 4)
    # stuffing bursting from the wound
    puff(700, 588, 62)
    puff(782, 612, 52)
    puff(634, 624, 44)
    puff(730, 540, 40)
    # arms
    outlined_rrect(72, 462, 132, 306, 52, SOFA, INK, 6)
    outlined_rrect(820, 462, 132, 306, 52, SOFA, INK, 6)
    ellipse(138, 492, 52, 30, SOFA_L)
    ellipse(886, 492, 52, 30, SOFA_L)
    # mustard throw pillow, surviving on the left, tilted
    outlined_poly([(196, 452), (330, 420), (362, 548), (228, 582)],
                  CUSHION, INK, 5)
    outlined_poly([(222, 470), (318, 446), (340, 536), (244, 560)],
                  (252, 206, 110), (214, 150, 52), 3)
    # sofa feet
    rect(168, 758, 34, 44, (110, 70, 44))
    rect(822, 758, 34, 44, (110, 70, 44))
    # the back cushion is torn open too, right where everyone can see it
    tear = [(748, 372), (792, 402), (824, 368), (848, 424), (806, 448),
            (830, 492), (776, 488), (748, 522), (736, 466), (706, 436),
            (738, 414)]
    poly(tear, (18, 66, 72))
    polyline(tear + [tear[0]], 7, INK)
    outlined_poly([(792, 402), (856, 356), (862, 428), (806, 448)],
                   SOFA, INK, 4)               # fabric flap peeling back
    puff(752, 492, 32)                         # stuffing spilling out,
    puff(838, 512, 30)                         # hole left dark and obvious
    # fluff draped over the right arm and seat edge
    puff(884, 462, 46)
    puff(560, 664, 38)


# ------------------------------------------------------------------- dog
def draw_dog():
    # wagging tail, sweeping out to the right with motion arcs
    arc(756, 726, 128, 104, -58, 30, 12, (205, 150, 96))
    polyline([(648, 792), (772, 798), (862, 700)], 72, INK)
    polyline([(648, 792), (772, 798), (862, 700)], 58, GOLD)
    polyline([(816, 754), (862, 700)], 58, CREAM)
    # hind legs splayed, big proud paws
    outlined_ellipse(322, 838, 104, 78, GOLD, INK, 6)
    outlined_ellipse(702, 838, 104, 78, GOLD, INK, 6)
    for cx in (292, 732):
        outlined_ellipse(cx, 902, 82, 42, GOLD_L, INK, 5)
        for dx in (-34, 0, 34):
            line(cx + dx, 876, cx + dx, 902, 6, GOLD_D)
    # body, chest out
    outlined_ellipse(512, 706, 208, 238, GOLD, INK, 6)
    ellipse(512, 748, 128, 182, CREAM)                 # cream belly
    # fluffy chest zigzag
    chest = [(428, 560), (462, 606), (488, 566), (512, 614), (536, 566),
             (562, 606), (596, 560), (584, 640), (512, 676), (440, 640)]
    poly(chest, CREAM)
    # straight front leg (right), planted like a statue
    outlined_rrect(548, 700, 76, 196, 34, GOLD, INK, 5)
    outlined_ellipse(586, 906, 58, 34, GOLD_L, INK, 5)
    for dx in (-24, 0, 24):
        line(586 + dx, 886, 586 + dx, 908, 6, GOLD_D)
    # raised front leg (left): palm out, "wasn't me", clear of the ear
    polyline([(400, 656), (272, 580), (240, 486)], 84, INK)
    polyline([(400, 656), (272, 580), (240, 486)], 68, GOLD)
    outlined_ellipse(238, 444, 56, 66, GOLD_L, INK, 5)  # paw pad facing us
    ellipse(238, 466, 30, 26, PINK)                     # main pad
    for dx, dy in ((-36, 406), (-12, 392), (14, 392), (38, 408)):
        ellipse(238 + dx, dy, 13, 17, PINK)             # toe beans
    # ears, long and silky, darker gold
    outlined_ellipse(356, 452, 64, 142, GOLD_D, INK, 6)
    outlined_ellipse(668, 452, 64, 142, GOLD_D, INK, 6)
    ellipse(362, 470, 34, 104, (222, 154, 66))
    ellipse(662, 470, 34, 104, (222, 154, 66))
    # head held high
    outlined_ellipse(512, 404, 178, 158, GOLD, INK, 6)
    ellipse(512, 330, 150, 84, GOLD_L)                  # forehead sheen
    ellipse(408, 478, 62, 52, GOLD_L)                   # cheeks
    ellipse(616, 478, 62, 52, GOLD_L)
    # muzzle
    outlined_ellipse(512, 482, 108, 76, CREAM, (214, 164, 96), 3)
    outlined_ellipse(512, 448, 46, 31, NOSE, INK, 3)
    ellipse(496, 437, 15, 9, (140, 124, 124))           # nose shine
    line(512, 478, 512, 502, 7, INK)
    # smug, serene smile, shifted a touch to one side
    arc(478, 492, 40, 30, 18, 128, 9, INK)
    arc(548, 492, 40, 30, 52, 162, 9, INK)
    # tiny tongue tip escaping at the corner: the tell
    outlined_ellipse(584, 528, 20, 30, PINK, INK, 3)
    line(584, 512, 584, 544, 5, (214, 96, 116))
    # eyes: wide, innocent, looking pointedly AWAY from the wreckage
    for cx in (440, 584):
        outlined_ellipse(cx, 388, 37, 42, WHITE, INK, 4)
        circle(cx - 15, 374, 17, NOSE)                  # pupils up-left
        circle(cx - 21, 366, 6, WHITE)
        circle(cx - 8, 382, 3, WHITE)
    # raised brows, one higher: pure theatre
    arc(440, 330, 46, 30, 196, 322, 11, GOLD_D)
    arc(584, 318, 46, 30, 196, 322, 11, GOLD_D)
    # rosy cheeks
    ellipse(392, 470, 30, 18, (250, 178, 150))
    ellipse(632, 470, 30, 18, (250, 178, 150))
    # red collar and tag, half-buried in chest fluff
    arc(512, 486, 150, 128, 28, 152, 30, INK)
    arc(512, 486, 150, 128, 28, 152, 20, RED)
    outlined_ellipse(512, 618, 26, 26, (255, 205, 70), INK, 4)
    circle(512, 624, 9, (214, 150, 40))
    for dx, dy in ((-14, 606), (0, 600), (14, 606)):
        circle(512 + dx, dy, 5, (214, 150, 40))
    # THE EVIDENCE: a powdered wig of stuffing, a fluff moustache,
    # and one incriminating tuft on the ear
    puff(432, 254, 46)
    puff(512, 230, 54)
    puff(592, 254, 46)
    puff(426, 532, 25)
    puff(598, 532, 25)
    puff(668, 366, 34)
    puff(404, 640, 34)
    # crooked halo of innocence
    arc(512, 196, 112, 30, 0, 360, 17, INK)
    arc(512, 196, 112, 30, 0, 360, 10, (255, 205, 64))
    sparkle(382, 196, 20)
    sparkle(646, 176, 16)
    sparkle(612, 238, 13)


# ------------------------------------------------------- foreground mess
def draw_mess():
    # stuffing still drifting in the air
    for cx, cy, r in ((210, 372, 30), (806, 330, 36), (902, 420, 28),
                      (160, 560, 34), (716, 424, 26), (262, 252, 24),
                      (880, 252, 26)):
        puff(cx, cy, r)
    # drifts piled on the rug and floor
    for cx, cy, r in ((150, 856, 74), (262, 916, 66), (96, 948, 58),
                      (874, 856, 78), (762, 924, 64), (936, 950, 56),
                      (420, 956, 52), (640, 958, 50)):
        puff(cx, cy, r)
    # a torn-off cushion chunk at his feet, stuffing spilling out
    outlined_poly([(700, 856), (806, 828), (838, 900), (724, 930)],
                  SOFA, INK, 5)
    poly([(726, 862), (788, 846), (806, 892), (742, 908)], (18, 66, 72))
    puff(768, 872, 40)
    puff(716, 916, 32)
    # scattered bits everywhere
    for cx, cy, r in ((330, 806, 20), (676, 790, 18), (214, 742, 16),
                      (812, 724, 18), (452, 858, 15), (120, 664, 15),
                      (916, 640, 16), (368, 300, 14), (652, 292, 15),
                      (540, 150, 13), (238, 636, 14), (790, 486, 14)):
        fluff_bit(cx, cy, r)


def draw_bubble():
    # speech bubble: the denial, delivered with total confidence
    poly([(664, 196), (586, 292), (716, 210)], INK)     # tail outline
    poly([(668, 190), (600, 278), (712, 202)], WHITE)
    outlined_rrect(592, 44, 398, 158, 52, WHITE, INK, 6)
    draw_text("IT WAS LIKE THIS", 791, 78, 3.6, INK)
    draw_text("WHEN I GOT HERE.", 791, 126, 3.6, INK)


# -------------------------------------------------------------- PNG out
def write_png(path):
    """Box-downsample the supersampled buffer and encode a PNG."""
    out_w = out_h = 1024
    raw = bytearray()
    for y in range(out_h):
        raw.append(0)                                   # filter: none
        row0 = (2 * y) * W * 3
        row1 = (2 * y + 1) * W * 3
        for x in range(out_w):
            i0 = row0 + 6 * x
            i1 = row1 + 6 * x
            for c in range(3):
                raw.append((buf[i0 + c] + buf[i0 + 3 + c] +
                            buf[i1 + c] + buf[i1 + 3 + c] + 2) // 4)

    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body +
                struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", out_w, out_h, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    draw_room()
    draw_sofa()
    draw_dog()
    draw_mess()
    draw_bubble()
    out_dir = "/output" if os.path.isdir("/output") else "."
    path = os.path.join(out_dir, "entry.png")
    size = write_png(path)
    print(f"wrote {path}: 1024x1024 PNG, {size} bytes")


if __name__ == "__main__":
    main()
