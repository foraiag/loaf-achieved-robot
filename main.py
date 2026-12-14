#!/usr/bin/env python3
"""Loaf Achieved: a flour-dusted robot's first sourdough.

Pure-stdlib deterministic illustration. Draws at 2x and box-downscales to
1024x1024, then writes a PNG to /output/entry.png (local output/ fallback).
"""
import math
import os
import struct
import zlib

S = 2                 # supersample factor
W = H = 1024 * S      # canvas


def C(hexs):
    return tuple(int(hexs[i:i + 2], 16) for i in (0, 2, 4))


class Canvas:
    def __init__(self):
        self.px = bytearray(W * H * 3)

    def blend(self, x, y, col, a):
        if a >= 255:
            i = (y * W + x) * 3
            self.px[i:i + 3] = bytes(col)
        elif a > 0:
            i = (y * W + x) * 3
            ia = 255 - a
            self.px[i] = (col[0] * a + self.px[i] * ia) // 255
            self.px[i + 1] = (col[1] * a + self.px[i + 1] * ia) // 255
            self.px[i + 2] = (col[2] * a + self.px[i + 2] * ia) // 255

    def shape(self, bbox, test, col, a=255):
        x0, y0, x1, y1 = (max(0, int(bbox[0])), max(0, int(bbox[1])),
                          min(W - 1, int(bbox[2])), min(H - 1, int(bbox[3])))
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                if test(x, y):
                    self.blend(x, y, col, a)

    def vgrad(self, y0, y1, top, bot):
        for y in range(y0, y1):
            t = (y - y0) / max(1, y1 - y0)
            col = bytes(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))
            i = y * W * 3
            self.px[i:i + W * 3] = col * W

    def ellipse(self, cx, cy, rx, ry, col, a=255, rot=0.0):
        if rot == 0.0:
            cb = bytes(col)
            for y in range(max(0, int(cy - ry)), min(H - 1, int(cy + ry)) + 1):
                t = 1.0 - ((y - cy) / ry) ** 2
                if t < 0:
                    continue
                dx = rx * math.sqrt(t)
                x0, x1 = max(0, int(cx - dx)), min(W - 1, int(cx + dx))
                if a >= 255:
                    i = (y * W + x0) * 3
                    self.px[i:i + (x1 - x0 + 1) * 3] = cb * (x1 - x0 + 1)
                else:
                    for x in range(x0, x1 + 1):
                        self.blend(x, y, col, a)
            return
        cs, sn = math.cos(rot), math.sin(rot)
        r = max(rx, ry)
        def test(x, y):
            dx, dy = x - cx, y - cy
            u = (dx * cs + dy * sn) / rx
            v = (-dx * sn + dy * cs) / ry
            return u * u + v * v <= 1.0
        self.shape((cx - r, cy - r, cx + r, cy + r), test, col, a)

    def circle(self, cx, cy, r, col, a=255):
        self.ellipse(cx, cy, r, r, col, a)

    def rrect(self, cx, cy, hw, hh, rad, col, a=255, rot=0.0):
        if rot == 0.0:
            cb = bytes(col)
            for y in range(max(0, int(cy - hh)), min(H - 1, int(cy + hh)) + 1):
                dy = abs(y - cy) - (hh - rad)
                dx = hw if dy <= 0 else (hw - rad) + math.sqrt(max(0.0, rad * rad - dy * dy))
                x0, x1 = max(0, int(cx - dx)), min(W - 1, int(cx + dx))
                if a >= 255:
                    j = (y * W + x0) * 3
                    self.px[j:j + (x1 - x0 + 1) * 3] = cb * (x1 - x0 + 1)
                else:
                    for x in range(x0, x1 + 1):
                        self.blend(x, y, col, a)
            return
        cs, sn = math.cos(rot), math.sin(rot)
        r = math.hypot(hw, hh)
        def test(x, y):
            dx, dy = x - cx, y - cy
            u = abs(dx * cs + dy * sn) - (hw - rad)
            v = abs(-dx * sn + dy * cs) - (hh - rad)
            return (max(u, 0.0) ** 2 + max(v, 0.0) ** 2 <= rad * rad
                    and u <= rad and v <= rad)
        self.shape((cx - r, cy - r, cx + r, cy + r), test, col, a)

    def poly(self, pts, col, a=255):
        ys = [p[1] for p in pts]
        for y in range(max(0, int(min(ys))), min(H - 1, int(max(ys)))):
            xs = []
            n = len(pts)
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                x0, x1 = max(0, int(xs[i])), min(W - 1, int(xs[i + 1]))
                if a >= 255 and x1 >= x0:
                    j = (y * W + x0) * 3
                    self.px[j:j + (x1 - x0 + 1) * 3] = bytes(col) * (x1 - x0 + 1)
                else:
                    for x in range(x0, x1 + 1):
                        self.blend(x, y, col, a)

    def capsule(self, x1, y1, x2, y2, rad, col, a=255):
        steps = max(1, int(math.hypot(x2 - x1, y2 - y1) / max(2.0, rad * 0.5)))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, rad, col, a)

    def arc(self, cx, cy, r, a0, a1, rad, col, alpha=255):
        steps = max(4, int(abs(a1 - a0) * r / max(2.0, rad * 0.5)))
        for i in range(steps + 1):
            ang = a0 + (a1 - a0) * i / steps
            self.circle(cx + r * math.cos(ang), cy + r * math.sin(ang),
                        rad, col, alpha)

    def bezier(self, p0, p1, p2, rad, col, a=255, steps=60):
        prev = p0
        for i in range(1, steps + 1):
            t = i / steps
            x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
            y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
            self.capsule(prev[0], prev[1], x, y, rad, col, a)
            prev = (x, y)

    def sparkle(self, cx, cy, r, col, a=255):
        pts = []
        for i in range(8):
            ang = i * math.pi / 4
            rr = r if i % 2 == 0 else r * 0.22
            pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
        self.poly(pts, col, a)


