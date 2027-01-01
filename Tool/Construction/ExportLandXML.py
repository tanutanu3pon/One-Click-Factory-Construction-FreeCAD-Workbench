# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/ExportLandXML.py
import os
import re
import datetime
import xml.etree.ElementTree as ET
import xml.dom.minidom as minidom
import FreeCAD
import FreeCADGui

from Core.QtCompat import QtWidgets, QtGui, QtCore
import Core.Progress as Progress
from Core.SiteData import origin_of
from Core.Controller import TranslatedInputDialog, translate_text
from Core.Language import get_language, tr as _t


# 平面直角座標系の適用区域（平成14年国土交通省告示第9号）
# 出典: https://www.gsi.go.jp/LAW/heimencho.html
# 選択肢用の要約。北海道・鹿児島県・沖縄県・東京都島しょ部の境界は告示の原文で確認すること。
PLANE_ZONES_JA = [
    "第 1 系: 長崎県、鹿児島県の一部（奄美群島などの島しょ部）",
    "第 2 系: 福岡県・佐賀県・熊本県・大分県・宮崎県・鹿児島県（第1系の区域を除く）",
    "第 3 系: 山口県・島根県・広島県",
    "第 4 系: 香川県・愛媛県・徳島県・高知県",
    "第 5 系: 兵庫県・鳥取県・岡山県",
    "第 6 系: 京都府・大阪府・福井県・滋賀県・三重県・奈良県・和歌山県",
    "第 7 系: 石川県・富山県・岐阜県・愛知県",
    "第 8 系: 新潟県・長野県・山梨県・静岡県",
    "第 9 系: 東京都（第14・18・19系の区域を除く）・福島県・栃木県・茨城県・埼玉県・千葉県・群馬県・神奈川県",
    "第 10 系: 青森県・秋田県・山形県・岩手県・宮城県",
    "第 11 系: 北海道西部（小樽市・函館市・伊達市・北斗市、後志・渡島・檜山、胆振の一部）",
    "第 12 系: 北海道（第11系・第13系の区域を除く。札幌市・旭川市など）",
    "第 13 系: 北海道東部（北見市・帯広市・釧路市・網走市・根室市、十勝・釧路・根室、オホーツクの一部）",
    "第 14 系: 東京都 小笠原諸島（北緯28度以南、東経140度30分～143度）",
    "第 15 系: 沖縄県（東経126度～130度。沖縄本島・久米島など）",
    "第 16 系: 沖縄県（東経126度以西。宮古・八重山など）",
    "第 17 系: 沖縄県（東経130度以東。大東諸島）",
    "第 18 系: 東京都 沖ノ鳥島（北緯28度以南、東経140度30分以西）",
    "第 19 系: 東京都 南鳥島（北緯28度以南、東経143度以東）",
]

PLANE_ZONES_EN = [
    "Zone 1: Nagasaki, part of Kagoshima (Amami and other islands)",
    "Zone 2: Fukuoka, Saga, Kumamoto, Oita, Miyazaki, Kagoshima (except Zone 1)",
    "Zone 3: Yamaguchi, Shimane, Hiroshima",
    "Zone 4: Kagawa, Ehime, Tokushima, Kochi",
    "Zone 5: Hyogo, Tottori, Okayama",
    "Zone 6: Kyoto, Osaka, Fukui, Shiga, Mie, Nara, Wakayama",
    "Zone 7: Ishikawa, Toyama, Gifu, Aichi",
    "Zone 8: Niigata, Nagano, Yamanashi, Shizuoka",
    "Zone 9: Tokyo (except Zones 14, 18, 19), Fukushima, Tochigi, Ibaraki, Saitama, Chiba, Gunma, Kanagawa",
    "Zone 10: Aomori, Akita, Yamagata, Iwate, Miyagi",
    "Zone 11: Western Hokkaido (Otaru, Hakodate, Date, Hokuto, Shiribeshi, Oshima, Hiyama, part of Iburi)",
    "Zone 12: Hokkaido (except Zones 11 and 13; Sapporo, Asahikawa, etc.)",
    "Zone 13: Eastern Hokkaido (Kitami, Obihiro, Kushiro, Abashiri, Nemuro, Tokachi, part of Okhotsk)",
    "Zone 14: Tokyo - Ogasawara Islands (south of 28N, 140.5E to 143E)",
    "Zone 15: Okinawa (126E to 130E; Okinawa Main Island, Kumejima, etc.)",
    "Zone 16: Okinawa (west of 126E; Miyako, Yaeyama, etc.)",
    "Zone 17: Okinawa (east of 130E; Daito Islands)",
    "Zone 18: Tokyo - Okinotorishima (south of 28N, west of 140.5E)",
    "Zone 19: Tokyo - Minamitorishima (south of 28N, east of 143E)",
]

