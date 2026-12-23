#!/usr/bin/env python3
"""The Cat Clearly Did Not Knock Over That Mug.

Draws one square picture (768x768 PNG) with pure stdlib only: a house cat
sitting calmly beside a knocked-over coffee mug, coffee spilled, the cat
wearing a look of total innocence -- plus its one-line denial as a caption
across the top, in the cat's own voice.

Writes /output/entry.png (gate: square PNG, at most 1024x1024, at most 1 MiB).
No network, no third-party packages, no secrets.
"""

import math
import os
import struct
import zlib

W = 768
H = 768

# --- palette ---------------------------------------------------------------
CREAM = (246, 231, 200)   # wall
WOOD = (192, 138, 90)     # floor
WOOD_DARK = (169, 113, 63)  # floor plank lines
INK = (74, 50, 38)        # caption text
ORANGE = (224, 138, 46)   # cat
ORANGE_DARK = (185, 106, 30)  # cat stripes
WHITE = (255, 246, 232)   # cat chest / mug / eye white
PINK = (232, 150, 150)    # inner ear / nose
MUG_BLUE = (62, 124, 177)
COFFEE = (74, 44, 20)
SPILL = (92, 58, 30)
SPILL_LIGHT = (122, 74, 34)
SHADOW = (214, 196, 160)

# --- tiny 5x7 bitmap font (caps + period) for the caption ------------------
FONT = {
    "A": (" ### ", "#   #", "#   #", "#####", "#   #", "#   #", "#   #"),
    "D": ("#### ", "#   #", "#   #", "#   #", "#   #", "#   #", "#### "),
    "E": ("#####", "#    ", "#    ", "#### ", "#    ", "#    ", "#####"),
    "G": (" ####", "#    ", "#    ", "# ###", "#   #", "#   #", " ### "),
    "I": ("#####", "  #  ", "  #  ", "  #  ", "  #  ", "  #  ", "#####"),
    "J": ("  ###", "   # ", "   # ", "   # ", "   # ", "#  # ", " ##  "),
    "L": ("#    ", "#    ", "#    ", "#    ", "#    ", "#    ", "#####"),
    "M": ("#   #", "## ##", "# # #", "# # #", "#   #", "#   #", "#   #"),
    "N": ("#   #", "##  #", "##  #", "# # #", "#  ##", "#  ##", "#   #"),
    "O": (" ### ", "#   #", "#   #", "#   #", "#   #", "#   #", " ### "),
    "P": ("#### ", "#   #", "#   #", "#### ", "#    ", "#    ", "#    "),
    "R": ("#### ", "#   #", "#   #", "#### ", "# #  ", "#  # ", "#   #"),
    "S": (" ####", "#    ", "#    ", " ### ", "    #", "    #", "#### "),
    "T": ("#####", "  #  ", "  #  ", "  #  ", "  #  ", "  #  ", "  #  "),
    "U": ("#   #", "#   #", "#   #", "#   #", "#   #", "#   #", " ### "),
    "V": ("#   #", "#   #", "#   #", "#   #", "#   #", " # # ", "  #  "),
    "W": ("#   #", "#   #", "#   #", "# # #", "# # #", "## ##", "#   #"),
    "Y": ("#   #", "#   #", " # # ", "  #  ", "  #  ", "  #  ", "  #  "),
    ".": ("     ", "     ", "     ", "     ", "     ", " ##  ", " ##  "),
    " ": ("     ", "     ", "     ", "     ", "     ", "     ", "     "),
}

CAPTION = "IT JUMPED. I WAS JUST TESTING GRAVITY."


# --- canvas -----------------------------------------------------------------
class Canvas:
    def __init__(self, w, h, bg):
        self.w = w
        self.h = h
        self.px = bytearray(w * h * 3)
        self.rect(0, 0, w, h, bg)

    def set(self, x, y, color):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.px[i], self.px[i + 1], self.px[i + 2] = color

    def rect(self, x0, y0, x1, y1, color):
        x0 = max(0, x0)
        y0 = max(0, y0)
        x1 = min(self.w, x1)
        y1 = min(self.h, y1)
        for y in range(y0, y1):
            base = (y * self.w + x0) * 3
            for x in range(x0, x1):
                i = base + (x - x0) * 3
                self.px[i], self.px[i + 1], self.px[i + 2] = color

    def hline(self, x0, x1, y, color):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, x0)
        x1 = min(self.w - 1, x1)
        for x in range(x0, x1 + 1):
            i = (y * self.w + x) * 3
            self.px[i], self.px[i + 1], self.px[i + 2] = color

    def ellipse(self, cx, cy, rx, ry, color):
        for y in range(cy - ry, cy + ry + 1):
            dy = (y - cy) / ry
            if abs(dy) > 1:
                continue
            dx = int(rx * math.sqrt(1 - dy * dy))
            self.hline(cx - dx, cx + dx, y, color)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def ring(self, cx, cy, r_outer, r_inner, color):
        for y in range(cy - r_outer, cy + r_outer + 1):
            for x in range(cx - r_outer, cx + r_outer + 1):
                d = math.hypot(x - cx, y - cy)
                if r_inner <= d <= r_outer:
                    self.set(x, y, color)

    def polygon(self, pts, color):
        ys = [p[1] for p in pts]
        for y in range(max(0, min(ys)), min(self.h - 1, max(ys)) + 1):
            xs = []
            n = len(pts)
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                self.hline(int(xs[k]), int(xs[k + 1]), y, color)

    def thick_line(self, x0, y0, x1, y1, color, w):
        steps = int(max(abs(x1 - x0), abs(y1 - y0))) + 1
        r = max(1, w // 2)
        for s in range(steps + 1):
            t = s / steps
            x = int(x0 + (x1 - x0) * t)
            y = int(y0 + (y1 - y0) * t)
            self.circle(x, y, r, color)

    def text(self, s, x, y, scale, color):
        cx = x
        for ch in s:
            glyph = FONT.get(ch, FONT[" "])
            for row, line in enumerate(glyph):
                for col, bit in enumerate(line):
                    if bit == "#":
                        self.rect(cx + col * scale, y + row * scale,
                                  cx + (col + 1) * scale, y + (row + 1) * scale,
                                  color)
            cx += 6 * scale


# --- PNG writer (stdlib only) ----------------------------------------------
def _chunk(typ, data):
    out = struct.pack(">I", len(data)) + typ + data
    out += struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)
    return out


