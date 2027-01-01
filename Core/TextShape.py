# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/TextShape.py
"""日本語の文字を、平らな面の形にする。同じ文字は使い回す"""
import FreeCAD
import Part

import Core.GlyphFont as GlyphFont
from Core.SignArt import nest


def face_of(outer, holes=(), z=0.0):
    """輪郭と穴の点の並びから、平らな面を作る"""
    def _wire(loop):
        loop = [p for p, q in zip(loop, loop[1:] + loop[:1]) if abs(p[0] - q[0]) + abs(p[1] - q[1]) > 1e-6]     # 同じ点が続くと作れない
        points = [FreeCAD.Vector(p[0], p[1], z) for p in loop]
        return Part.makePolygon(points + points[:1])

    if not holes:
        return Part.Face(_wire(outer))
    return Part.makeFace([_wire(outer)] + [_wire(q) for q in holes], "Part::FaceMakerBullseye")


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