DEFAULT_ZONE = 9  # 初期選択: 第9系（東京都・関東・福島県）
J_VERSION = "MlitLandXmlVer.1.8"        # 沿っている基準（令和8年7月）
PHASES = ("概略A", "概略B", "予備A", "予備B", "詳細", "施工", "維持管理")
SURFACE_KINDS = (                       # J-LandXML のサーフェスの種類
    ("ExistingGround", "現況地形", "Existing ground"),
    ("FinishedGrade", "道路面・計画堤防面", "Finished grade"),
    ("SubBase", "路床面", "Subbase"),
    ("SubGrade", "路体面", "Subgrade"),
    ("ExtraFill", "余盛堤防面", "Extra fill"),
    ("Excavation", "掘削面", "Excavation"),
    ("SoilLayer", "地層境界面", "Soil layer"),
    ("Other", "その他", "Other"),
)


def _own_version():
    """package.xml に書いてある、このワークベンチの版"""
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    try:
        with open(os.path.join(base_dir, "package.xml"), encoding="utf-8") as f:
            return re.search(r"<version>([^<]+)</version>", f.read()).group(1)
    except (OSError, AttributeError):
        return "1.0"


def read_surface(obj, scale, home=(0.0, 0.0, 0.0)):
    """(点の一覧, 三角形の一覧)。三角形の番号は 1 から。home = 図面の原点の、もとの位置（東, 北, 高さ）"""
    mesh, shape = getattr(obj, "Mesh", None), getattr(obj, "Shape", None)
    if mesh is not None and hasattr(mesh, "Topology"):
        raw_pts, raw_tri = mesh.Topology
    elif shape is not None and not shape.isNull():
        raw_pts, raw_tri = shape.tessellate(0.1 if scale < 1.0 else 0.01)
    else:
        return [], []
    return ([(p.x * scale + home[0], p.y * scale + home[1], p.z * scale + home[2]) for p in raw_pts],
            [(t[0] + 1, t[1] + 1, t[2] + 1) for t in raw_tri])


def build_tree(surfaces, unit, language, zone, phase, project_name, now=None):
    """surfaces: [(名前, 種類, 点, 三角形), ...]。zone が 1〜19 なら J-LandXML、0 なら LandXML 1.2"""
    now = now or datetime.datetime.now()
    root = ET.Element("LandXML", {
        "xmlns": "http://www.landxml.org/schema/LandXML-1.2",
        "xmlns:xsi": "http://www.w3.org/2001/XMLSchema-instance",
        "xsi:schemaLocation": "http://www.landxml.org/schema/LandXML-1.2 "
                              "http://www.landxml.org/schema/LandXML-1.2/LandXML-1.2.xsd",
        "version": "1.2", "date": now.strftime("%Y-%m-%d"), "time": now.strftime("%H:%M:%S"),
        "language": language, "readOnly": "false"})
    units = ET.SubElement(root, "Units")
    ET.SubElement(units, "Metric", {
        "areaUnit": "squareMeter", "linearUnit": unit, "volumeUnit": "cubicMeter",
        "temperatureUnit": "celsius", "pressureUnit": "HPA",
        "angularUnit": "decimal dd.mm.ss", "directionUnit": "decimal dd.mm.ss"})
    if zone:
        ET.SubElement(root, "CoordinateSystem", {
            "name": "CRS1", "horizontalDatum": "JGD2011", "verticalDatum": "T.P",
            "horizontalCoordinateSystemName": f"{zone}(X,Y)", "desc": f"第{zone}系"})
        project = ET.SubElement(root, "Project", {"name": project_name or "FreeCAD"})
        feature = ET.SubElement(project, "Feature")
        ET.SubElement(feature, "Property", {"label": "projectPhase", "value": phase})
        ET.SubElement(feature, "Property", {"label": "applicationCriterion", "value": J_VERSION})
    ET.SubElement(root, "Application", {"name": "ClickFactory for FreeCAD", "version": _own_version()})
    group, used = ET.SubElement(root, "Surfaces"), set()
    for name, kind, points, faces in surfaces:
        base, number = name or "Surface", 2
        name = base
        while name in used:                         # 同じ名前があると、読む側で区別できない
            name, number = f"{base}-{number}", number + 1
        used.add(name)
        attributes = {"name": name}
        if kind:
            attributes["desc"] = kind
        surface = ET.SubElement(group, "Surface", attributes)
        definition = ET.SubElement(surface, "Definition", {"surfType": "TIN"})
        pnts = ET.SubElement(definition, "Pnts")
        for i, p in enumerate(points, 1):           # 測量の決まりで、北（Y）を先に書く
            ET.SubElement(pnts, "P", {"id": str(i)}).text = f"{p[1]:.4f} {p[0]:.4f} {p[2]:.4f}"
        body = ET.SubElement(definition, "Faces")
        for f in faces:
            ET.SubElement(body, "F").text = f"{f[0]} {f[1]} {f[2]}"
    return root


