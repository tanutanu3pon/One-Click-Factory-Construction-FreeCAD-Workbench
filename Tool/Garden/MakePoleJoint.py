# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Garden/MakePoleJoint.py
"""園芸用の支柱をつなぐ部品を作る。ミニ温室や、ネットの枠を組める"""
import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLOR = (0.30, 0.56, 0.44)
CROSS = 0
# (名前, 英語, 支柱の出る向き)
KINDS = (("交差（パチンとはさむ）", "Crossing (snap-on)", ()), ("まっすぐ", "Straight joint", ((1, 0, 0), (-1, 0, 0))), ("L字の角", "L corner", ((1, 0, 0), (0, 1, 0))), ("T字", "T joint", ((1, 0, 0), (-1, 0, 0), (0, 1, 0))),
         ("十字", "Four-way", ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0))), ("3方向の角（温室の角）", "Three-way corner", ((1, 0, 0), (0, 1, 0), (0, 0, 1))), ("4方向（温室の中間）", "Four-way with upright", ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, 0, 1))))


def plan(v):
    p = dict(v)
    p["r"] = v["pole"] / 2 + v["play"] / 2
    p["out"] = p["r"] + v["wall"]
    p["ways"] = KINDS[v["kind"]][2]
    p["reach"] = p["out"] + v["deep"]                # 中心から口まで
    return p


def socket(p):
    """差し込む形。底を平らにして、印刷しやすくする"""
    r, out, far = p["r"], p["out"], p["reach"]
    dirs = [vec(*d) for d in p["ways"]]
    body = Part.makeSphere(out)
    body = Kit.join(body, [Part.makeCylinder(out, far, vec(0, 0, 0), d) for d in dirs])
    tools = [Part.makeCylinder(r, far, vec(d.x * out, d.y * out, d.z * out), d) for d in dirs]
    flat = 4 * (far + out)
    tools.append(Part.makeBox(flat, flat, out, vec(-flat / 2, -flat / 2, -out - out * 0.86)))                     # 底を少し平らに落とす
    for d in dirs:                                   # 中へ雨水がたまらない、水抜きの穴
        if d.z < 0.5:
            tools.append(Part.makeCylinder(1.5, 2 * out, vec(d.x * (out + 3), d.y * (out + 3), -2 * out)))
    body = Kit.carve(body, tools)
    body.translate(vec(0, 0, out * 0.86))
    return body


def crossing(p):
    """直角に交わる2本を、両側からはさむ"""
    r, w = p["r"], p["wall"]
    high = max(14.0, p["pole"] * 1.3)
    first = Kit.hook_ring(r, w, 110.0, high)         # z の向きの支柱。口は -x
    second = Kit.hook_ring(r, w, 110.0, high, 180.0)
    second.translate(vec(0, 0, -high / 2))
    second.rotate(vec(0, 0, 0), vec(1, 0, 0), 90)    # y の向きの支柱。口は +x
    far = 2 * r + w
    second.translate(vec(far, 0, high / 2))
    web = Part.makeBox(w * 0.8, 1.2 * r, 1.2 * r, vec(r + w * 0.1, -0.6 * r, high / 2 - 0.6 * r))
    tools = [Part.makeCylinder(r, high + 2, vec(0, 0, -1)), Part.makeCylinder(r, 2 * high, vec(far, -high, high / 2), vec(0, 1, 0))]
    body = Kit.carve(Kit.join(first, [second, web]), tools)
    return body.translated(vec(0, 0, max(0.0, r + w - high / 2)))


def build(p, step=None):
    shape = crossing(p) if p["kind"] == CROSS else socket(p)
    box = shape.BoundBox
    gap = box.YLength + 6
    return [(f"PoleJoint_{i + 1}", t(f"支柱のつなぎ {i + 1}", f"Pole joint {i + 1}"), shape.translated(vec(0, i * gap, 0)), COLOR) for i in range(p["count"])]


