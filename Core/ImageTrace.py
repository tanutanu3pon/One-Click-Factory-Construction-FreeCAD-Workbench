# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/ImageTrace.py
"""白黒の画像（マスク）の輪郭を、穴も含めて面にする。印鑑と画像の立体化で使う"""

import FreeCAD
import Part


def pixel_edges(mask, np):
    """画素の角を点にした、縦横1つずつ大きいマスク。となり合う色の輪郭が、すき間も重なりもなく合う"""
    h, w = mask.shape[:2]
    out = np.zeros((h + 1, w + 1), np.uint8)
    on = np.where(mask > 0, 255, 0).astype(np.uint8)
    for dy, dx in ((0, 0), (0, 1), (1, 0), (1, 1)):
        part = out[dy:dy + h, dx:dx + w]
        np.maximum(part, on, out=part)
    return out


def drop_background(empty, cv2, np):
    """画像のふちにつながっている白い所だけを背景とする。中にある白（白目・白い服など）は絵の一部として残す"""
    _, numbers = cv2.connectedComponents(empty.astype(np.uint8), connectivity=4)
    rim = np.unique(np.concatenate([numbers[0], numbers[-1], numbers[:, 0], numbers[:, -1]]))
    return np.isin(numbers, rim[rim > 0])


def _loop(contour, detail, cv2, place):
    points = []
    for p in cv2.approxPolyDP(contour, detail * cv2.arcLength(contour, True), True):
        x, y = place(float(p[0][0]), float(p[0][1]))
        v = FreeCAD.Vector(x, y, 0.0)
        if not points or (v - points[-1]).Length > 1e-4:
            points.append(v)
    if len(points) > 2 and (points[0] - points[-1]).Length <= 1e-4:
        points.pop()
    if len(points) < 3:
        return None
    try:
        face = Part.Face(Part.makePolygon(points + points[:1]))
    except Exception:
        return None
    return None if face.isNull() else face


def mask_faces(mask, detail, smallest, place, cv2, np):
    """マスクの白い所を面の一覧にする。smallest（画素数）より小さい島と穴は無視する。place は画素の角 → (x, y)"""
    contours, tree = cv2.findContours(pixel_edges(mask, np), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    if tree is None:
        return []
    holes = {}
    for contour, (_, _, _, parent) in zip(contours, tree[0]):
        if parent >= 0 and cv2.contourArea(contour) >= smallest:
            hole = _loop(contour, detail, cv2, place)
            if hole is not None:
                holes.setdefault(int(parent), []).append(hole)
    faces = []
    for number, (contour, link) in enumerate(zip(contours, tree[0])):
        if link[3] >= 0 or cv2.contourArea(contour) < smallest:
            continue
        face = _loop(contour, detail, cv2, place)
        if face is None:
            continue
        for hole in holes.get(number, []):
            try:                                    # 1つずつ抜く。うまく抜けない穴があっても、ほかは残す
                cut = face.cut(hole)
                if not cut.isNull() and cut.Faces:
                    face = cut
            except Exception:
                pass
        faces += list(face.Faces)
    return faces
