# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Beauty/MakeBrowStencil.py
"""眉を描くときの型紙（テンプレート）を作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLOR = (0.95, 0.86, 0.78)
# (名前, 英語, 山の高さ, 山の位置, 眉頭の太さ, 眉尻の下がり)。長さを 1 としたときの割合
STYLES = (("まっすぐ", "Straight", 0.035, 0.55, 0.150, 0.03), ("自然なアーチ", "Natural arch", 0.090, 0.62, 0.150, 0.04), ("高いアーチ", "High arch", 0.150, 0.66, 0.135, 0.05), ("丸い", "Rounded", 0.120, 0.48, 0.145, 0.06), ("太め", "Bold", 0.070, 0.60, 0.210, 0.03))


def brow(style, long, thick, n=28):
    """眉の輪郭。眉頭が原点、眉尻が +x"""
    _ja, _en, peak, at, head, drop = STYLES[style]
    head *= thick / 100

    def _mid(x):                                     # 眉の中心の線
        if x < at:
            return peak * math.sin(math.pi / 2 * x / at)
        f = (x - at) / (1 - at)
        return peak * math.cos(math.pi / 2 * f) - drop * f

    def _half(x):                                    # 太さの半分。眉尻へ細くなる
        f = max(0.0, (x - 0.45) / 0.55)
        return head / 2 * (1 - 0.94 * f ** 1.3)
    top, low = [], []
    for i in range(n + 1):
        x = i / n
        k = min(1.0, 0.62 + 0.38 * math.sin(math.pi / 2 * min(1.0, x / 0.08)))             # 眉頭の角を丸める
        top.append((x * long, (_mid(x) + _half(x) * k) * long))
        low.append((x * long, (_mid(x) - _half(x) * k) * long))
    return low + top[::-1]


def plan(v):
    p = dict(v)
    p["size"] = (v["long"] + 2 * v["edge"], v["long"] * 0.42 + 2 * v["edge"])
    return p


def sheet(p, style, side):
    """1枚の型紙。side: 1 = 右へ伸びる眉、-1 = 反対側"""
    w, d = p["size"]
    ring = [(x - p["long"] / 2, y - p["long"] * 0.02) for x, y in brow(style, p["long"], p["thick"])]
    body = Kit.slab(-w / 2, -d / 2, w, d, p["sheet"], 6)
    grip = Kit.slab(w / 2 - 8, -7, 24, 14, p["sheet"], 6)
    tools = [Kit.plate(ring, p["sheet"] + 2, -1), Part.makeCylinder(2.2, p["sheet"] + 2, vec(w / 2 + 9, 0, -1))]
    for s in (-1, 1):                                # 眉頭の位置を、鼻筋に合わせるための切り込み
        x = -p["long"] / 2
        notch = [(x - 1.2, s * (d / 2 + 0.5)), (x + 1.2, s * (d / 2 + 0.5)), (x, s * (d / 2 - 3))]
        tools.append(Kit.plate(notch if s > 0 else notch[::-1], p["sheet"] + 2, -1))
    body = Kit.carve(Kit.join(body, [grip]), tools)
    return body if side > 0 else body.mirror(vec(0, 0, 0), vec(1, 0, 0))


def build(p, step=None):
    w, d = p["size"]
    styles = range(len(STYLES)) if p["all"] else [p["style"]]
    out = []
    for j, style in enumerate(styles):
        name = t(*STYLES[style][:2])
        for i, side in enumerate((-1, 1)):
            one = sheet(p, style, side)
            one.translate(vec(side * (w / 2 + 3), -j * (d + 4), 0))
            out.append((f"BrowStencil_{2 * j + i + 1}", t(f"{name}（{'右' if side < 0 else '左'}）", f"{name} ({'right' if side < 0 else 'left'})"), one, COLOR))
    return out


class BrowStencilDialog(Kit.KitDialog):
    PICTURE = (460, 200)

    def __init__(self, parent=None):
        super(BrowStencilDialog, self).__init__(t("眉テンプレート作成", "Eyebrow Stencil"), parent)
        self.combo_style = self.combo(t("眉の形:", "Brow shape:"), [t(s[0], s[1]) for s in STYLES], 1)
        self.chk_all = self.check(t("5種類をまとめて作る", "Make all five shapes"))
        self.spin_long = self.spin(t("眉の長さ:", "Brow length:"), 52, 35, 75, 1)
        self.spin_thick = self.spin(t("眉の太さ:", "Brow thickness:"), 100, 50, 180, 5, " %", 0)
        self.spin_edge = self.spin(t("まわりの幅:", "Margin:"), 8, 5, 20, 1)
        self.spin_sheet = self.spin(t("型紙の厚さ:", "Sheet thickness:"), 0.8, 0.4, 2, 0.1)
        self.start()

    def values(self):
        return {"style": self.combo_style.currentIndex(), "all": self.chk_all.isChecked(), "long": self.spin_long.value(), "thick": self.spin_thick.value(), "edge": self.spin_edge.value(), "sheet": self.spin_sheet.value()}

    def status(self):
        v = self.values()
        self.combo_style.setEnabled(not v["all"])
        p = plan(v)
        lines = ["<b>" + t(f"左右 1 組・1 枚 {p['size'][0] + 16:.0f} × {p['size'][1]:.0f} mm", f"Left and right, {p['size'][0] + 16:.0f} x {p['size'][1]:.0f} mm each") + "</b>", t("三角の切り込みを、眉頭の位置（目頭のまっすぐ上）に合わせて当てます。", "Line up the small notches with the inner corner of the eye.")]
        notes = [t("顔に沿って曲がるように、TPU か、薄い PETG・PP で印刷します。", "Print in TPU, or thin PETG or PP, so that it bends to the face.")]
        if v["sheet"] > 1.2:
            notes.append(t("厚いと、顔に沿いにくくなります。", "A thick sheet does not follow the face well."))
        return lines, notes + [Kit.skin_note()], True

    def paint(self, painter, width, height):
        p = plan(self.values())
        w, d = p["size"]
        place, _k = Kit.fit([(-w - 20, -d / 2), (w + 20, d / 2)], width, height)
        ring = brow(p["style"], p["long"], p["thick"])
        for s in (-1, 1):
            c = s * (w / 2 + 2)
            Kit.polygon(painter, place, [(c + s * x, y) for x, y in Kit.box(w / 2 - 8, -7, w / 2 + 16, 7)], (244, 224, 206))
            Kit.polygon(painter, place, [(c + s * x, y) for x, y in Kit.box(-w / 2, -d / 2, w / 2, d / 2)], (244, 224, 206))
            Kit.polygon(painter, place, [(c + s * (x - p["long"] / 2), y - p["long"] * 0.02) for x, y in ring], (110, 78, 62))


class Tool_MakeBrowStencil:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "brow_stencil.png"), "MenuText": "眉テンプレート作成",
                "ToolTip": "眉を描くときの型紙を、左右1組で作ります。5種類の形から選び、長さと太さを自分に合わせられます"}

    def Activated(self):
        dlg = BrowStencilDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("眉テンプレート作成", "Eyebrow Stencil"), "BrowStencil", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeBrowStencil", Tool_MakeBrowStencil())
