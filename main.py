#!/usr/bin/env python3
"""The snooze button was the cat all along.

A hopeless alarm clock, flattened under a blissfully sleeping orange cat,
waves a tiny white flag. Pure stdlib: a small supersampled rasteriser
(ellipses, polygons, thick strokes, arcs) plus a hand-rolled PNG writer,
so the entry runs anywhere Python 3 does. No text anywhere in the picture.
"""
import math
import os
import struct
import zlib

W = H = 1024
S = 2                      # supersample factor, box-downscaled at the end
SW, SH = W * S, H * S
buf = bytearray(SW * SH * 3)


def C(hexstr):
    return bytes.fromhex(hexstr)


# palette
WALL_TOP, WALL_BOT = C("cdeee6"), C("a8ddd2")
FLOOR, FLOOR_LINE = C("f2c894"), C("e0aa6e")
RUG, RUG_RING = C("5b5ea6"), C("7a7ec4")
SUN, SUN_CORE = C("ffe9a3"), C("ffd95e")
CAT, CAT_DARK, CAT_CREAM = C("f59a3c"), C("d96f1e"), C("ffe3c2")
PINK, INK = C("f28ba8"), C("33241d")
CLOCK_RED, CLOCK_DARK = C("e23b3b"), C("b02a2a")
FACE, GOLD, GOLD_DARK = C("fff6e3"), C("ffc93c"), C("e09a1f")
WHITE, SWEAT, SHADOW = C("ffffff"), C("57b8e6"), C("000000")


def _span(y, x0, x1, col):
    if y < 0 or y >= SH:
        return
    x0 = max(0, x0)
    x1 = min(SW - 1, x1)
    if x1 < x0:
        return
    i = (y * SW + x0) * 3
    buf[i:i + (x1 - x0 + 1) * 3] = col * (x1 - x0 + 1)


def _blend_span(y, x0, x1, col, alpha):
    if y < 0 or y >= SH:
        return
    x0 = max(0, x0)
    x1 = min(SW - 1, x1)
    for x in range(x0, x1 + 1):
        i = (y * SW + x) * 3
        for k in range(3):
            buf[i + k] = int(buf[i + k] * (1 - alpha) + col[k] * alpha)


def ellipse(cx, cy, rx, ry, col, rot=0.0, alpha=1.0):
    cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
    cr, sr = math.cos(rot), math.sin(rot)
    ext = math.hypot(rx, ry) + 2
    for y in range(int(cy - ext), int(cy + ext) + 1):
        dy = y - cy
        # solve for x range of the rotated ellipse on this scanline
        # (x cr + dy sr)^2/rx^2 + (-x sr + dy cr)^2/ry^2 <= 1  (x rel. centre)
        a = (cr / rx) ** 2 + (sr / ry) ** 2
        b = 2 * dy * (cr * sr / rx ** 2 - sr * cr / ry ** 2)
        c = (dy * sr / rx) ** 2 + (dy * cr / ry) ** 2 - 1
        disc = b * b - 4 * a * c
        if disc < 0:
            continue
        root = math.sqrt(disc)
        x0 = int(cx + (-b - root) / (2 * a))
        x1 = int(cx + (-b + root) / (2 * a))
        if alpha >= 1.0:
            _span(y, x0, x1, col)
        else:
            _blend_span(y, x0, x1, col, alpha)


def ring(cx, cy, rx, ry, width, col, rot=0.0, a0=None, a1=None):
    """Ellipse outline (optionally an arc a0..a1 radians, y down)."""
    cx, cy, rx, ry, width = cx * S, cy * S, rx * S, ry * S, width * S
    cr, sr = math.cos(rot), math.sin(rot)
    ext = math.hypot(rx, ry) + width + 2
    for y in range(int(cy - ext), int(cy + ext) + 1):
        if y < 0 or y >= SH:
            continue
        for x in range(max(0, int(cx - ext)), min(SW - 1, int(cx + ext)) + 1):
            dx, dy = x - cx, y - cy
            u = (dx * cr + dy * sr) / rx
            v = (-dx * sr + dy * cr) / ry
            d = math.hypot(u, v)
            if abs(d - 1.0) * min(rx, ry) > width / 2:
                continue
            if a0 is not None:
                ang = math.atan2(v, u)
                if not (a0 <= ang <= a1):
                    continue
            i = (y * SW + x) * 3
            buf[i:i + 3] = col


