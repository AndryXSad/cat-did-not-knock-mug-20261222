#!/usr/bin/env python3
"""The Cat Clearly Did Not Knock Over That Mug.

A purely procedural, standard-library-only illustration rendered at 2x and
downsampled to a 1024x1024 PNG.  No fonts, no image assets, no network:
every shape below is drawn from coordinates chosen for this scene -- an
orange tabby sitting bolt upright with its paws neatly together and its
widest innocent eyes, beside a red mug lying on its side, a glossy coffee
spill, and a trail of coffee paw prints that leads, damningly, to the cat.
"""

import math
import os
import struct
import zlib

S = 2                 # supersampling factor
W = 1024 * S
H = 1024 * S


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t + 0.5) for i in range(3))


class Canvas:
    def __init__(self):
        self.px = bytearray(W * H * 3)

    def _blend(self, x, y, color, alpha):
        if 0 <= x < W and 0 <= y < H:
            i = (y * W + x) * 3
            if alpha >= 255:
                self.px[i:i + 3] = bytes(color)
            elif alpha > 0:
                inv = 255 - alpha
                self.px[i] = (color[0] * alpha + self.px[i] * inv) // 255
                self.px[i + 1] = (color[1] * alpha + self.px[i + 1] * inv) // 255
                self.px[i + 2] = (color[2] * alpha + self.px[i + 2] * inv) // 255

    def vgradient(self, y0, y1, top, bottom):
        for y in range(int(y0 * S), int(y1 * S)):
            t = (y / S - y0) / max(1.0, y1 - y0)
            row = bytes(mix(top, bottom, min(1.0, max(0.0, t)))) * W
            self.px[y * W * 3:(y + 1) * W * 3] = row

    def ellipse(self, cx, cy, rx, ry, color, alpha=255, rot=0.0, clip=None):
        # scanline fill: solve the rotated-ellipse quadratic per row
        cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
        ca, sa = math.cos(rot), math.sin(rot)
        y_ext = math.sqrt((rx * sa) ** 2 + (ry * ca) ** 2)
        a = (ca / rx) ** 2 + (sa / ry) ** 2
        for y in range(int(cy - y_ext), int(cy + y_ext) + 1):
            dy = y - cy
            b = 2 * dy * (ca * sa / rx ** 2 - sa * ca / ry ** 2)
            cc = (dy * sa / rx) ** 2 + (dy * ca / ry) ** 2 - 1.0
            disc = b * b - 4 * a * cc
            if disc < 0:
                continue
            root = math.sqrt(disc)
            x0 = int(cx + (-b - root) / (2 * a))
            x1 = int(cx + (-b + root) / (2 * a))
            if alpha >= 255 and clip is None and 0 <= y < H:
                x0, x1 = max(0, x0), min(W - 1, x1)
                if x1 >= x0:
                    i = (y * W + x0) * 3
                    self.px[i:i + (x1 - x0 + 1) * 3] = bytes(color) * (x1 - x0 + 1)
            else:
                for x in range(x0, x1 + 1):
                    if self._in_clip(x, y, clip):
                        self._blend(x, y, color, alpha)

    def _in_clip(self, x, y, clip):
        if clip is None:
            return True
        cx, cy, rx, ry = clip
        u = (x / S - cx) / rx
        v = (y / S - cy) / ry
        return u * u + v * v <= 1.0

    def polygon(self, pts, color, alpha=255, clip=None):
        pts = [(x * S, y * S) for x, y in pts]
        ys = [p[1] for p in pts]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            for i in range(len(pts)):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % len(pts)]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                x0, x1 = int(nodes[i]), int(nodes[i + 1])
                if alpha >= 255 and clip is None and 0 <= y < H:
                    x0, x1 = max(0, x0), min(W - 1, x1)
                    if x1 >= x0:
                        j = (y * W + x0) * 3
                        self.px[j:j + (x1 - x0 + 1) * 3] = bytes(color) * (x1 - x0 + 1)
                else:
                    for x in range(x0, x1 + 1):
                        if self._in_clip(x, y, clip):
                            self._blend(x, y, color, alpha)

    def line(self, x1, y1, x2, y2, width, color, alpha=255, clip=None):
        if alpha >= 250 and clip is None:
            dist = math.hypot(x2 - x1, y2 - y1)
            steps = max(1, int(dist / max(2.0, width * 0.3)))
            for i in range(steps + 1):
                t = i / steps
                self.ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                             width / 2, width / 2, color, alpha)
            return
        x1, y1, x2, y2, hw = x1 * S, y1 * S, x2 * S, y2 * S, width * S / 2
        dx, dy = x2 - x1, y2 - y1
        length2 = dx * dx + dy * dy or 1.0
        for y in range(int(min(y1, y2) - hw), int(max(y1, y2) + hw) + 1):
            for x in range(int(min(x1, x2) - hw), int(max(x1, x2) + hw) + 1):
                t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / length2))
                ddx, ddy = x - (x1 + t * dx), y - (y1 + t * dy)
                if ddx * ddx + ddy * ddy <= hw * hw and self._in_clip(x, y, clip):
                    self._blend(x, y, color, alpha)

    def polyline(self, pts, width, color, alpha=255, clip=None):
        for a, b in zip(pts, pts[1:]):
            self.line(a[0], a[1], b[0], b[1], width, color, alpha, clip)

    def curve(self, p0, p1, p2, width, color, alpha=255, clip=None):
        pts = []
        for i in range(41):
            t = i / 40
            x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
            y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
            pts.append((x, y))
        self.polyline(pts, width, color, alpha, clip)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color, alpha=255):
        pts = []
        steps = max(12, int(abs(a1 - a0) * 40))
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.polyline(pts, width, color, alpha)

    def blob(self, cx, cy, rx, ry, wobble, color, alpha=255):
        pts = []
        for i in range(72):
            a = i / 72 * 2 * math.pi
            r = 1.0 + wobble * math.sin(3 * a + 0.7) + wobble * 0.6 * math.sin(5 * a + 2.1)
            pts.append((cx + rx * r * math.cos(a), cy + ry * r * math.sin(a)))
        self.polygon(pts, color, alpha)


