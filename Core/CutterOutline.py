# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/CutterOutline.py
"""画像の形から、クッキー型の内側と外側の輪郭を作る（FreeCAD には依存しない）

内側は、画素のぎざぎざをならしたなめらかな線にする。外側は、内側からちょうど壁の厚みだけ離れた線にする。
だから、どこでも壁の厚みがそろう（みぞがせまくて外側の壁どうしがくっつく所だけは、厚くなる）。
"""
import math

GRID = 0.1              # 計算に使うます目の大きさ mm
FINE = 0.02             # 線を間引くときに許すずれ mm
SLIT = 0.4              # これより細いすき間や出っ張りは、型にできないのでなくす mm


def _refine(points, field, level, cv2, np):
    """ます目の上の輪郭を、ます目より細かい位置（field がちょうど level になる所）へ動かす"""
    dx, dy = cv2.Sobel(field, cv2.CV_32F, 1, 0, scale=0.125), cv2.Sobel(field, cv2.CV_32F, 0, 1, scale=0.125)
    p = points.astype(np.float32)
    for _ in range(3):
        at = [cv2.remap(a, p[:, 0:1], p[:, 1:2], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)[:, 0] for a in (field, dx, dy)]
        k = np.clip((level - at[0]) / np.maximum(at[1] ** 2 + at[2] ** 2, 1e-6), -1e4, 1e4)
        move = np.stack([at[1] * k, at[2] * k], 1)
        size = np.linalg.norm(move, axis=1, keepdims=True)
        p = p + move * np.minimum(1.0, 1.0 / np.maximum(size, 1e-6))
    far = np.linalg.norm(p - points, axis=1) > 2.0
    p[far] = points[far]
    return p


def _thin(points, cv2, np, fine=FINE):
    """線からのずれが fine 以下になるように点を減らす"""
    p = cv2.approxPolyDP(points.astype(np.float32).reshape(-1, 1, 2), fine, True).reshape(-1, 2).astype(np.float64)
    keep = np.linalg.norm(p - np.roll(p, 1, 0), axis=1) > 0.01
    return p[keep]


def _largest(mask, cv2):
    found, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    return max(found, key=cv2.contourArea).reshape(-1, 2) if found else None