def polygon(points, col):
    pts = [(x * S, y * S) for x, y in points]
    ys = [p[1] for p in pts]
    for y in range(int(min(ys)), int(max(ys)) + 1):
        xs = []
        for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
            if y1 == y2:
                continue
            if min(y1, y2) <= y < max(y1, y2):
                xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _span(y, int(xs[i]), int(xs[i + 1]), col)


def stroke(points, width, col):
    """Thick polyline with round caps/joins."""
    pts = [(x * S, y * S) for x, y in points]
    r = width * S / 2
    segs = list(zip(pts, pts[1:])) or [(pts[0], pts[0])]
    for (x1, y1), (x2, y2) in segs:
        lo_x, hi_x = int(min(x1, x2) - r - 1), int(max(x1, x2) + r + 1)
        lo_y, hi_y = int(min(y1, y2) - r - 1), int(max(y1, y2) + r + 1)
        vx, vy = x2 - x1, y2 - y1
        vv = vx * vx + vy * vy or 1.0
        for y in range(max(0, lo_y), min(SH - 1, hi_y) + 1):
            for x in range(max(0, lo_x), min(SW - 1, hi_x) + 1):
                t = max(0.0, min(1.0, ((x - x1) * vx + (y - y1) * vy) / vv))
                dx, dy = x - (x1 + t * vx), y - (y1 + t * vy)
                if dx * dx + dy * dy <= r * r:
                    i = (y * SW + x) * 3
                    buf[i:i + 3] = col


def drop(cx, cy, r, col, tilt=0.0):
    """A teardrop: circle with a tapered tail."""
    ellipse(cx, cy, r, r * 1.15, col)
    tip = (cx + math.sin(tilt) * r * 2.2, cy - math.cos(tilt) * r * 2.2)
    polygon([(cx - r * 0.72, cy - r * 0.55), (cx + r * 0.72, cy - r * 0.55), tip], col)


def arc_stroke(cx, cy, r, width, col, a0, a1):
    ring(cx, cy, r, r, width, col, a0=a0, a1=a1)