# palette -------------------------------------------------------------------
WALL_TOP, WALL_BOT = (64, 128, 128), (38, 92, 96)
CREAM = (250, 238, 214)
WOOD, WOOD_D = (176, 116, 66), (128, 78, 42)
FUR, FUR_D, FUR_L = (238, 150, 62), (196, 102, 34), (252, 190, 110)
PINK = (244, 150, 150)
INK = (43, 32, 28)
COFFEE, COFFEE_L = (74, 40, 20), (128, 78, 40)
RED, RED_D, RED_L = (206, 48, 48), (150, 28, 34), (240, 110, 96)
GREEN = (58, 150, 92)
GOLD = (252, 204, 72)


def background(c):
    c.vgradient(0, 1024, WALL_TOP, WALL_BOT)
    # soft pool of light behind the cat
    c.ellipse(400, 430, 430, 430, (255, 244, 200), 46)
    c.ellipse(400, 430, 300, 300, (255, 244, 200), 40)
    # crooked picture frame, knocked askew (someone has been busy)
    c.polygon([(66, 96), (286, 66), (306, 252), (88, 286)], (96, 58, 34))
    c.polygon([(88, 116), (268, 90), (284, 234), (106, 262)], (238, 228, 196))
    c.ellipse(190, 168, 52, 40, (240, 170, 80))            # little painted sun
    c.polygon([(106, 262), (284, 234), (278, 196), (150, 214), (112, 236)], (110, 160, 110))
    # window with morning light, top right
    c.polygon([(742, 60), (968, 60), (968, 330), (742, 330)], (250, 240, 210))
    c.polygon([(762, 80), (948, 80), (948, 310), (762, 310)], (178, 222, 232))
    c.ellipse(884, 140, 40, 40, (255, 226, 130))
    c.ellipse(822, 252, 52, 20, (255, 255, 255), 170)
    c.ellipse(904, 284, 40, 16, (255, 255, 255), 150)
    c.line(855, 80, 855, 310, 12, (250, 240, 210))
    c.line(762, 195, 948, 195, 12, (250, 240, 210))
    c.polygon([(730, 330), (980, 330), (992, 356), (718, 356)], (230, 216, 186))
    # hanging plant, left
    c.line(120, 0, 120, 66, 5, INK, 160)
    c.polygon([(84, 66), (156, 66), (142, 122), (98, 122)], (188, 96, 60))
    for dx, dy, r in [(-34, -6, 26), (0, -20, 30), (34, -6, 26), (-16, 14, 22), (18, 14, 22)]:
        c.ellipse(120 + dx, 66 + dy, r, r * 0.72, (62, 140, 84))
    # tabletop
    c.polygon([(0, 692), (1024, 692), (1024, 1024), (0, 1024)], WOOD)
    c.polygon([(0, 692), (1024, 692), (1024, 724), (0, 724)], mix(WOOD, CREAM, 0.25))
    for i, y in enumerate(range(770, 1024, 62)):
        c.line(0, y, 1024, y - 14, 5, WOOD_D, 120)
    for x in (140, 430, 720, 950):
        c.line(x, 726, x - 90, 1024, 4, WOOD_D, 80)
    c.line(0, 692, 1024, 692, 6, WOOD_D, 200)