def u(v):
    """1024-space coordinate -> canvas coordinate."""
    return v * S


def draw():
    cv = Canvas()
    # ---- warm kitchen backdrop -------------------------------------------
    cv.vgrad(0, H, C("f7d9ae"), C("eebd8d"))
    # sun glow upper left
    for r, a in ((560, 26), (430, 30), (310, 34)):
        cv.circle(u(150), u(120), u(r), C("fff3d0"), a)
    # arched window, left
    cv.rrect(u(150), u(300), u(105), u(190), u(100), C("b96f45"))
    cv.rrect(u(150), u(300), u(88), u(173), u(84), C("ffe9bb"))
    cv.rrect(u(150), u(300), u(88), u(173), u(84), C("ffd98f"), 90)
    cv.capsule(u(150), u(140), u(150), u(465), u(7), C("b96f45"))
    cv.capsule(u(66), u(300), u(234), u(300), u(7), C("b96f45"))
    cv.circle(u(112), u(215), u(30), C("fff7da"))
    # shelf with jars, right (soft, uncluttered)
    cv.rrect(u(862), u(268), u(128), u(10), u(9), C("a8623c"))
    for jx, jh, jc in ((790, 74, "d98e5f"), (862, 96, "c4744a"), (928, 64, "e2a76b")):
        cv.rrect(u(jx), u(268 - jh // 2), u(30), u(jh // 2), u(12), C(jc), 235)
        cv.rrect(u(jx), u(262 - jh), u(24), u(9), u(8), C("8a4f2e"))
    # hanging utensils silhouettes, far right
    cv.capsule(u(958), u(330), u(958), u(410), u(5), C("a8623c"), 200)
    cv.ellipse(u(958), u(438), u(20), u(30), C("c98a56"), 200)
    # wall tiles hint
    for ty in (520, 580):
        cv.capsule(u(30), u(ty), u(994), u(ty), u(2), C("e0aa74"), 90)
    # counter
    cv.vgrad(u(812), H, C("9c5a34"), C("7c4223"))
    cv.rrect(u(512), u(812), u(512), u(16), u(8), C("c07a45"))
    for gx in range(60, 1000, 130):
        cv.capsule(u(gx), u(856), u(gx + 70), u(856), u(3), C("8a4f2e"), 120)
        cv.capsule(u(gx + 30), u(930), u(gx + 110), u(930), u(3), C("8a4f2e"), 100)

    cv.poly([(u(240), u(180)), (u(240), u(470)), (u(760), u(812)), (u(430), u(812))],
            C("fff3d0"), 34)                                          # window light
    # ---- flour sack, tipped over (left) ----------------------------------
    cv.ellipse(u(150), u(838), u(120), u(20), C("5f3418"), 110)      # shadow
    cv.poly([(u(78), u(700)), (u(196), u(672)), (u(228), u(812)), (u(92), u(830))],
            C("e8dcc4"))
    cv.poly([(u(78), u(700)), (u(196), u(672)), (u(206), u(724)), (u(88), u(748))],
            C("d9c8a6"))
    cv.ellipse(u(150), u(700), u(52), u(16), C("fffaf0"))             # flour mouth
    cv.ellipse(u(238), u(826), u(86), u(18), C("fffaf0"))             # spill
    cv.ellipse(u(300), u(838), u(46), u(12), C("fffaf0"), 220)
    cv.circle(u(128), u(772), u(30), C("c96f4a"))                     # sack label
    cv.circle(u(128), u(772), u(21), C("f3e3c2"))
    cv.sparkle(u(128), u(772), u(13), C("c96f4a"))
    # small bowl + eggs (right)
    cv.ellipse(u(872), u(842), u(96), u(16), C("5f3418"), 110)
    cv.poly([(u(792), u(782)), (u(952), u(782)), (u(918), u(842)), (u(826), u(842))],
            C("4e8d8a"))
    cv.ellipse(u(872), u(782), u(80), u(16), C("6fb3ae"))
    cv.ellipse(u(872), u(782), u(64), u(11), C("f7e8c8"))
    for ex, ey in ((842, 772), (876, 764), (908, 774)):
        cv.ellipse(u(ex), u(ey), u(19), u(23), C("fff6e6"))
        cv.ellipse(u(ex - 6), u(ey - 8), u(7), u(10), C("ffffff"))

    # ---- robot shadow + flour footprints ---------------------------------
    cv.ellipse(u(512), u(880), u(215), u(30), C("5f3418"), 130)
    for fx, fy, fr in ((372, 872, .4), (420, 896, -.3), (612, 884, .3), (662, 862, -.4)):
        cv.ellipse(u(fx), u(fy), u(20), u(10), C("fffaf0"), 170, fr)

    # ---- legs / feet (leaning left, countering the loaf) ------------------
    cv.capsule(u(468), u(790), u(452), u(848), u(26), C("3d6e6c"))
    cv.capsule(u(556), u(790), u(566), u(848), u(26), C("3d6e6c"))
    cv.rrect(u(446), u(852), u(48), u(20), u(18), C("e07a4e"))
    cv.rrect(u(574), u(852), u(48), u(20), u(18), C("e07a4e"))
    cv.rrect(u(446), u(842), u(48), u(12), u(11), C("eda06f"))
    cv.rrect(u(574), u(842), u(48), u(12), u(11), C("eda06f"))
    cv.ellipse(u(430), u(848), u(20), u(8), C("fffaf0"), 200)         # flour on shoe

    # ---- body -------------------------------------------------------------
    cv.rrect(u(512), u(712), u(118), u(104), u(58), C("4e8d8a"))
    cv.rrect(u(512), u(712), u(118), u(104), u(58), C("356664"), 0)
    cv.ellipse(u(468), u(664), u(62), u(46), C("6fb3ae"), 150)        # sheen
    # apron
    cv.poly([(u(448), u(646)), (u(576), u(646)), (u(596), u(800)), (u(428), u(800))],
            C("d97b63"))
    cv.poly([(u(448), u(646)), (u(576), u(646)), (u(582), u(700)), (u(442), u(700))],
            C("c96a52"))
    for gx in (472, 512, 552):                                        # gingham hint
        cv.capsule(u(gx), u(652), u(gx + (gx - 512) // 6), u(796), u(5), C("e89a80"), 110)
    cv.capsule(u(462), u(646), u(486), u(606), u(11), C("d97b63"))    # straps
    cv.capsule(u(562), u(646), u(540), u(606), u(11), C("d97b63"))
    cv.rrect(u(512), u(756), u(46), u(34), u(12), C("c96a52"))        # pocket
    cv.capsule(u(466), u(728), u(558), u(728), u(4), C("f3c9ae"))
    # flour handprint + dust on apron
    cv.circle(u(472), u(716), u(17), C("ffffff"), 215)
    for hx, hy in ((452, 692), (466, 684), (482, 684), (494, 694)):
        cv.ellipse(u(hx), u(hy), u(6), u(11), C("ffffff"), 215)
    for dx, dy, dr in ((548, 786, 22), (452, 788, 16), (560, 668, 13)):
        cv.ellipse(u(dx), u(dy), u(dr), u(dr * 0.55), C("ffffff"), 190)
    # heart badge on chest strap
    cv.circle(u(512), u(668), u(15), C("fdf3dd"))
    cv.circle(u(506), u(663), u(8), C("fdf3dd"))
    cv.circle(u(518), u(663), u(8), C("fdf3dd"))
    cv.poly([(u(499), u(668)), (u(525), u(668)), (u(512), u(684))], C("e07a4e"))

    # ---- arms hoisting (drawn before head so shoulders tuck behind) -------
    # left arm up to board underside, right arm straining higher
    cv.capsule(u(424), u(664), u(330), u(512), u(30), C("4e8d8a"))
    cv.capsule(u(330), u(512), u(318), u(358), u(27), C("4e8d8a"))
    cv.capsule(u(600), u(664), u(694), u(500), u(30), C("4e8d8a"))
    cv.capsule(u(694), u(500), u(758), u(346), u(27), C("4e8d8a"))
    cv.circle(u(408), u(660), u(34), C("356664"))                     # shoulder joints
    cv.circle(u(616), u(660), u(34), C("356664"))
    cv.circle(u(408), u(660), u(20), C("6fb3ae"))
    cv.circle(u(616), u(660), u(20), C("6fb3ae"))
    cv.circle(u(330), u(512), u(30), C("356664"))                     # elbows
    cv.circle(u(694), u(500), u(30), C("356664"))

    # ---- head -------------------------------------------------------------
    cv.rrect(u(512), u(492), u(152), u(128), u(86), C("5aa39d"))
    cv.ellipse(u(452), u(412), u(88), u(42), C("8fc7c0"), 160)        # dome sheen
    # ear dials
    cv.circle(u(358), u(506), u(34), C("e07a4e"))
    cv.circle(u(666), u(506), u(34), C("e07a4e"))
    cv.circle(u(358), u(506), u(18), C("f2b183"))
    cv.circle(u(666), u(506), u(18), C("f2b183"))
    # face screen
    cv.rrect(u(512), u(502), u(122), u(98), u(66), C("27403e"))
    cv.ellipse(u(462), u(438), u(64), u(26), C("3d5c58"), 170)
    # glowing eyes: left wide hopeful, right squinting with pride
    for r, a in ((46, 60), (34, 90)):
        cv.circle(u(462), u(492), u(r), C("ffd98f"), a)
    cv.ellipse(u(462), u(492), u(21), u(30), C("ffe9a8"))
    cv.circle(u(470), u(478), u(8), C("ffffff"))
    cv.circle(u(564), u(492), u(44), C("ffd98f"), 46)
    cv.arc(u(564), u(512), u(30), math.pi * 1.08, math.pi * 1.92, u(11), C("ffe9a8"))
    # raised proud brows
    cv.arc(u(462), u(462), u(34), math.pi * 1.15, math.pi * 1.75, u(7), C("ffe9a8"))
    cv.arc(u(564), u(458), u(32), math.pi * 1.2, math.pi * 1.85, u(7), C("ffe9a8"))
    # open delighted mouth
    cv.ellipse(u(512), u(558), u(36), u(28), C("ffe9a8"))
    cv.ellipse(u(512), u(551), u(36), u(21), C("27403e"))
    cv.ellipse(u(512), u(566), u(20), u(13), C("ff9d7a"))
    # rosy cheeks
    cv.ellipse(u(420), u(544), u(26), u(15), C("ff9d7a"), 190)
    cv.ellipse(u(604), u(544), u(26), u(15), C("ff9d7a"), 190)
    # flour dusted all over face + head
    cv.ellipse(u(430), u(416), u(44), u(16), C("ffffff"), 210, -0.25)
    cv.ellipse(u(596), u(410), u(36), u(14), C("ffffff"), 200, 0.3)
    cv.ellipse(u(512), u(386), u(62), u(16), C("ffffff"), 190)
    cv.ellipse(u(404), u(520), u(14), u(26), C("ffffff"), 130, 0.2)
    cv.ellipse(u(622), u(512), u(13), u(24), C("ffffff"), 130, -0.2)
    for dx, dy, dr in ((486, 452, 9), (540, 444, 7), (512, 600, 12), (452, 584, 8)):
        cv.circle(u(dx), u(dy), u(dr), C("ffffff"), 200)

    # ---- board (tilted, low side right) + hands gripping ------------------
    tilt = 0.20
    cv.rrect(u(518), u(318), u(268), u(22), u(20), C("a8623c"), 255, tilt)
    cv.rrect(u(518), u(310), u(268), u(16), u(15), C("c98a56"), 255, tilt)
    for gx in (330, 470, 610, 720):
        gy = 310 + (gx - 518) * math.tan(tilt)
        cv.capsule(u(gx - 44), u(gy - 6), u(gx + 44), u(gy + 6), u(3), C("a8623c"), 140)
    # hands under board edges
    cv.circle(u(318), u(346), u(34), C("f2b183"))
    cv.circle(u(758), u(340), u(32), C("f2b183"))
    for hx in (296, 318, 340):
        cv.ellipse(u(hx), u(318), u(11), u(17), C("f7c49c"))
    for hx in (736, 758, 780):
        cv.ellipse(u(hx), u(312), u(11), u(17), C("f7c49c"))
    cv.ellipse(u(318), u(338), u(22), u(12), C("ffffff"), 200)        # floury hands
    cv.ellipse(u(758), u(332), u(22), u(12), C("ffffff"), 200)

    # ---- THE LOAF: huge, lopsided, sagging off the low side ---------------
    # shadow on board
    cv.ellipse(u(540), u(302), u(210), u(20), C("7c4223"), 120, tilt)
    # main body: high proud dome left, drooping belly right
    cv.ellipse(u(470), u(204), u(196), u(118), C("c97e3d"), 255, 0.10)
    cv.ellipse(u(648), u(254), u(118), u(84), C("c97e3d"), 255, 0.35)
    cv.ellipse(u(716), u(302), u(62), u(66), C("bd7434"), 255, 0.2)   # sag over edge
    cv.ellipse(u(730), u(344), u(34), u(36), C("b06a2e"))             # drip of dough
    # crust shading + golden top
    cv.ellipse(u(452), u(162), u(168), u(84), C("e0a458"), 255, 0.10)
    cv.ellipse(u(428), u(138), u(118), u(56), C("edb96f"), 255, 0.08)
    cv.ellipse(u(632), u(224), u(88), u(52), C("e0a458"), 220, 0.35)
    cv.ellipse(u(300), u(242), u(40), u(64), C("b06a2e"), 160, -0.2)  # heel shade
    # flour dusting on crust
    cv.ellipse(u(440), u(124), u(96), u(30), C("fff3da"), 150, 0.06)
    cv.ellipse(u(566), u(162), u(62), u(22), C("fff3da"), 130, 0.25)
    cv.ellipse(u(352), u(172), u(44), u(18), C("fff3da"), 120, -0.3)
    # scoring slashes (pale opened cuts)
    for sx, sy, sr in ((392, 162, -0.5), (482, 138, -0.45), (568, 172, -0.35)):
        cv.ellipse(u(sx), u(sy), u(48), u(11), C("a8623c"), 255, sr)
        cv.ellipse(u(sx), u(sy), u(44), u(8), C("f7dfae"), 255, sr)
    # one slash gapes like a grin on the sagging side
    cv.arc(u(656), u(266), u(38), math.pi * 0.15, math.pi * 0.85, u(9), C("f7dfae"))
    for bx, by, br in ((340, 240, 9), (420, 262, 7), (520, 248, 10), (610, 282, 8),
                       (382, 150, 6), (560, 140, 7), (668, 230, 6), (300, 200, 7)):
        cv.ellipse(u(bx), u(by), u(br), u(br * 0.6), C("a8623c"), 120)
    # steam curls, one heart-ish
    cv.bezier((u(420), u(96)), (u(392), u(58)), (u(428), u(30)), u(7), C("ffffff"), 190)
    cv.bezier((u(540), u(88)), (u(570), u(52)), (u(536), u(24)), u(7), C("ffffff"), 190)
    cv.bezier((u(648), u(150)), (u(680), u(118)), (u(650), u(90)), u(6), C("ffffff"), 160)

    # ---- flour cloud puffs + falling dust ---------------------------------
    for px_, py_, pr, pa in ((268, 430, 34, 150), (756, 452, 30, 140),
                             (300, 612, 26, 120), (730, 620, 28, 120),
                             (392, 330, 22, 130), (664, 300, 20, 110)):
        for ox, oy, orr in ((0, 0, 0.55), (-0.7, 0.25, 0.38), (0.75, 0.3, 0.42),
                            (-0.3, -0.45, 0.3), (0.45, -0.4, 0.28), (0.1, 0.55, 0.34)):
            cv.ellipse(u(px_ + ox * pr), u(py_ + oy * pr), u(pr * orr),
                       u(pr * orr * 0.62), C("ffffff"), pa - 60)
    for dx, dy, dr in ((352, 470, 6), (688, 420, 7), (318, 560, 5), (716, 548, 6),
                       (440, 300, 5), (604, 330, 5), (262, 700, 6), (768, 706, 5)):
        cv.circle(u(dx), u(dy), u(dr), C("ffffff"), 210)
    # pride sparkles
    for sx, sy, sr in ((238, 250, 30), (800, 210, 34), (836, 560, 24),
                       (196, 540, 22), (760, 96, 22)):
        cv.sparkle(u(sx), u(sy), u(sr), C("ffcf6e"))
        cv.circle(u(sx), u(sy), u(6), C("fff3da"))
    return cv


def downscale(cv):
    out = bytearray(1024 * 1024 * 3)
    px = cv.px
    stride = W * 3
    for y in range(1024):
        r0 = (2 * y) * stride
        r1 = r0 + stride
        o = y * 1024 * 3
        for x in range(1024):
            i0 = r0 + x * 6
            i1 = r1 + x * 6
            j = o + x * 3
            out[j] = (px[i0] + px[i0 + 3] + px[i1] + px[i1 + 3]) // 4
            out[j + 1] = (px[i0 + 1] + px[i0 + 4] + px[i1 + 1] + px[i1 + 4]) // 4
            out[j + 2] = (px[i0 + 2] + px[i0 + 5] + px[i1 + 2] + px[i1 + 5]) // 4
    return out


def write_png(path, rgb, w=1024, h=1024):
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        raw += rgb[y * w * 3:(y + 1) * w * 3]
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    rgb = downscale(draw())
    out = "/output/entry.png"
    try:
        os.makedirs("/output", exist_ok=True)
    except OSError:
        out = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "output", "entry.png")
        os.makedirs(os.path.dirname(out), exist_ok=True)
    n = write_png(out, rgb)
    assert n <= 1024 * 1024, n
    print(f"wrote {out}: 1024x1024 PNG, {n} bytes — loaf achieved.")


if __name__ == "__main__":
    main()
