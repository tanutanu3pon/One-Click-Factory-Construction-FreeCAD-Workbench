# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Printer3D/MakeCableChain.py
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text, resolve_icon_path
from Core.Language import get_language
from Core.Parts import begin_parts, bundle_parts


def _exec_dialog(dlg):
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


class CableChainDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(CableChainDialog, self).__init__(parent)
        self.setWindowTitle("ドラッグケーブルチェーンの設計")
        self.resize(420, 320)
        layout = QtWidgets.QFormLayout(self)

        self.spin_in_w = QtWidgets.QDoubleSpinBox()
        self.spin_in_w.setRange(8.0, 32.0)
        self.spin_in_w.setValue(14.0)
        self.spin_in_w.setSuffix(" mm")

        self.spin_in_h = QtWidgets.QDoubleSpinBox()
        self.spin_in_h.setRange(8.0, 26.0)
        self.spin_in_h.setValue(10.0)
        self.spin_in_h.setSuffix(" mm")

        self.spin_pitch = QtWidgets.QDoubleSpinBox()
        self.spin_pitch.setRange(14.0, 38.0)
        self.spin_pitch.setValue(20.0)
        self.spin_pitch.setSuffix(" mm")

        self.spin_count = QtWidgets.QSpinBox()
        self.spin_count.setRange(1, 10)
        self.spin_count.setValue(5)
        self.spin_count.setSuffix(" 個")

        self.spin_clr = QtWidgets.QDoubleSpinBox()
        self.spin_clr.setRange(0.15, 0.50)
        self.spin_clr.setSingleStep(0.05)
        self.spin_clr.setValue(0.25)
        self.spin_clr.setSuffix(" mm")

        layout.addRow("配線通線幅 (内寸W):", self.spin_in_w)
        layout.addRow("配線通線高 (内寸H):", self.spin_in_h)
        layout.addRow("1リンクのピッチ長:", self.spin_pitch)
        layout.addRow("リンク出力個数:", self.spin_count)
        layout.addRow("ヒンジ嵌合クリアランス:", self.spin_clr)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

        self.spin_in_h.valueChanged.connect(self._sync_pitch)
        self._sync_pitch()

    def _sync_pitch(self, *_args):
        # 隣のコマの丸い端が、このコマの段にぶつからない長さを下限にする
        self.spin_pitch.setMinimum(max(14.0, (self.spin_in_h.value() * 0.5 + 4.2) / 0.57))

    def get_values(self):
        return {
            "in_w": float(self.spin_in_w.value()),
            "in_h": float(self.spin_in_h.value()),
            "pitch": float(self.spin_pitch.value()),
            "count": int(self.spin_count.value()),
            "clr": float(self.spin_clr.value()),
        }


