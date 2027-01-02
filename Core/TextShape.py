# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/TextShape.py
"""日本語の文字を、平らな面の形にする。同じ文字は使い回す"""
import FreeCAD
import Part

import Core.GlyphFont as GlyphFont
from Core.SignArt import _holds, area, nest


def face_of(outer, holes=(), z=0.0):
    """輪郭と穴の点の並びから、平らな面を作る"""
    def _wire(loop):
        loop = [p for p, q in zip(loop, loop[1:] + loop[:1]) if abs(p[0] - q[0]) + abs(p[1] - q[1]) > 1e-6]     # 同じ点が続くと作れない
        points = [FreeCAD.Vector(p[0], p[1], z) for p in loop]
        return Part.makePolygon(points + points[:1])

    if not holes:
        return Part.Face(_wire(outer))
    return Part.makeFace([_wire(outer)] + [_wire(q) for q in holes], "Part::FaceMakerBullseye")


_opened = {}


def _overlapped(loops, whole):
    """画どうしが重なっている文字か。重なっていない文字は、FreeCAD の作る面のほうがなめらかなので直さない"""
    if whole is not loops:
        return True
    return any(a is not b and area(a) * area(b) > 0 and _holds(a, b[0]) for a in loops for b in loops)


def whole_faces(text, path, like):
    """重なった画で描かれた文字（「口」の横棒など）を、重なりのない面に作り直す。[面, ...]

    FreeCAD の文字の面は、重なった画を「穴」と取り違えて、欠けることがある。like = FreeCAD の作った形。同じ場所・同じ大きさに合わせる。
    直す必要がないときと、読めないフォント（.otf など）のときは None
    """
    try:
        if path not in _opened:
            _opened[path] = GlyphFont.GlyphFont(path)
        font = _opened[path]
        if not all(c.isspace() or font.has(c) for c in text):
            return None
        at, need, shapes, every = 0.0, False, [], []
        for c in text:
            wide, loops = font.letter(c, 4)
            loops = [[(p[0] + at, p[1]) for p in loop] for loop in loops]
            whole = GlyphFont.merged(loops)
            need = need or _overlapped(loops, whole)
            shapes += nest(whole)
            every += [p for loop in loops for p in loop]
            at += wide
        if not need or not every:
            return None
        seen = [p for e in like.Edges for p in e.discretize(Number=12)]
        old = [(min(p[i] for p in seen), max(p[i] for p in seen)) for i in (0, 1)]
        new = [(min(p[i] for p in every), max(p[i] for p in every)) for i in (0, 1)]
        k = [(a[1] - a[0]) / (b[1] - b[0]) for a, b in zip(old, new)]
        if abs(k[0] / k[1] - 1) > 0.03:              # 並べ方がちがうので、合わせられない
            return None
        move = lambda loop: [tuple(old[i][0] + (p[i] - new[i][0]) * k[i] for i in (0, 1)) for p in loop]
        return [face_of(move(outer), [move(h) for h in holes], seen[0].z) for outer, holes in shapes]
    except Exception as e:
        FreeCAD.Console.PrintLog(f"TextShape: {path}: {e}\n")
        return None


class Writer:
    """height = 文字の高さ。write は、左下が原点の形を返す"""
    def __init__(self, height, font="MPLUS1p-Bold.ttf"):
        self.font, self.size, self.made = GlyphFont.get(font), height, {}

    def width(self, text):
        return sum(self.font.letter(c)[0] for c in text) * self.size

    def _letter(self, c):
        if c not in self.made:
            faces = []
            for outer, holes in nest([[(p[0] * self.size, p[1] * self.size) for p in loop] for loop in self.font.letter(c)[1]]):
                try:
                    faces.append(face_of(outer, holes))
                except Exception as e:          # 1文字が作れなくても、ほかの文字は書く
                    FreeCAD.Console.PrintLog(f"TextShape: {c}: {e}\n")
            self.made[c] = Part.makeCompound(faces) if faces else None
        return self.made[c]

    def write(self, text, x=0.0, y=0.0, z=0.0):
        """(x, y) = 文字列の左下。戻り値: 形の一覧"""
        out = []
        for c in str(text):
            shape = self._letter(c)
            if shape is not None:
                piece = Part.makeCompound([shape])
                piece.Placement = FreeCAD.Placement(FreeCAD.Vector(x, y, z), FreeCAD.Rotation())
                out.append(piece)
            x += self.font.letter(c)[0] * self.size
        return out
