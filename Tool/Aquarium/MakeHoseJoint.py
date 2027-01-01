# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Aquarium/MakeHoseJoint.py
"""水槽のホースのつなぎ手を作る。まっすぐ・レデューサー・L形・T形・Y形・十字・多分岐・止め栓"""
import math

import FreeCADGui
import Part

import Core.HoseKit as Hose
import Core.MakeKit as Kit
from Core.MakeKit import t, vec

STRAIGHT, REDUCER, ELBOW, TEE, WYE, CROSS, MANIFOLD, PLUG = range(8)
KINDS = (("まっすぐ", "Straight joint"), ("レデューサー（太さを変える）", "Reducer"), ("L形（90°）", "Elbow (90 degrees)"), ("T形の分岐", "Tee"), ("Y形の分岐", "Wye"), ("十字の分岐", "Cross fitting"),
         ("多分岐（1列に並べる）", "Manifold"), ("止め栓", "End plug"))
WITH_BRANCH = (REDUCER, TEE, WYE, CROSS, MANIFOLD)


def plan(v):
    """[(口, 根元の位置, 向きの角度), ...]。角度は正面（XZ面）で、右が 0°、上が 90°"""
    p = dict(v)
    a, b = Hose.Mouth(*v["main"], v["grip"]), Hose.Mouth(*v["branch"], v["grip"])
    kind = v["kind"]
    big = max(a.collar, b.collar)
    near = {STRAIGHT: 1.0, REDUCER: 1.0, PLUG: 1.0, WYE: big * 0.75 + 2.0}.get(kind, big + 2.5)
    p["near"], p["big"], p["pitch"] = near, big, 2 * b.collar + 4.0
    long = p["pitch"] * (v["count"] - 1)
    p["arms"] = {
        STRAIGHT: [(a, 0, 0), (a, 0, 180)], REDUCER: [(a, 0, 180), (b, 0, 0)], ELBOW: [(a, 0, 0), (a, 0, 90)], TEE: [(a, 0, 0), (a, 0, 180), (b, 0, 90)],
        WYE: [(a, 0, 270), (b, 0, 30), (b, 0, 150)], CROSS: [(a, 0, 0), (a, 0, 180), (b, 0, 90), (b, 0, 270)],
        MANIFOLD: [(a, -long / 2, 180)] + [(b, i * p["pitch"] - long / 2, 90) for i in range(v["count"])], PLUG: [(a, 0, 90)],
    }[kind]
    if kind == MANIFOLD and v["open"]:
        p["arms"].append((a, long / 2, 0))
    p["long"] = long
    return p


def ends(p):
    """それぞれの口の先の位置 (x, z)"""
    return [(x + Hose.reach(m, p["near"]) * math.cos(math.radians(a)), Hose.reach(m, p["near"]) * math.sin(math.radians(a))) for m, x, a in p["arms"]]


def build(p, step=None):
    solids, holes = [], []
    for n, (mouth, x, angle) in enumerate(p["arms"]):
        for shape, box in zip(Hose.arm(mouth, p["near"]), (solids, holes)):
            shape.rotate(vec(0, 0, 0), vec(0, 1, 0), 90 - angle)
            box.append(shape.translated(vec(x, 0, 0)))
        if step:
            step(10 + 50 * (n + 1) / len(p["arms"]))
    kind, a = p["kind"], p["arms"][0][0]
    if kind == PLUG:                                    # つまみになる円板。穴はあけない
        solids.append(Part.makeCylinder(a.collar + 2.0, 3.0, vec(0, 0, -2.0)))
        return Kit.join(solids[0], solids[1:])
    if kind == MANIFOLD:
        far = p["long"] / 2 + (0.0 if p["open"] else p["big"] * 0.5 + 2.0)
        solids.append(Part.makeCylinder(a.collar, p["long"] / 2 + far, vec(-p["long"] / 2, 0, 0), vec(1, 0, 0)))
        holes.append(Part.makeCylinder(a.bore, p["long"], vec(-p["long"] / 2, 0, 0), vec(1, 0, 0)))
        holes.append(Part.makeSphere(a.bore, vec(p["long"] / 2, 0, 0)))
    elif kind not in (STRAIGHT, REDUCER):
        solids.append(Part.makeSphere(p["big"]))        # 角のまるみ
        holes.append(Part.makeSphere(max(m.bore for m, _x, _a in p["arms"])))
    return Kit.carve(Kit.join(solids[0], solids[1:]), holes)