class Tool_MakeCableChain:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "cable_chain.png", "cable_chain.jpg", fallback="jig.png"),
            "MenuText": "ケーブルチェーン作成",
            "ToolTip": "スナップ連結ピンと反り防止ストッパーを備えた配線保護ケーブルチェーンと両端マウントを生成します",
        }

    def _make_link(self, in_w, in_h, pitch, clr):
        wall = 2.0
        out_h = in_h + wall * 2.0
        half_in = in_w * 0.5
        mid_w = in_w + wall * 2.0
        out_w = mid_w + wall * 2.0 + clr * 2.0
        pin_r = min(2.4, out_h * 0.17)

        # 中央配線ブリッジ（底板＋上側配線脱落防止クロスバー）
        bot_bridge = Part.makeBox(pitch * 0.52, mid_w, wall, FreeCAD.Vector(-pitch * 0.26, -mid_w * 0.5, 0.0))
        top_bar = Part.makeBox(pitch * 0.34, mid_w, wall, FreeCAD.Vector(-pitch * 0.17, -mid_w * 0.5, out_h - wall))
        link = bot_bridge.fuse(top_bar)

        for sy in (-1.0, 1.0):
            # 前側（+X）：外側アーム＋ヒンジ穴
            y_out_wall = (half_in + wall + clr) if sy > 0 else -(half_in + wall * 2.0 + clr)
            arm_f = Part.makeBox(pitch * 0.57, wall, out_h, FreeCAD.Vector(0.0, y_out_wall, 0.0))
            end_f = Part.makeCylinder(
                out_h * 0.5, wall,
                FreeCAD.Vector(pitch * 0.57, y_out_wall, out_h * 0.5),
                FreeCAD.Vector(0.0, 1.0, 0.0),
            )
            step_bridge = Part.makeBox(3.2, wall * 2.0 + clr, out_h, FreeCAD.Vector(-1.5, half_in if sy > 0 else -(half_in + wall * 2.0 + clr), 0.0))
            hole_f = Part.makeCylinder(
                pin_r + clr, wall + 4.0,
                FreeCAD.Vector(pitch * 0.57, y_out_wall - 2.0, out_h * 0.5),
                FreeCAD.Vector(0.0, 1.0, 0.0),
            )
            link = link.fuse(arm_f).fuse(end_f).fuse(step_bridge).cut(hole_f)

            # 後側（-X）：内側アーム＋外向きスナップピン
            y_in_wall = half_in if sy > 0 else -(half_in + wall)
            arm_b = Part.makeBox(pitch * 0.43, wall, out_h, FreeCAD.Vector(-pitch * 0.43, y_in_wall, 0.0))
            end_b = Part.makeCylinder(
                out_h * 0.5, wall,
                FreeCAD.Vector(-pitch * 0.43, y_in_wall, out_h * 0.5),
                FreeCAD.Vector(0.0, 1.0, 0.0),
            )
            pin_y0 = (half_in + wall - 0.3) if sy > 0 else -(half_in + wall + wall - 0.1)
            pin = Part.makeCylinder(
                pin_r, wall + 0.1,
                FreeCAD.Vector(-pitch * 0.43, pin_y0, out_h * 0.5),
                FreeCAD.Vector(0.0, 1.0, 0.0),
            )
            link = link.fuse(arm_b).fuse(end_b).fuse(pin)

        return link, out_w

    def Activated(self):
        lang = get_language()
        dlg = CableChainDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("Printer3DDesign")
        doc.openTransaction("CreateCableChain")
        begin_parts(doc)
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("ケーブルチェーン作成", lang),
                    initial_text=translate_text("チェーンリンクと固定マウントを生成中...", lang),
                )

                base_link, out_w = self._make_link(v["in_w"], v["in_h"], v["pitch"], v["clr"])
                links = []
                for i in range(v["count"]):
                    lk = base_link.copy()
                    lk.translate(FreeCAD.Vector(0.0, i * (out_w + 6.0), 0.0))
                    links.append(lk)

                # 端面固定用フランジマウント（ビス穴2個付き）
                mount = base_link.copy()
                flange = Part.makeBox(14.0, out_w + 18.0, 3.5, FreeCAD.Vector(-v["pitch"] * 0.5 - 12.0, -(out_w * 0.5 + 9.0), 0.0))
                for sy in (-(out_w * 0.5 + 4.5), out_w * 0.5 + 4.5):
                    flange = flange.cut(Part.makeCylinder(1.8, 6.0, FreeCAD.Vector(-v["pitch"] * 0.5 - 5.0, sy, -1.0)))
                mount = mount.fuse(flange)
                mount.translate(FreeCAD.Vector(v["pitch"] + 24.0, 0.0, 0.0))

                o_l = doc.addObject("Part::Feature", f"CableChain_Links_{v['count']}pc")
                o_l.Shape = Part.makeCompound(links)
                o_m = doc.addObject("Part::Feature", "CableChain_EndMount")
                o_m.Shape = mount

                for o, col in ((o_l, (0.18, 0.20, 0.24)), (o_m, (0.30, 0.34, 0.40))):
                    if hasattr(o, "ViewObject") and o.ViewObject:
                        o.ViewObject.ShapeColor = col
                        o.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                bundle_parts(doc, "ケーブルチェーン")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeCableChain error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('ケーブルチェーン生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeCableChain", Tool_MakeCableChain())