def spill(c):
    c.ellipse(720, 905, 300, 92, (0, 0, 0), 52)           # contact shadow
    # the spill: one glossy irregular pool reaching toward the viewer
    c.blob(742, 902, 252, 74, 0.10, COFFEE)
    c.blob(700, 886, 196, 52, 0.10, COFFEE_L, 120)
    c.ellipse(640, 866, 96, 18, (255, 226, 180), 110, rot=-0.08)   # gloss
    c.ellipse(812, 922, 70, 12, (255, 226, 180), 80, rot=0.05)
    for x, y, rx, ry in [(470, 936, 26, 10), (520, 962, 16, 7), (958, 852, 20, 8),
                         (990, 896, 13, 6), (448, 884, 13, 6), (612, 972, 18, 7)]:
        c.ellipse(x, y, rx, ry, COFFEE)
        c.ellipse(x - rx * 0.3, y - ry * 0.3, rx * 0.35, ry * 0.35, (255, 226, 180), 130)
    # coffee paw prints: from the pool straight to the suspect
    for x, y, s, a in [(700, 946, 1.05, -0.5), (606, 966, 0.95, -0.35), (522, 944, 0.88, -0.55)]:
        c.ellipse(x, y, 16 * s, 12 * s, (40, 20, 10), 245, rot=a)
        for dx, dy in [(-26, -12), (-9, -22), (9, -22), (26, -12)]:
            c.ellipse(x + dx * s, y + dy * s, 6 * s, 8 * s, (40, 20, 10), 245, rot=a)


def tail(c):
    # tail curled around the front, tip resting suspiciously near the spill
    pts = [(224, 820), (146, 884), (172, 950), (276, 972), (376, 962)]
    c.polyline(pts, 54, FUR_D)
    c.polyline(pts, 44, FUR)
    for x, y in [(170, 862), (152, 916), (212, 958), (300, 970)]:
        c.line(x - 14, y - 20, x + 16, y + 18, 13, FUR_D, 200)
    c.ellipse(376, 962, 26, 20, FUR_L)                     # cream tail tip