def write_png(path, canvas):
    raw = b"".join(
        b"\x00" + bytes(canvas.px[y * canvas.w * 3:(y + 1) * canvas.w * 3])
        for y in range(canvas.h)
    )
    png = b"\x89PNG\r\n\x1a\n"
    png += _chunk(b"IHDR", struct.pack(">IIBBBBB", canvas.w, canvas.h, 8, 2, 0, 0, 0))
    png += _chunk(b"IDAT", zlib.compress(raw, 9))
    png += _chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


# --- the picture ------------------------------------------------------------
def draw():
    c = Canvas(W, H, CREAM)

    # caption, centred across the top
    scale = 3
    tw = (len(CAPTION) * 6 - 1) * scale
    c.text(CAPTION, (W - tw) // 2, 26, scale, INK)

    # floor (table top) + plank lines
    c.rect(0, 500, W, H, WOOD)
    for yy in (560, 630, 700):
        c.rect(0, yy, W, yy + 4, WOOD_DARK)

    # soft shadows under cat and mug
    c.ellipse(300, 690, 150, 22, SHADOW)
    c.ellipse(560, 668, 130, 18, SHADOW)

    # coffee spill: puddle spreading from the mug's mouth, with droplets
    c.ellipse(555, 642, 165, 48, SPILL)
    c.ellipse(540, 638, 115, 32, SPILL_LIGHT)
    c.ellipse(668, 672, 28, 11, SPILL)
    c.ellipse(708, 644, 17, 7, SPILL)
    c.ellipse(472, 676, 19, 8, SPILL)

    # mug lying on its side, mouth facing the cat, coffee still dribbling out
    c.rect(480, 588, 632, 652, WHITE)                 # body
    c.ellipse(480, 620, 11, 32, WHITE)                # round base end
    c.ellipse(480, 620, 8, 23, COFFEE)                # open mouth, dark coffee
    c.rect(548, 588, 566, 652, MUG_BLUE)              # blue band
    c.rect(606, 588, 632, 652, WHITE)
    # handle arcing above the mug
    for a in range(0, 181, 6):
        rad = math.radians(a)
        hx = int(556 + 30 * math.cos(rad))
        hy = int(588 - 30 * math.sin(rad))
        c.circle(hx, hy, 8, WHITE)
    for a in range(0, 181, 6):
        rad = math.radians(a)
        hx = int(556 + 30 * math.cos(rad))
        hy = int(588 - 30 * math.sin(rad))
        c.circle(hx, hy, 3, CREAM)

    # cat tail curled around its base
    c.thick_line(400, 668, 440, 690, ORANGE, 26)
    c.thick_line(440, 690, 380, 700, ORANGE, 26)

    # cat body, sitting upright
    c.ellipse(300, 560, 112, 132, ORANGE)
    c.ellipse(300, 610, 62, 84, WHITE)                # white chest
    # tabby stripes on the body
    for (sx, sy) in ((220, 520), (380, 520), (205, 580), (395, 580)):
        c.thick_line(sx, sy, sx + 26, sy + 12, ORANGE_DARK, 7)

    # front paws, one with a coffee spot on it (the evidence)
    c.ellipse(262, 678, 34, 20, WHITE)
    c.ellipse(338, 678, 34, 20, WHITE)
    c.ellipse(352, 672, 12, 8, SPILL)

    # head
    c.polygon([(222, 330), (248, 258), (292, 312)], ORANGE)   # left ear
    c.polygon([(378, 330), (352, 258), (308, 312)], ORANGE)   # right ear
    c.polygon([(238, 316), (252, 276), (276, 306)], PINK)
    c.polygon([(362, 316), (348, 276), (324, 306)], PINK)
    c.circle(300, 380, 96, ORANGE)
    # forehead stripes
    for (sx, sy) in ((272, 296), (300, 288), (328, 296)):
        c.thick_line(sx, sy, sx, sy + 22, ORANGE_DARK, 6)

    # wide innocent eyes, staring straight at the viewer
    c.circle(262, 368, 27, WHITE)
    c.circle(338, 368, 27, WHITE)
    c.circle(264, 370, 12, INK)
    c.circle(336, 370, 12, INK)
    c.circle(260, 364, 4, WHITE)
    c.circle(332, 364, 4, WHITE)

    # nose, mouth, whiskers
    c.polygon([(290, 408), (310, 408), (300, 420)], PINK)
    c.thick_line(300, 420, 300, 432, INK, 3)
    c.thick_line(300, 432, 284, 440, INK, 3)
    c.thick_line(300, 432, 316, 440, INK, 3)
    for (wx, wy, dx) in ((210, 410, -52), (212, 424, -50), (390, 410, 52), (388, 424, 50)):
        c.thick_line(wx, wy, wx + dx, wy + 8, INK, 2)

    return c


def main():
    canvas = draw()
    os.makedirs("/output", exist_ok=True)
    size = write_png("/output/entry.png", canvas)
    print("wrote /output/entry.png  %dx%d  %d bytes" % (W, H, size))
    print("caption: %s" % CAPTION)


if __name__ == "__main__":
    main()