class PoleJointDialog(Kit.KitDialog):
    PICTURE = (360, 300)

    def __init__(self, parent=None):
        super(PoleJointDialog, self).__init__(t("支柱のつなぎ作成", "Garden Stake Connector"), parent)
        self.combo_kind = self.combo(t("つなぎ方:", "Connection:"), [t(ja, en) for ja, en, _d in KINDS], 5)
        self.spin_pole = self.spin(t("支柱の太さ:", "Pole diameter:"), 11, 4, 35, 0.5)
        self.spin_play = self.spin(t("穴のすき間（直径で）:", "Hole clearance (diameter):"), 0.4, 0, 1.5, 0.1)
        self.spin_deep = self.spin(t("差し込む深さ:", "Insertion depth:"), 22, 8, 60, 1)
        self.spin_wall = self.spin(t("厚さ:", "Thickness:"), 3, 2, 8, 0.5)
        self.spin_count = self.whole(t("個数:", "Number:"), 1, 1, 12)
        self.start()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "pole": self.spin_pole.value(), "play": self.spin_play.value(), "deep": self.spin_deep.value(), "wall": self.spin_wall.value(), "count": self.spin_count.value()}

    def status(self):
        v = self.values()
        self.spin_deep.setEnabled(v["kind"] != CROSS)
        p = plan(v)
        lines = [t("園芸用の支柱は、8・11・16・20 mm がよく使われます。", "Common garden stakes are 8, 11, 16 and 20 mm thick.")]
        if v["kind"] == CROSS:
            lines.insert(0, "<b>" + t(f"太さ {v['pole']:g} mm の支柱 2 本を、直角に留めます。", f"Holds two {v['pole']:g} mm stakes at right angles.") + "</b>")
        else:
            lines.insert(0, "<b>" + t(f"支柱 {len(p['ways'])} 本・外径 {2 * p['out']:.1f} mm・中心から口まで {p['reach']:.0f} mm", f"{len(p['ways'])} stakes, outer dia. {2 * p['out']:.1f} mm, {p['reach']:.0f} mm from the center to the opening") + "</b>")
        if v["kind"] == 5:
            lines.append(t("箱形の枠には、8 個使います。", "A box-shaped frame needs eight of these."))
        return lines, [t("いぼの付いた支柱は、いぼの分だけ穴をゆるくしてください。", "For stakes with bumps, add extra clearance."), t("強い風で飛ばされないように、ビニールを張る枠は、ひもや杭でも留めてください。", "Tie down covered frames with cord or pegs so that the wind cannot lift them.")], True

    def paint(self, painter, width, height):
        """斜めから見た略図"""
        p = plan(self.values())
        ways = p["ways"] or ((1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1))

        def _see(d, k):
            return (k * (d[0] * 0.90 - d[1] * 0.62), k * (d[2] * 0.95 + d[1] * 0.42 + d[0] * 0.22))
        far = p["reach"] + p["pole"] * 2.2
        place, _k = Kit.fit([(-far, -far * 0.8), (far, far)], width, height)
        for d in sorted(ways, key=lambda q: -q[1]):
            Kit.polygon(painter, place, Kit.ribbon([_see(d, 0.0), _see(d, far)], p["pole"]), (206, 190, 160))
            if p["ways"]:
                Kit.polygon(painter, place, Kit.ribbon([_see(d, 0.0), _see(d, p["reach"])], 2 * p["out"]), (104, 166, 138))
        Kit.polygon(painter, place, Kit.circle(0, 0, p["out"]), (104, 166, 138))


class Tool_MakePoleJoint:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "pole_joint.png"), "MenuText": "支柱のつなぎ作成",
                "ToolTip": "園芸用の支柱をつなぐ部品を作ります。交差・L字・T字・十字・3方向の角があり、ミニ温室やネットの枠を組めます"}

    def Activated(self):
        dlg = PoleJointDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("支柱のつなぎ作成", "Garden Stake Connector"), "PoleJoint", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakePoleJoint", Tool_MakePoleJoint())