def cat_body(c):
    c.ellipse(398, 902, 268, 58, (0, 0, 0), 60)           # shadow
    # haunches and seated body
    c.ellipse(232, 792, 112, 128, FUR)
    c.ellipse(564, 792, 112, 128, FUR)
    c.ellipse(398, 684, 218, 252, FUR)
    c.ellipse(398, 684, 218, 252, FUR_L, 0)                # (keeps clip math honest)
    c.ellipse(310, 640, 150, 220, FUR_L, 90, clip=(398, 684, 218, 252))
    c.ellipse(520, 700, 120, 210, FUR_D, 70, clip=(398, 684, 218, 252))
    # cream chest bib
    c.ellipse(398, 712, 118, 196, CREAM)
    c.ellipse(398, 620, 96, 110, CREAM)
    # tabby stripes on the flanks
    for x, y, a in [(226, 640, 0.5), (214, 712, 0.35), (570, 640, -0.5), (582, 712, -0.35)]:
        c.line(x - 34 * math.cos(a), y - 34 * math.sin(a),
               x + 34 * math.cos(a), y + 34 * math.sin(a), 17, FUR_D, 190,
               clip=(398, 684, 218, 252))
    # front legs, placed together with great care, like an alibi
    c.line(348, 700, 344, 884, 74, FUR)
    c.line(448, 700, 452, 884, 74, FUR)
    c.line(348, 700, 344, 884, 74, FUR_L, 60)
    for x in (346, 450):
        c.line(x - 30, 792, x + 30, 792, 13, FUR_D, 170)
    # paws
    c.ellipse(344, 900, 58, 34, CREAM)
    c.ellipse(452, 900, 58, 34, CREAM)
    for x in (344, 452):
        c.line(x - 18, 884, x - 18, 908, 6, FUR_D, 200)
        c.line(x + 18, 884, x + 18, 908, 6, FUR_D, 200)
    # ...except this paw, which has coffee on it
    c.ellipse(478, 908, 26, 16, COFFEE, 215, rot=-0.4)
    c.ellipse(438, 922, 15, 9, COFFEE, 200, rot=0.3)
    # hind feet peeking out at the sides
    c.ellipse(196, 906, 66, 32, FUR, rot=0.15)
    c.ellipse(600, 906, 66, 32, FUR, rot=-0.15)
    c.ellipse(196, 906, 66, 32, FUR_L, 120, rot=0.15)
    c.ellipse(600, 906, 66, 32, FUR_L, 120, rot=-0.15)
    for x in (168, 196, 224, 572, 600, 628):
        c.line(x, 892, x, 914, 6, FUR_D, 190)


def cat_head(c):
    # ears, pricked up in perfect innocence
    c.polygon([(252, 300), (238, 128), (386, 214)], FUR)
    c.polygon([(544, 300), (558, 128), (410, 214)], FUR)
    c.polygon([(272, 272), (264, 168), (356, 222)], PINK)
    c.polygon([(524, 272), (532, 168), (440, 222)], PINK)
    c.polygon([(252, 300), (238, 128), (386, 214)], FUR_D, 0)
    # head
    c.ellipse(398, 384, 202, 176, FUR)
    c.ellipse(316, 340, 150, 140, FUR_L, 80, clip=(398, 384, 202, 176))
    c.ellipse(516, 420, 110, 130, FUR_D, 55, clip=(398, 384, 202, 176))
    # cheek fluff
    c.polygon([(214, 430), (158, 486), (232, 500)], FUR)
    c.polygon([(582, 430), (638, 486), (564, 500)], FUR)
    # forehead tabby M
    head_clip = (398, 384, 202, 176)
    for x in (338, 398, 458):
        c.line(x, 222, x + (398 - x) * 0.12, 292, 19, FUR_D, 210, clip=head_clip)
    for x, y in [(252, 392), (544, 392)]:
        c.line(x - 30, y, x + 30, y + 8, 15, FUR_D, 180, clip=head_clip)
    # cream muzzle
    c.ellipse(398, 478, 112, 76, CREAM)
    c.ellipse(346, 466, 62, 48, CREAM)
    c.ellipse(450, 466, 62, 48, CREAM)
    # raised innocent brows
    c.arc(320, 322, 58, 40, math.pi * 1.12, math.pi * 1.88, 13, FUR_D)
    c.arc(476, 322, 58, 40, math.pi * 1.12, math.pi * 1.88, 13, FUR_D)
    # the eyes: enormous, round, looking anywhere but at the mug
    for ex in (320, 476):
        c.ellipse(ex, 386, 56, 66, (255, 255, 255))
        c.ellipse(ex, 386, 56, 66, INK, 0)
        c.arc(ex, 386, 56, 66, 0, 2 * math.pi, 7, INK, 160)
        c.ellipse(ex - 13, 372, 34, 44, GREEN)            # iris, glancing up-left
        c.ellipse(ex - 15, 372, 17, 30, INK)               # pupil
        c.ellipse(ex - 26, 352, 11, 14, (255, 255, 255))   # catchlights
        c.ellipse(ex - 2, 392, 6, 7, (255, 255, 255), 220)
    # nose and a tiny, blameless mouth
    c.polygon([(376, 452), (420, 452), (398, 478)], (232, 110, 120))
    c.line(398, 478, 398, 492, 7, INK)
    c.arc(378, 492, 20, 15, 0.15 * math.pi, 0.95 * math.pi, 7, INK)
    c.arc(418, 492, 20, 15, 0.05 * math.pi, 0.85 * math.pi, 7, INK)
    # freckle dots and whiskers
    for x, y in [(340, 470), (362, 482), (456, 470), (434, 482)]:
        c.ellipse(x, y, 4, 4, FUR_D, 200)
    for sgn in (-1, 1):
        for dy, tilt in [(-16, -26), (2, -4), (20, 20)]:
            c.line(398 + sgn * 66, 472 + dy, 398 + sgn * 216, 472 + dy + tilt,
                   6, (255, 252, 244), 235)
    # blush, because of course
    c.ellipse(262, 462, 40, 22, PINK, 110, rot=0.2)
    c.ellipse(534, 462, 40, 22, PINK, 110, rot=-0.2)
    # a halo, worn at a slight angle. purely decorative.
    c.arc(398, 118, 92, 30, 0, 2 * math.pi, 17, GOLD, 235)
    c.arc(398, 118, 92, 30, math.pi * 1.05, math.pi * 1.95, 17, (255, 236, 160), 235)