def nearest(points, ring, np):
    """points のそれぞれから、いちばん近い閉じた折れ線 ring の上の点と、その距離"""
    a, b = ring, np.roll(ring, -1, 0)
    d = b - a
    size = np.maximum((d ** 2).sum(1), 1e-12)
    spots, away = [], []
    for part in np.array_split(points, max(1, len(points) * len(ring) // 2000000 + 1)):
        k = np.clip(((part[:, None] - a) * d).sum(2) / size, 0.0, 1.0)
        q = a + k[..., None] * d
        far = np.linalg.norm(part[:, None] - q, axis=2)
        i = far.argmin(1)
        row = np.arange(len(part))
        spots.append(q[row, i])
        away.append(far[row, i])
    return np.concatenate(spots), np.concatenate(away)


def inner_outline(mask, wide, cv2, np):
    """白い所の形を、横幅 wide mm のなめらかな輪郭にする。戻り値: (n, 2) の点（mm、左上が原点で、上が正）。見つからなければ None"""
    first = _largest(mask, cv2)
    if first is None:
        return None
    x, y, w, h = cv2.boundingRect(first.reshape(-1, 1, 2))
    if w < 3 or h < 3:
        return None
    only = np.zeros_like(mask)                              # いちばん大きい形だけを、中の穴をうめて使う
    cv2.drawContours(only, [first.reshape(-1, 1, 2)], -1, 255, -1)
    k = min(wide / GRID / w, 3000.0 / max(w, h))            # 元の1画素が、ます目いくつ分か
    pad = 4 + int(math.ceil(4 / k))
    crop = cv2.copyMakeBorder(only[y:y + h, x:x + w], pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=0)
    size = (max(8, round(crop.shape[1] * k)), max(8, round(crop.shape[0] * k)))
    field = cv2.resize(crop.astype(np.float32) / 255.0, size, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR)
    grid = w * k / wide                                     # 1 mm がます目いくつ分か
    field = cv2.GaussianBlur(field, (0, 0), max(1.2, 1.1 * k, min(2.5 * k, 0.3 * grid)))    # 元の画素の階段をならす
    slit = max(3, int(round(SLIT * grid)) | 1)
    round_ = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (slit, slit))
    field = cv2.morphologyEx(cv2.morphologyEx(field, cv2.MORPH_OPEN, round_), cv2.MORPH_CLOSE, round_)
    field = cv2.GaussianBlur(field, (0, 0), 1.2)
    points = _largest((field > 0.5).astype(np.uint8), cv2)
    if points is None or len(points) < 8:
        return None
    p = _refine(points, field, 0.5, cv2, np).astype(np.float64)
    low, high = p.min(0), p.max(0)
    p = (p - low) * (wide / (high[0] - low[0]))
    p[:, 1] *= -1
    p = _thin(p, cv2, np)
    return p if len(p) >= 3 else None


def outer_outline(ring, thick, cv2, np):
    """ring から外へ thick mm 離れた輪郭"""
    low, high = ring.min(0) - thick - 1.0, ring.max(0) + thick + 1.0
    grid = max(GRID, float((high - low).max()) / 4000.0)
    size = np.ceil((high - low) / grid).astype(int) + 1
    inside = np.full((size[1], size[0]), 255, np.uint8)
    cv2.fillPoly(inside, [np.round((ring - low) / grid * 16).astype(np.int32)], 0, shift=4)
    away = cv2.distanceTransform(inside, cv2.DIST_L2, cv2.DIST_MASK_PRECISE) * grid
    mask = (away <= thick).astype(np.uint8)
    slit = max(3, int(round(SLIT / grid)) | 1)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (slit, slit)))
    p = _largest(mask, cv2).astype(np.float64) * grid + low
    spot, far = nearest(p, ring, np)
    exact = spot + (p - spot) * (thick / np.maximum(far, 1e-9))[:, None]        # 距離をちょうど thick にそろえる
    near = np.abs(far - thick) < 2.5 * grid
    p[near] = exact[near]
    return _thin(p, cv2, np)


def crossed(ring, np):
    """輪郭が自分と交わっているか"""
    a, b = ring, np.roll(ring, -1, 0)
    n = len(ring)

    def _side(p, q, r):
        return (q[..., 0] - p[..., 0]) * (r[..., 1] - p[..., 1]) - (q[..., 1] - p[..., 1]) * (r[..., 0] - p[..., 0])

    for i in range(n - 2):
        j = np.arange(i + 2, n if i else n - 1)
        if len(j) and np.any((_side(a[i], b[i], a[j]) * _side(a[i], b[i], b[j]) < 0) & (_side(a[j], b[j], a[i]) * _side(a[j], b[j], b[i]) < 0)):
            return True
    return False


def outlines(mask, wide, thick, cv2, np):
    """(内側, 外側, いちばん薄い所の壁の厚み mm)。形が見つからなければ None"""
    ring = inner_outline(mask, wide, cv2, np)
    if ring is None:
        return None
    outer = outer_outline(ring, thick, cv2, np)
    for fine in (0.05, 0.1, 0.2):                           # ごくまれに線が交わったら、少しだけ粗くする
        if not crossed(ring, np) and not crossed(outer, np):
            break
        ring = _thin(ring, cv2, np, fine)
        outer = _thin(outer_outline(ring, thick, cv2, np), cv2, np, fine)
    walls = np.concatenate([nearest(dense(outer, np), ring, np)[1], nearest(dense(ring, np), outer, np)[1]])
    return ring, outer, float(walls.min())


def dense(ring, np, step=0.2):
    """線の途中の点も加える（厚みを測るため）"""
    out = []
    for a, b in zip(ring, np.roll(ring, -1, 0)):
        n = max(1, int(math.ceil(float(np.linalg.norm(b - a)) / step)))
        out.append(a + (b - a) * (np.arange(n) / n)[:, None])
    return np.concatenate(out)