class HoseJointDialog(Kit.KitDialog):
    def __init__(self, parent=None):
        super(HoseJointDialog, self).__init__(t("ホースのつなぎ手作成", "Hose Joint"), parent)
        own = [t("自分で測った寸法", "My own measurements")]
        self.combo_kind = self.combo(t("種類:", "Type:"), [t(*k) for k in KINDS], TEE)
        self.combo_main = self.combo(t("元のホース:", "Main hose:"), Hose.tube_names() + own)
        self.spin_in = self.spin(t("内径:", "Inner diameter:"), 4.0, 3.0, 60.0, 0.5)
        self.spin_out = self.spin(t("外径:", "Outer diameter:"), 6.0, 4.0, 80.0, 0.5)
        self.combo_branch = self.combo(t("分ける先・変える先のホース:", "Branch or second hose:"), [t("元と同じ", "Same as the main hose")] + Hose.tube_names() + own)
        self.spin_in2 = self.spin(t("内径:", "Inner diameter:"), 4.0, 3.0, 60.0, 0.5)
        self.spin_out2 = self.spin(t("外径:", "Outer diameter:"), 6.0, 4.0, 80.0, 0.5)
        self.spin_count = self.whole(t("分ける数（多分岐）:", "Outlets (manifold):"), 4, 2, 10)
        self.chk_open = self.check(t("多分岐の反対の端も、つなげるようにする", "Open the far end of the manifold too"), False)
        self.spin_grip = self.spin(t("差し込みのきつさ（＋できつい）:", "Fit (+ is tighter):"), 0.0, -0.6, 1.5, 0.1, " mm", 2)
        self.start()

    def refresh(self, *args):
        if getattr(self, "spin_grip", None) is not None:
            i, j, kind = self.combo_main.currentIndex(), self.combo_branch.currentIndex(), self.combo_kind.currentIndex()
            branch = kind in WITH_BRANCH
            self.combo_branch.setEnabled(branch)
            for box, on in ((self.spin_in, i == len(Hose.TUBES)), (self.spin_out, i == len(Hose.TUBES)), (self.spin_in2, branch and j > len(Hose.TUBES)), (self.spin_out2, branch and j > len(Hose.TUBES)),
                            (self.spin_count, kind == MANIFOLD), (self.chk_open, kind == MANIFOLD)):
                box.setEnabled(on)
        super(HoseJointDialog, self).refresh(*args)

    def values(self):
        i, j = self.combo_main.currentIndex(), self.combo_branch.currentIndex()
        main = Hose.TUBES[i][1:] if i < len(Hose.TUBES) else (self.spin_in.value(), self.spin_out.value())
        branch = main if j == 0 else Hose.TUBES[j - 1][1:] if j <= len(Hose.TUBES) else (self.spin_in2.value(), self.spin_out2.value())
        return {"kind": self.combo_kind.currentIndex(), "main": main, "branch": branch, "count": self.spin_count.value(), "open": self.chk_open.isChecked(), "grip": self.spin_grip.value()}

    def status(self):
        v = self.values()
        p = plan(v)
        tips = ends(p)
        lines = [t(f"<b>大きさ: およそ {max(max(x for x, _z in tips), p['big']) - min(min(x for x, _z in tips), -p['big']):.0f} × {max(max(z for _x, z in tips), p['big']) - min(min(z for _x, z in tips), -p['big']):.0f} mm</b>",
                   f"<b>Size: about {max(max(x for x, _z in tips), p['big']) - min(min(x for x, _z in tips), -p['big']):.0f} x {max(max(z for _x, z in tips), p['big']) - min(min(z for _x, z in tips), -p['big']):.0f} mm</b>")]
        mouths = [Hose.Mouth(*v["main"], v["grip"])] + ([Hose.Mouth(*v["branch"], v["grip"])] if v["kind"] in WITH_BRANCH and v["branch"] != v["main"] else [])
        if v["kind"] != PLUG:
            lines += [t(f"内径 {m.inner:g} mm の口: 穴 φ{m.bore * 2:.1f} mm、流れる広さはホースの {(m.bore * 2 / m.inner) ** 2:.0%}", f"For {m.inner:g} mm hose: bore {m.bore * 2:.1f} mm, {(m.bore * 2 / m.inner) ** 2:.0%} of the hose area") for m in mouths]
        lines += Hose.advice()
        lines.append(t("差し込む口を上に向けて、0.12〜0.16 mm の細かい層で印刷すると、もれにくくなります。横に出る口にはサポートを付けます。", "Print with a mouth pointing up in fine 0.12-0.16 mm layers to reduce leaks. Support the side mouths."))
        notes, good = [], True
        used = [v["main"]] + ([v["branch"]] if v["kind"] in WITH_BRANCH else [])
        if any(o <= i + 0.5 for i, o in used):
            notes.append(t("外径を、内径より 0.5 mm 以上大きくしてください。", "The outer diameter must exceed the inner by more than 0.5 mm."))
            good = False
        if v["kind"] == REDUCER and v["branch"] == v["main"]:
            notes.append(t("レデューサーは、2つ目に違う太さのホースを選んでください。", "For a reducer, choose a different second hose."))
        return lines, notes, good

    def paint(self, painter, width, height):
        p = plan(self.values())
        tips = ends(p) + [(-p["big"] - p["long"] / 2 * (p["kind"] == MANIFOLD), -p["big"]), (p["big"] + p["long"] / 2 * (p["kind"] == MANIFOLD), p["big"])]
        place, _k = Kit.fit(tips, width, height, 30)
        if p["kind"] == MANIFOLD:
            r, x = p["big"], p["long"] / 2
            Kit.polygon(painter, place, [(-x, -r), (x + r / 2, -r), (x + r / 2, r), (-x, r)], (120, 180, 200))
        for m, x, angle in p["arms"]:
            c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
            half = [(m.collar, 0.0), (m.collar, p["near"] + 1.5)] + m.points(p["near"] + 1.5)[1:]
            ring = half + [(-r, z) for r, z in reversed(half)]
            Kit.polygon(painter, place, [(x + z * c - r * s, z * s + r * c) for r, z in ring], (120, 180, 200))


class Tool_MakeHoseJoint:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "hose_joint.png"), "MenuText": "ホースのつなぎ手作成", "ToolTip": "水槽のエアチューブやホースの、分岐・レデューサー・L形・多分岐・止め栓を作ります"}

    def Activated(self):
        dlg = HoseJointDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("ホースのつなぎ手作成", "Hose Joint"), "HoseJoint", lambda step: [("HoseJoint", t(*KINDS[p["kind"]]), build(p, step), (0.47, 0.72, 0.80))])


FreeCADGui.addCommand("Ring_MakeHoseJoint", Tool_MakeHoseJoint())