def mug(c):
    # handle first, sticking up where it landed
    c.arc(898, 778, 58, 82, 0, 2 * math.pi, 36, RED_D)
    c.arc(898, 778, 58, 82, 0, 2 * math.pi, 26, RED)
    # body lying on its side: mouth toward the spill, base to the right
    c.polygon([(676, 700), (884, 684), (892, 872), (676, 892)], RED)
    c.polygon([(676, 700), (884, 684), (888, 742), (676, 756)], RED_L, 150)
    c.polygon([(676, 836), (890, 820), (892, 872), (676, 892)], RED_D, 160)
    # a cream stripe and a paw-print emblem on the mug
    c.polygon([(762, 692), (800, 690), (804, 882), (766, 884)], CREAM, 235)
    c.ellipse(836, 786, 17, 14, CREAM)
    for dx, dy in [(-22, -18), (-8, -26), (8, -26), (22, -18)]:
        c.ellipse(836 + dx, 786 + dy, 7, 9, CREAM)
    # glossy highlight along the body
    c.line(700, 724, 868, 710, 20, (255, 255, 255), 110)
    # the open mouth, dark with the last of the coffee
    c.ellipse(676, 796, 46, 96, RED_D)
    c.ellipse(672, 796, 38, 86, CREAM)
    c.ellipse(668, 796, 31, 76, COFFEE)
    c.ellipse(660, 756, 12, 30, COFFEE_L, 200)
    # base rim
    c.ellipse(888, 778, 22, 94, RED_D)
    c.ellipse(892, 778, 15, 84, RED)
    # a drip escaping the lip
    c.curve((648, 848), (642, 866), (640, 878), 13, COFFEE)
    c.ellipse(640, 882, 13, 8, COFFEE)


def steam(c):
    for x, y, s in [(668, 640, 1.0), (756, 600, 0.8), (580, 812, 0.55)]:
        pts = []
        for i in range(61):
            t = i / 60
            pts.append((x + 26 * s * math.sin(t * 5.2), y - 120 * s * t))
        c.polyline(pts, 11 * s, (255, 255, 255), 80)


def render():
    c = Canvas()
    background(c)
    spill(c)
    tail(c)
    cat_body(c)
    cat_head(c)
    mug(c)
    steam(c)
    # downsample 2x -> 1024x1024
    out = bytearray(1024 * 1024 * 3)
    for y in range(1024):
        r0 = (2 * y) * W * 3
        r1 = (2 * y + 1) * W * 3
        o = y * 1024 * 3
        for x in range(1024):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            j = o + 3 * x
            out[j] = (c.px[i0] + c.px[i0 + 3] + c.px[i1] + c.px[i1 + 3]) // 4
            out[j + 1] = (c.px[i0 + 1] + c.px[i0 + 4] + c.px[i1 + 1] + c.px[i1 + 4]) // 4
            out[j + 2] = (c.px[i0 + 2] + c.px[i0 + 5] + c.px[i1 + 2] + c.px[i1 + 5]) // 4
    return bytes(out)


def png_bytes(rgb):
    raw = b"".join(b"\x00" + rgb[y * 3072:(y + 1) * 3072] for y in range(1024))

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "entry.png"), "wb") as f:
        f.write(png_bytes(render()))


if __name__ == "__main__":
    main()
