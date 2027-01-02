# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
import os
import FreeCAD
import FreeCADGui
import Part
import math

# 【修正】エラーの原因だった相対インポート(..)をやめ、絶対インポート(Core.xxx)に戻しました！
from Core.QtCompat import QtWidgets, QtGui, QtCore
import Core.Progress as Progress
from Core.Controller import TranslatedInputDialog, translate_text
from Core.Language import get_language, tr as _t
from Core.Tidy import tidy
from Core.Undo import undo_step
import Core.MakeKit as Kit

FLOWER, SHANK, TOGGLE = 7, 8, 9                      # あとから足した種類の番号


def flower_body(r, t):
    """6枚の花びらのボタン。まん中を丸くくぼませ、花びらにも浅いくぼみを付ける"""
    petal = r * 0.36
    out = r - petal                                  # 花びらの円の中心まで
    notch = out * math.cos(math.pi / 6) + math.sqrt(petal ** 2 - (out / 2) ** 2)      # となりの花びらと交わる点まで

    def _at(size, turn):
        return size * math.cos(math.radians(turn)), size * math.sin(math.radians(turn))
    path = [("line", _at(notch, -30))] + [("arc", _at(r, 60 * i), _at(notch, 60 * i + 30)) for i in range(6)]
    body = Kit.make_face(path).extrude(FreeCAD.Vector(0, 0, t))
    try:                                             # 上の縁を丸める。形によって作れないときは、角のまま使う
        rim = [e for e in body.Edges if min(v.Z for v in e.Vertexes) > t - 1e-4]
        soft = body.makeFillet(min(t * 0.2, r * 0.06), rim)
        if soft.isValid() and 0.8 * body.Volume < soft.Volume < body.Volume:
            body = soft
    except Exception:
        pass
    cuts = [Part.makeCylinder(r * 0.5, t, FreeCAD.Vector(0, 0, t * 0.7))]
    for i in range(6):
        x, y = _at(r * 0.76, 60 * i)
        cuts.append(Part.makeCylinder(r * 0.14, t, FreeCAD.Vector(x, y, t * 0.85)))
    return body.cut(Part.makeCompound(cuts))


def shank_size(d):
    """足の寸法: 糸を通す穴の直径・足の幅・足の厚さ・裏から穴の中心まで"""
    hole = max(1.5, d * 0.13)
    return hole, hole + 2 * max(1.2, d * 0.12), max(1.6, d * 0.16), hole / 2 + max(0.8, d * 0.06)


def shank_body(r, t):
    """表に穴のない、裏の足（輪）に糸を通すボタン。表が平らなので、伏せて印刷できる"""
    slope = min(t * 0.5, r * 0.2)
    ring_r = (r - slope) * 0.8
    body = Kit.join(Part.makeCylinder(r, t - slope), [Part.makeCone(r, r - slope, slope, FreeCAD.Vector(0, 0, t - slope))])
    ring = Part.makeCylinder(ring_r, t, FreeCAD.Vector(0, 0, t * 0.85)).cut(Part.makeCylinder(ring_r * 0.88, 2 * t, FreeCAD.Vector(0, 0, 0)))
    hole, wide, thick, low = shank_size(2 * r)
    sink = t * 0.3                                   # 足は、ボタンの中まで入れてつなぐ
    leg = Kit.make_face([("line", (-wide / 2, sink)), ("line", (-wide / 2, -low)), ("arc", (0, -low - wide / 2), (wide / 2, -low)), ("line", (wide / 2, sink))])
    leg = leg.extrude(FreeCAD.Vector(0, 0, thick))
    leg = leg.cut(Part.makeCylinder(hole / 2, thick + 2, FreeCAD.Vector(0, -low, -1)))
    leg.rotate(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(1, 0, 0), 90)
    leg.translate(FreeCAD.Vector(0, thick / 2, 0))
    return Kit.join(body.cut(ring), [leg])