class Tool_ExportLandXML:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "surveyxml.png").replace('\\', '/')
        return {
            'Pixmap': icon_path if os.path.exists(icon_path) else "",
            'MenuText': "LandXMLエクスポート",
            'ToolTip': "世界標準(1.2)またはJ-LandXML(日本独自規格)形式でサーフェスを出力します"
        }

    def Activated(self):
        lang = get_language()
        sel = FreeCADGui.Selection.getSelection()

        if not sel:
            QtWidgets.QMessageBox.warning(
                None,
                translate_text("選択エラー", lang),
                translate_text("出力対象となるサーフェス（メッシュまたはモデル）を画面上から選択してください。", lang)
            )
            return

        targets = list(sel)
        target_obj = sel[0]

        # 1. 規格タイプの選択
        spec_options = [
            "日本独自規格: J-LandXML (国土交通省 i-Construction / 電子納品仕様)",
            "世界標準規格: LandXML v1.2 (汎用 / グローバル仕様)"
        ]

        spec_choice, ok = TranslatedInputDialog.getItem(
            None,
            "規格タイプの選択",
            "出力するLandXMLの規格を選択してください。",
            spec_options,
            0, False
        )
        if not ok or not spec_choice:
            return

        trans_specs = [translate_text(s, lang) for s in spec_options]
        is_jlandxml = (
            ("J-LandXML" in spec_choice)
            or (spec_choice == spec_options[0])
            or (spec_choice == trans_specs[0])
        )

        # 2. 平面直角座標系の選択（文字化け修正＆英語モード時の ValueError 防止）
        crs_zone = 0
        if is_jlandxml:
            zones_info = PLANE_ZONES_EN if lang == "English" else PLANE_ZONES_JA
            zone_choice, ok = TranslatedInputDialog.getItem(
                None,
                "平面直角座標系の選択",
                "該当する地域・都道府県（第1系～第19系）を選択してください。",
                zones_info,
                DEFAULT_ZONE - 1, False
            )
            if not ok or not zone_choice:
                return

            # 選択肢の先頭にある系番号をそのまま使う（誤った系での出力を防ぐため、読めない場合は中断）
            m_zone = re.search(r"\d+", zone_choice)
            crs_zone = int(m_zone.group(0)) if m_zone else 0
            if not 1 <= crs_zone <= 19:
                QtWidgets.QMessageBox.critical(
                    None,
                    _t("エラー", "Error"),
                    _t("平面直角座標系の系番号を判別できませんでした。", "Could not determine the coordinate zone.")
                )
                return

        # 3. 単位スケールの選択
        if is_jlandxml:                             # J-LandXML の長さは、メートルと決められている
            scale_options = [
                _t("モデルは mm 単位（1/1000 にして、メートルで出力）[推奨]", "Model is in mm (divide by 1000, export in meters) [recommended]"),
                _t("モデルは m 単位（そのままの数字を、メートルとして出力）", "Model is in m (export the same numbers as meters)"),
            ]
        else:
            scale_options = [
                "1/1000 スケーリング (FreeCAD: mm → XML: 米/メートル) [推奨]",
                "等倍スケーリング (FreeCAD: mm → XML: mm)"
            ]
        shown = [translate_text(opt, lang) for opt in scale_options]
        scale_choice, ok = TranslatedInputDialog.getItem(
            None,
            "出力単位の確認",
            "LandXMLの標準単位系を選択してください。",
            scale_options,
            0, False
        )
        if not ok or not scale_choice:
            return
        is_m_scale = shown.index(scale_choice) == 0 if scale_choice in shown else True
        scale_factor = 0.001 if is_m_scale else 1.0
        unit_str = "meter" if is_m_scale or is_jlandxml else "millimeter"

        # J-LandXML で決められた、事業の段階とサーフェスの種類
        phase, kinds = "", [""] * len(targets)
        if is_jlandxml:
            phase, ok = QtWidgets.QInputDialog.getItem(
                None, _t("事業の段階", "Project phase"),
                _t("この設計データの、事業の段階を選んでください。", "Choose the project phase of this data."),
                list(PHASES), PHASES.index("詳細"), False)
            if not ok or not phase:
                return
            names = [_t(ja, en) for _, ja, en in SURFACE_KINDS]
            for number, obj in enumerate(targets):
                kind, ok = QtWidgets.QInputDialog.getItem(
                    None, _t("サーフェスの種類", "Surface type"),
                    _t(f"「{obj.Label}」は、どの面ですか？", f"What kind of surface is \"{obj.Label}\"?"), names, 0, False)
                if not ok or kind not in names:
                    return
                kinds[number] = SURFACE_KINDS[names.index(kind)][0]

        # 4. 出力先のファイルパス選択
        save_title = _t("LandXMLファイルの保存", "Save LandXML File")
        file_filter = "LandXML Files (*.xml);;All Files (*)"
        prefix = "J-LandXML" if is_jlandxml else "LandXML12"
        default_name = f"{target_obj.Name}_{prefix}.xml"

        file_path, _ = QtWidgets.QFileDialog.getSaveFileName(
            None, save_title, default_name, file_filter
        )
        if not file_path:
            return

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("LandXML出力処理中", lang),
                    initial_text=translate_text("サーフェス要素を抽出中...", lang)
                )

                surfaces, skipped, moved = [], [], 0
                for number, obj in enumerate(targets):
                    bar.update(20 + int(35 * number / len(targets)), translate_text("メッシュの節点・要素を解析中...", lang))
                    spot = None if is_jlandxml and not is_m_scale else origin_of(obj)      # 原点の近くに寄せて読み込んだ物は、もとの座標に戻す
                    k = scale_factor * 1000.0
                    home = (spot[1] * k, spot[0] * k, spot[2] * k) if spot and any(spot) else (0.0, 0.0, 0.0)
                    moved += any(home)
                    points, faces = read_surface(obj, scale_factor, home)
                    if points and faces:
                        surfaces.append((obj.Label, kinds[number], points, faces))
                    else:
                        skipped.append(obj.Label)
                if not surfaces:
                    QtWidgets.QMessageBox.warning(
                        None,
                        translate_text("エラー", lang),
                        translate_text("有効なサーフェス面を抽出できませんでした。", lang)
                    )
                    return

                bar.update(60, translate_text("LandXMLツリー構造を生成中...", lang))

                root = build_tree(surfaces, unit_str, _t("Japanese", "English"),
                                  crs_zone if is_jlandxml else 0, phase, targets[0].Document.Label)
                total_pts = sum(len(points) for _, _, points, _ in surfaces)
                total_faces = sum(len(faces) for _, _, _, faces in surfaces)

                bar.update(85, translate_text("XMLファイルの書き出し中...", lang))

                if hasattr(ET, "indent"):
                    ET.indent(root, space="  ")
                    xml_body = ET.tostring(root, encoding="unicode")
                    xml_str = '<?xml version="1.0" encoding="utf-8"?>\n' + xml_body + "\n"
                else:
                    xml_str = minidom.parseString(ET.tostring(root)).toprettyxml(indent="  ")

                with open(file_path, "w", encoding="utf-8") as f:
                    f.write(xml_str)

                bar.update(100, translate_text("完了！", lang))

            if lang == "日本語":
                spec_name = f"J-LandXML (第{crs_zone}系)" if is_jlandxml else "LandXML v1.2 (世界標準)"
                succ_title = "LandXML出力完了"
                succ_msg = (
                    f"LandXMLファイルの出力が完了しました！\n\n"
                    f"・適用規格: {spec_name}\n"
                    f"・保存先: {file_path}\n"
                    f"・総節点数: {total_pts:,} Pnts\n"
                    f"・総TIN面数: {total_faces:,} Faces"
                )
            else:
                spec_name = f"J-LandXML (Zone {crs_zone})" if is_jlandxml else "LandXML v1.2 (Global Standard)"
                succ_title = "LandXML Export Completed"
                succ_msg = (
                    f"Successfully exported LandXML file!\n\n"
                    f"・Specification: {spec_name}\n"
                    f"・File Path: {file_path}\n"
                    f"・Total Points: {total_pts:,} Pnts\n"
                    f"・Total Faces: {total_faces:,} Faces"
                )

            succ_msg += _t(f"\n・サーフェスの数: {len(surfaces)}", f"\n・Surfaces: {len(surfaces)}")
            if moved:
                succ_msg += _t("\n・原点の近くに寄せて読み込んだ面は、もとの測量座標に戻して書き出しました", "\n- Surfaces imported near the origin were written at their original survey coordinates")
            if skipped:
                succ_msg += _t(f"\n※面がないため出力していないもの: {'、'.join(skipped)}",
                               f"\n* Not exported (no faces): {', '.join(skipped)}")
            if is_jlandxml:
                succ_msg += _t("\n\n納品する前に、発注者が指定するチェックソフトで確かめてください。",
                               "\n\nBefore an official delivery, check the file with the software your client requires.")
            QtWidgets.QMessageBox.information(None, succ_title, succ_msg)

        except Exception as e:
            FreeCAD.Console.PrintError(f"LandXML export error: {str(e)}\n")
            err_title = _t("エラー", "Error")
            err_msg = (
                _t(f"出力中にエラーが発生しました:\n{str(e)}", f"An error occurred during export:\n{str(e)}")
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)


FreeCADGui.addCommand('Construction_ExportLandXML', Tool_ExportLandXML())