def draw():
    # ---- room: wall gradient, floor, morning sun, rug -------------------
    for y in range(SH):
        t = y / SH
        col = bytes(int(WALL_TOP[k] + (WALL_BOT[k] - WALL_TOP[k]) * t)
                    for k in range(3))
        _span(y, 0, SW - 1, col)
    polygon([(0, 760), (1024, 760), (1024, 1024), (0, 1024)], FLOOR)
    for x in range(-200, 1200, 170):            # floorboards
        stroke([(x, 1024), (x + 120, 762)], 5, FLOOR_LINE)
    ellipse(128, 128, 86, 86, SUN)              # sun, top-left: it's morning
    ellipse(128, 128, 58, 58, SUN_CORE)
    for a in range(0, 360, 45):
        r = math.radians(a)
        stroke([(128 + 100 * math.cos(r), 128 + 100 * math.sin(r)),
                (128 + 132 * math.cos(r), 128 + 132 * math.sin(r))], 13, SUN_CORE)
    ellipse(512, 856, 452, 128, RUG)
    ring(512, 856, 408, 104, 10, RUG_RING)
    ellipse(512, 838, 380, 84, SHADOW, alpha=0.16)

    # ---- clock legs kicking out from under the cat (behind body) --------
    stroke([(392, 800), (326, 876), (262, 862)], 26, CLOCK_DARK)
    stroke([(556, 804), (640, 872), (712, 848)], 26, CLOCK_DARK)
    ellipse(246, 860, 46, 24, INK, rot=-0.25)   # shoes
    ellipse(730, 842, 46, 24, INK, rot=0.3)
    arc_stroke(246, 806, 52, 9, INK, math.radians(200), math.radians(320))
    arc_stroke(730, 790, 52, 9, INK, math.radians(220), math.radians(340))

    # ---- the squashed clock: flattened oval body ------------------------
    ellipse(468, 702, 256, 136, CLOCK_RED)              # rim
    ring(468, 702, 256, 136, 14, CLOCK_DARK)
    ellipse(468, 702, 218, 106, FACE)                   # face
    for a in range(0, 360, 30):                         # tick dots, no numerals
        r = math.radians(a)
        ellipse(468 + 190 * math.cos(r), 702 + 86 * math.sin(r), 8, 8, INK)
    # hands stuck at seven-ish
    stroke([(468, 702), (468, 632)], 15, INK)
    stroke([(468, 702), (550, 748)], 15, INK)
    ellipse(468, 702, 17, 17, CLOCK_RED)

    # bells, bent outward by the weight; right one muffled by a paw (later)
    ellipse(222, 606, 72, 50, GOLD, rot=-0.7)
    ring(222, 606, 72, 50, 10, GOLD_DARK, rot=-0.7)
    ellipse(716, 606, 72, 50, GOLD, rot=0.7)
    ring(716, 606, 72, 50, 10, GOLD_DARK, rot=0.7)
    stroke([(292, 648), (252, 622)], 16, CLOCK_DARK)
    stroke([(646, 648), (686, 622)], 16, CLOCK_DARK)
    # ringing arcs off the free (left) bell
    for r in (104, 144, 184):
        arc_stroke(222, 606, r, 13, CLOCK_RED,
                   math.radians(148), math.radians(258))

    # clock face: bulging eyes up at the cat, screaming mouth
    ellipse(378, 668, 35, 42, WHITE)
    ellipse(560, 668, 35, 42, WHITE)
    ring(378, 668, 35, 42, 7, INK)
    ring(560, 668, 35, 42, 7, INK)
    ellipse(378, 649, 13, 16, INK)              # pupils rolled up
    ellipse(560, 649, 13, 16, INK)
    ellipse(383, 643, 4, 5, WHITE)
    ellipse(565, 643, 4, 5, WHITE)
    stroke([(336, 618), (378, 604), (418, 620)], 11, INK)   # panicked brows
    stroke([(520, 620), (560, 604), (600, 618)], 11, INK)
    ellipse(468, 764, 42, 31, C("7a1f1f"))      # open screaming mouth
    ellipse(468, 779, 27, 14, PINK)             # tongue
    ring(468, 764, 42, 31, 8, INK)
    ellipse(318, 730, 30, 16, PINK, alpha=0.55)  # strained cheeks
    ellipse(620, 730, 30, 16, PINK, alpha=0.55)

    # arms flailing: left waves a white surrender flag, right just waves
    stroke([(240, 724), (158, 682), (112, 596)], 24, CLOCK_DARK)
    stroke([(112, 596), (112, 452)], 10, INK)               # flag pole
    polygon([(112, 452), (16, 484), (112, 518)], WHITE)     # white flag
    stroke([(112, 452), (16, 484), (112, 518)], 6, INK)
    ellipse(112, 596, 20, 20, FACE)                          # hand
    ring(112, 596, 20, 20, 6, INK)
    stroke([(700, 724), (812, 700), (878, 648)], 24, CLOCK_DARK)
    ellipse(884, 636, 22, 22, FACE)
    ring(884, 636, 22, 22, 6, INK)
    for dx, dy in ((-24, -30), (2, -40), (28, -28)):         # fingers
        stroke([(884, 624), (884 + dx, 624 + dy)], 11, INK)
    arc_stroke(884, 636, 64, 9, INK, math.radians(-70), math.radians(30))

    # sweat flying off the clock
    drop(162, 742, 16, SWEAT, tilt=-0.7)
    drop(788, 772, 14, SWEAT, tilt=0.6)

    # ---- the cat: a huge orange loaf sprawled across the clock ----------
    # tail curling up on the left, striped, clear of the body silhouette
    stroke([(178, 492), (84, 424), (84, 312), (152, 250)], 54, CAT)
    stroke([(62, 380), (108, 366)], 18, CAT_DARK)
    stroke([(84, 300), (130, 288)], 18, CAT_DARK)
    ellipse(160, 244, 30, 30, CAT_CREAM)
    # body
    ellipse(512, 404, 402, 172, CAT)
    ring(512, 404, 402, 172, 9, CAT_DARK)
    # belly draped down over the clock's top edge (the squish)
    ellipse(470, 528, 298, 84, CAT)
    ellipse(470, 548, 232, 60, CAT_CREAM)
    for cx in (356, 470, 584):               # faint belly creases from the squish
        arc_stroke(cx, 512, 44, 8, C("e8b98a"),
                   math.radians(25), math.radians(155))
    for cx, cy in ((252, 452), (640, 440)):  # side spots
        ellipse(cx, cy, 16, 40, CAT_DARK, rot=0.35 if cx < 400 else -0.35)
    # back stripes
    for cx, cy, rot in ((300, 300, 0.5), (430, 268, 0.15), (566, 264, -0.15),
                        (684, 292, -0.5)):
        ellipse(cx, cy, 19, 50, CAT_DARK, rot=rot)
    # hind paw dangling over the right bell, muffling it
    stroke([(730, 512), (716, 592)], 62, CAT)
    ellipse(714, 618, 52, 40, CAT)
    for dx in (-28, 0, 28):
        stroke([(714 + dx, 600), (714 + dx, 630)], 8, CAT_DARK)
    ellipse(714, 634, 30, 16, PINK, alpha=0.8)   # toe beans
    # front paw tucked under the chin
    ellipse(838, 508, 74, 38, CAT, rot=0.25)
    for dx in (-30, 0, 30):
        stroke([(866 + dx, 490), (876 + dx, 516)], 8, CAT_DARK)

    # head resting at the right, utterly asleep
    polygon([(742, 272), (776, 168), (838, 244)], CAT)       # ears
    polygon([(884, 234), (952, 154), (962, 264)], CAT)
    polygon([(762, 254), (782, 200), (816, 244)], PINK)
    polygon([(902, 234), (940, 186), (946, 250)], PINK)
    ellipse(852, 364, 148, 126, CAT)
    ring(852, 364, 148, 126, 9, CAT_DARK)
    ellipse(852, 424, 96, 64, CAT_CREAM)                     # muzzle
    for cx in (796, 852, 908):                               # forehead stripes
        ellipse(cx, 264, 13, 32, CAT_DARK)
    # closed happy eyes (thick arcs), tiny nose, content mouth
    arc_stroke(786, 370, 34, 13, INK, math.radians(15), math.radians(165))
    arc_stroke(918, 370, 34, 13, INK, math.radians(15), math.radians(165))
    polygon([(836, 412), (868, 412), (852, 430)], PINK)      # nose
    arc_stroke(834, 428, 20, 9, INK, math.radians(10), math.radians(150))
    arc_stroke(870, 428, 20, 9, INK, math.radians(30), math.radians(170))
    ellipse(742, 424, 34, 20, PINK, alpha=0.6)               # cheeks
    ellipse(962, 424, 34, 20, PINK, alpha=0.6)
    for dy, tilt in ((-16, -14), (4, 0), (24, 14)):          # whiskers
        stroke([(748, 412 + dy), (652, 412 + dy + tilt)], 7, INK)
        stroke([(956, 412 + dy), (1006, 412 + dy + tilt)], 7, INK)

    # sleep bubbles drifting up from the cat (circles, never letters)
    for cx, cy, r in ((940, 196, 16), (974, 136, 24), (942, 64, 34)):
        ellipse(cx, cy, r, r, WHITE, alpha=0.85)
        ring(cx, cy, r, r, 6, C("7fb6c9"))
        ellipse(cx - r * 0.35, cy - r * 0.35, r * 0.28, r * 0.28, WHITE)


def downscale():
    out = bytearray(W * H * 3)
    for y in range(H):
        for x in range(W):
            i = ((2 * y) * SW + 2 * x) * 3
            j = (y * W + x) * 3
            for k in range(3):
                out[j + k] = (buf[i + k] + buf[i + 3 + k] +
                              buf[i + SW * 3 + k] + buf[i + SW * 3 + 3 + k]) // 4
    return bytes(out)


def write_png(path, rgb):
    raw = b"".join(b"\x00" + rgb[y * W * 3:(y + 1) * W * 3] for y in range(H))

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(raw, 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    draw()
    rgb = downscale()
    out = os.environ.get("ENTRY_OUT", "/output/entry.png")
    try:
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        write_png(out, rgb)
    except OSError:
        write_png("entry.png", rgb)   # local run without /output


if __name__ == "__main__":
    main()