def toggle_body(r, t):
    """ダッフルコートの、細長い留め具。長さが 2r で、まん中が太い"""
    half, tip = r * 0.36, r * 0.24                   # まん中と端の、幅の半分
    path = [("line", (-r + tip, -tip)), ("arc", (0, -half), (r - tip, -tip)), ("arc", (r, 0), (r - tip, tip)), ("arc", (0, half), (-r + tip, tip)), ("arc", (-r, 0), (-r + tip, -tip))]
    body = Kit.make_face(path).extrude(FreeCAD.Vector(0, 0, t))
    try:
        rim = [e for e in body.Edges if min(v.Z for v in e.Vertexes) > t - 1e-4]
        soft = body.makeFillet(min(t * 0.3, r * 0.1), rim)
        if soft.isValid() and 0.7 * body.Volume < soft.Volume < body.Volume:
            body = soft
    except Exception:
        pass
    wide, deep = r * 0.06, min(t * 0.12, r * 0.05)
    lines = [Part.makeBox(wide, 2 * r, t, FreeCAD.Vector(x - wide / 2, -r, t - deep)) for x in (-r * 0.72, -r * 0.6, r * 0.6, r * 0.72)]
    return body.cut(Part.makeCompound(lines))


class Tool_MakeButton:
    def GetResources(self):
        current_dir = os.path.dirname(__file__)
        ring_dir = os.path.dirname(current_dir)
        icon_path = os.path.join(ring_dir, "icons", "button.png").replace('\\', '/')
        
        return {
            'Pixmap'  : icon_path, 
            'MenuText': "服のボタン作成",
            'ToolTip' : "10種類のデザインから選び、直径・厚み・穴の数を決めてボタンを作ります。花の形、裏に足の付いた形、ダッフルコートのトグルもあります"
        }

    def Activated(self):
        # ボタンの種類（デザイン）を10種類
        design_items = [
            "単純なボタン (標準)", 
            "おしゃれなボタン (高級テーパー)", 
            "かわいいボタン (ぷっくり厚口)",
            "クラシックボタン (段付きダブルリム)",
            "ヴィンテージボタン (ドーム盛り上がり)",
            "モダンボタン (幅広リング溝)",
            "スポーツボタン (すり鉢状ディープ)",
            "花形ボタン (6枚の花びら)",
            "足つきボタン (裏の輪で留める)",
            "トグルボタン (ダッフルコートの留め具)"
        ]
        
        design_type, ok0 = TranslatedInputDialog.getItem(None, "デザイン選択", "ボタンのスタイル:", design_items, 0, False)
        if not ok0: return

        lang = get_language()
        trans_design_items = [translate_text(it, lang) for it in design_items]

        if design_type in design_items:
            design_idx = design_items.index(design_type)
        elif design_type in trans_design_items:
            design_idx = trans_design_items.index(design_type)
        else:
            design_idx = 0

        if design_idx == TOGGLE:
            d, ok1 = TranslatedInputDialog.getDouble(None, "ボタン設計", "ボタンの長さ (mm):", 45.0, 15.0, 100.0, 1)
        else:
            d, ok1 = TranslatedInputDialog.getDouble(None, "ボタン設計", "ボタンの直径 (mm):", 15.0, 5.0, 100.0, 1)
        if not ok1: return
        
        t, ok2 = TranslatedInputDialog.getDouble(None, "ボタン設計", "全体の厚み (mm):" if design_idx != SHANK else "表の部分の厚み（足を除く） (mm):", 9.0 if design_idx == TOGGLE else 3.0, 1.0, 20.0, 1)
        if not ok2: return

        if design_idx == SHANK:                      # 表に穴がないので、穴は聞かない
            self.create_clothing_button(d, t, 0, design_idx)
            return

        items = ["2つ穴 (標準)", "3つ穴 (トライアングル)", "4つ穴 (クロス)", "穴なし (パーツ用)"]
        hole_count_map = [2, 3, 4, 0]
        if design_idx == TOGGLE:                     # 細長いので、穴は長さの向きに2つまで
            items, hole_count_map = [items[0], items[3]], [2, 0]
        
        item, ok3 = TranslatedInputDialog.getItem(None, "穴の設定", "糸通し穴のタイプ:", items, 0, False)
        if not ok3: return

        trans_items = [translate_text(it, lang) for it in items]
        if item in items:
            item_idx = items.index(item)
        elif item in trans_items:
            item_idx = trans_items.index(item)
        else:
            item_idx = 0

        hole_count = hole_count_map[item_idx]

        self.create_clothing_button(d, t, hole_count, design_idx)

    def create_clothing_button(self, d, t, hole_count, design_idx):
        lang = get_language()
        with Progress.ProgressManager() as bar:
            bar.start(
                title=translate_text("ボタンモデル生成", lang),
                initial_text=translate_text("デザインに合わせた輪郭を計算中...", lang)
            )

            doc = FreeCAD.activeDocument() or FreeCAD.newDocument()
            r = d / 2.0
            
            base_cyl = Part.makeCylinder(r, t)
            button_shape = base_cyl

            # --- デザイン別の減算・形状演算 ---
            if design_idx == 0:  # 単純なボタン
                bar.update(25, translate_text("単純なボタン：表面のフラットな窪みを削り出し中...", lang))
                rim_w = d * 0.12        
                inner_r = r - rim_w     
                recess_d = t * 0.35     
                recess_cyl = Part.makeCylinder(inner_r, t, FreeCAD.Vector(0, 0, t - recess_d))
                button_shape = button_shape.cut(recess_cyl)
                
            elif design_idx == 1:  # おしゃれなボタン
                bar.update(25, translate_text("おしゃれなボタン：中央へ向かうテーパー面を減算加工中...", lang))
                rim_w = d * 0.15        
                inner_r = r - rim_w
                recess_d = t * 0.45     
                cone_cutter = Part.makeCone(inner_r * 0.4, inner_r, recess_d, FreeCAD.Vector(0, 0, t - recess_d))
                button_shape = button_shape.cut(cone_cutter)
                
            elif design_idx == 2:  # かわいいボタン
                bar.update(25, translate_text("かわいいボタン：ふっくら丸い凹み形状を演算中...", lang))
                rim_w = d * 0.18        
                inner_r = r - rim_w
                recess_d = t * 0.30     
                sphere_r = (inner_r * inner_r + recess_d * recess_d) / (2.0 * recess_d)
                sphere_cutter = Part.makeSphere(sphere_r)
                sphere_cutter.translate(FreeCAD.Vector(0, 0, t - recess_d + sphere_r))
                button_shape = button_shape.cut(sphere_cutter)

            elif design_idx == 3:  # クラシックボタン (段付きダブルリム)
                bar.update(25, translate_text("クラシックボタン：段付きダブルリム構造を演算中...", lang))
                rim_w = d * 0.10
                inner_r1 = r - rim_w
                recess_d1 = t * 0.35
                recess_cyl1 = Part.makeCylinder(inner_r1, t, FreeCAD.Vector(0, 0, t - recess_d1))
                button_shape = button_shape.cut(recess_cyl1)

                inner_r2 = inner_r1 * 0.55
                recess_d2 = t * 0.15
                recess_cyl2 = Part.makeCylinder(inner_r2, t, FreeCAD.Vector(0, 0, t - recess_d1 - recess_d2))
                button_shape = button_shape.cut(recess_cyl2)

            elif design_idx == 4:  # ヴィンテージボタン (ドーム盛り上がり)
                bar.update(25, translate_text("ヴィンテージボタン：溝掘りと中央ドーム形状を演算中...", lang))
                groove_outer_r = r * 0.82
                groove_inner_r = r * 0.55
                groove_d = t * 0.30
                
                outer_groove_cyl = Part.makeCylinder(groove_outer_r, t, FreeCAD.Vector(0, 0, t - groove_d))
                inner_groove_cyl = Part.makeCylinder(groove_inner_r, t, FreeCAD.Vector(0, 0, t - groove_d))
                donut_cutter = outer_groove_cyl.cut(inner_groove_cyl)
                button_shape = button_shape.cut(donut_cutter)

            elif design_idx == 5:  # モダンボタン (幅広リング溝)
                bar.update(25, translate_text("モダンボタン：幅広のリング溝を演算中...", lang))
                groove_outer_r = r * 0.85
                groove_inner_r = r * 0.45
                groove_d = t * 0.25
                outer_groove_cyl = Part.makeCylinder(groove_outer_r, t, FreeCAD.Vector(0, 0, t - groove_d))
                inner_groove_cyl = Part.makeCylinder(groove_inner_r, t, FreeCAD.Vector(0, 0, t - groove_d))
                donut_cutter = outer_groove_cyl.cut(inner_groove_cyl)
                button_shape = button_shape.cut(donut_cutter)

            elif design_idx == 6:  # スポーツボタン (すり鉢状ディープ)
                bar.update(25, translate_text("スポーツボタン：すり鉢状の深い凹みを演算中...", lang))
                rim_w = d * 0.20
                inner_r = r - rim_w
                recess_d = t * 0.60
                cone_cutter = Part.makeCone(inner_r * 0.2, inner_r, recess_d, FreeCAD.Vector(0, 0, t - recess_d))
                button_shape = button_shape.cut(cone_cutter)

            elif design_idx == FLOWER:
                bar.update(25, translate_text("花形ボタン：花びらの輪郭を演算中...", lang))
                button_shape = flower_body(r, t)

            elif design_idx == SHANK:
                bar.update(25, translate_text("足つきボタン：裏の足を付けています...", lang))
                button_shape = shank_body(r, t)

            elif design_idx == TOGGLE:
                bar.update(25, translate_text("トグルボタン：細長い形を演算中...", lang))
                button_shape = toggle_body(r, t)

            # --- 糸通し穴の配置と削り出し ---
            if hole_count > 0:
                hole_msg = (
                    _t(f"糸通し穴（{hole_count}個）の配置パターンを計算・くり抜き中...", f"Cutting the thread holes ({hole_count})...")
                )
                bar.update(50, hole_msg)
                hole_r = d * 0.055      
                pitch = d * 0.16        
                cutter_h = t + 2.0
                
                if hole_count == 2:
                    h1 = Part.makeCylinder(hole_r, cutter_h, FreeCAD.Vector(-pitch, 0, -1))
                    h2 = Part.makeCylinder(hole_r, cutter_h, FreeCAD.Vector(pitch, 0, -1))
                    button_shape = button_shape.cut(h1).cut(h2)
                    
                elif hole_count == 3:
                    h1_x = pitch * math.cos(math.radians(90))
                    h1_y = pitch * math.sin(math.radians(90))
                    h2_x = pitch * math.cos(math.radians(210))
                    h2_y = pitch * math.sin(math.radians(210))
                    h3_x = pitch * math.cos(math.radians(330))
                    h3_y = pitch * math.sin(math.radians(330))
                    
                    h1 = Part.makeCylinder(hole_r, cutter_h, FreeCAD.Vector(h1_x, h1_y, -1))
                    h2 = Part.makeCylinder(hole_r, cutter_h, FreeCAD.Vector(h2_x, h2_y, -1))
                    h3 = Part.makeCylinder(hole_r, cutter_h, FreeCAD.Vector(h3_x, h3_y, -1))
                    button_shape = button_shape.cut(h1).cut(h2).cut(h3)
                    
                elif hole_count == 4:
                    h1 = Part.makeCylinder(hole_r, cutter_h, FreeCAD.Vector(-pitch, 0, -1))
                    h2 = Part.makeCylinder(hole_r, cutter_h, FreeCAD.Vector(pitch, 0, -1))
                    h3 = Part.makeCylinder(hole_r, cutter_h, FreeCAD.Vector(0, -pitch, -1))
                    h4 = Part.makeCylinder(hole_r, cutter_h, FreeCAD.Vector(0, pitch, -1))
                    button_shape = button_shape.cut(h1).cut(h2).cut(h3).cut(h4)

            # --- エッジ加工 (フィレット) ---
            bar.update(75, translate_text("仕上げ加工：エッジの丸み（フィレット）を適用中...", lang))
            edges_to_fillet = []
            for edge in button_shape.Edges if design_idx < FLOWER else []:       # あとから足した種類は、丸めてある
                try:
                    curve = edge.Curve
                    if isinstance(curve, Part.Circle):
                        if abs(curve.Radius - r) < 0.001:
                            edges_to_fillet.append(edge)
                except Exception:
                    continue
                        
            if edges_to_fillet:
                try:
                    if design_idx == 2:
                        fillet_r = t * 0.30
                    elif design_idx in (3, 4, 5):
                        fillet_r = t * 0.20
                    elif design_idx == 6:
                        fillet_r = t * 0.25
                    else:
                        fillet_r = t * 0.15
                    button_shape = button_shape.makeFillet(fillet_r, edges_to_fillet)
                except Exception:
                    pass

            bar.update(90, translate_text("不要な結合線をクリーニング中...", lang))
            button_shape = tidy(button_shape)

            style_labels = ["Simple", "Stylish", "Cute", "Classic", "Vintage", "Modern", "Sports", "Flower", "Shank", "Toggle"]
            style_label = style_labels[design_idx] if design_idx < len(style_labels) else "Custom"
            label = f"{style_label}_Button_{hole_count}Holes" if hole_count > 0 else f"{style_label}_Button_NoHole"
            with undo_step(doc, "CreateButton"):
                obj = doc.addObject("Part::Feature", label)
                obj.Shape = button_shape
            
                # デザイン別のカラーリング設定
                if design_idx == 0:
                    obj.ViewObject.ShapeColor = (0.95, 0.95, 0.93)  # 生成りホワイト
                elif design_idx == 1:
                    obj.ViewObject.ShapeColor = (0.25, 0.25, 0.28)  # チャコールグレー
                elif design_idx == 2:
                    obj.ViewObject.ShapeColor = (1.00, 0.75, 0.80)  # パステルピンク
                elif design_idx == 3:
                    obj.ViewObject.ShapeColor = (0.65, 0.45, 0.25)  # ベッコウ・ウッドブラウン
                elif design_idx == 4:
                    obj.ViewObject.ShapeColor = (0.85, 0.70, 0.35)  # アンティークアンバー
                elif design_idx == 5:
                    obj.ViewObject.ShapeColor = (0.20, 0.60, 0.85)  # オーシャンブルー
                elif design_idx == 6:
                    obj.ViewObject.ShapeColor = (0.15, 0.15, 0.15)  # マットブラック
                elif design_idx == FLOWER:
                    obj.ViewObject.ShapeColor = (1.00, 0.86, 0.42)  # たんぽぽ色
                elif design_idx == SHANK:
                    obj.ViewObject.ShapeColor = (0.78, 0.66, 0.38)  # 真ちゅう色
                elif design_idx == TOGGLE:
                    obj.ViewObject.ShapeColor = (0.62, 0.42, 0.24)  # 木の色

                obj.ViewObject.DisplayMode = "Flat Lines"

                bar.update(100, translate_text("画面を更新しています...", lang))
            
                doc.recompute()
            FreeCADGui.activeView().fitAll()

FreeCADGui.addCommand('Ring_Button', Tool_MakeButton())
