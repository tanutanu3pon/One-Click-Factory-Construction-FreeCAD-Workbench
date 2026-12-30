# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/ThreeMF.py
"""色分けした 3MF を書く（FreeCAD を使わない計算だけ）

形は 3MF の標準の書き方で、色ごとの部品に分けて入れる。どの部品をどのフィラメントで作るかは、
Bambu Studio と OrcaSlicer が読む Metadata/model_settings.config に書く。
1つの立体の面だけ色が違う所は、三角形ごとの「塗り」（paint_color）で伝える。
"""
import io
import zipfile
from collections import Counter
from xml.sax.saxutils import quoteattr

MAX_SLOTS = 16


class Mesh:
    """1つの部品。colors は三角形ごとの色 (r, g, b)（0〜255）"""

    def __init__(self, name):
        self.name = name
        self.points, self.triangles, self.colors = [], [], []
        self._known = {}

    def _point(self, p):
        key = tuple(round(c, 5) + 0.0 for c in p)
        if key not in self._known:
            self._known[key] = len(self.points)
            self.points.append(key)
        return self._known[key]

    def add(self, points, facets, color):
        """同じ位置の点はまとめるので、面どうしがつながる"""
        number = [self._point(p) for p in points]
        for a, b, c in facets:
            a, b, c = number[a], number[b], number[c]
            if a != b and b != c and c != a:
                self.triangles.append((a, b, c))
                self.colors.append(color)

    def open_edges(self):
        """となりの三角形がない辺の数。0 なら閉じた立体"""
        count = Counter()
        for a, b, c in self.triangles:
            for p, q in ((a, b), (b, c), (c, a)):
                count[(p, q) if p < q else (q, p)] += 1 if p < q else -1
        return sum(1 for n in count.values() if n)

    def areas(self):
        """色ごとの面積"""
        out = Counter()
        for (a, b, c), color in zip(self.triangles, self.colors):
            p, q, r = self.points[a], self.points[b], self.points[c]
            u, v = [q[i] - p[i] for i in range(3)], [r[i] - p[i] for i in range(3)]
            n = u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]
            out[color] += (n[0] ** 2 + n[1] ** 2 + n[2] ** 2) ** 0.5 / 2
        return out


def bounds(meshes):
    points = [p for m in meshes for p in m.points]
    return [min(p[i] for p in points) for i in range(3)], [max(p[i] for p in points) for i in range(3)]


def colors_of(meshes):
    """使っている色。広い順"""
    total = Counter()
    for m in meshes:
        total.update(m.areas())
    return [c for c, _ in total.most_common()]


def hex_color(color):
    return "#{:02X}{:02X}{:02X}".format(*color)


def paint_code(slot):
    """三角形を1色で塗る印。Bambu Studio・OrcaSlicer の書き方"""
    return "{:X}".format(slot * 4) if slot < 3 else "{:X}C".format(slot - 3)


def write(groups, slots, title, scale=1.0):
    """groups: [(物の名前, [Mesh, ...]), ...]。slots: {色: フィラメントの番号}。戻り値は 3MF の中身"""
    meshes = [m for _, ms in groups for m in ms]
    low, high = bounds(meshes)
    move = (low[0] + high[0]) / 2, (low[1] + high[1]) / 2, low[2]
    colors = sorted(slots, key=lambda c: slots[c])
    order = {c: i for i, c in enumerate(colors)}
    objects, items, settings, number = [], [], [], 1
    for name, members in groups:
        parts, rows = [], []
        for m in members:
            number += 1
            main = max(m.areas().items(), key=lambda a: a[1])[0]
            slot = slots[main]
            corners = "".join('<vertex x="{:.5f}" y="{:.5f}" z="{:.5f}"/>'.format(
                *((p[i] - move[i]) * scale for i in range(3))) for p in m.points)
            faces = []
            for (a, b, c), color in zip(m.triangles, m.colors):
                extra = ""
                if color != main:
                    extra = f' pid="1" p1="{order[color]}"'
                    if slots[color] != slot:
                        extra += f' paint_color="{paint_code(slots[color])}"'
                faces.append(f'<triangle v1="{a}" v2="{b}" v3="{c}"{extra}/>')
            objects.append(f'<object id="{number}" name={quoteattr(m.name)} type="model" pid="1" pindex="{order[main]}">'
                           f'<mesh><vertices>{corners}</vertices><triangles>{"".join(faces)}</triangles></mesh></object>')
            parts.append(number)
            rows.append(f'  <part id="{number}" subtype="normal_part">\n   <metadata key="name" value={quoteattr(m.name)}/>\n'
                        f'   <metadata key="extruder" value="{slot}"/>\n  </part>\n')
        number += 1
        inside = "".join(f'<component objectid="{i}"/>' for i in parts)
        objects.append(f'<object id="{number}" name={quoteattr(name)} type="model"><components>{inside}</components></object>')
        items.append(f'<item objectid="{number}"/>')
        settings.append(f' <object id="{number}">\n  <metadata key="name" value={quoteattr(name)}/>\n'
                        f'  <metadata key="extruder" value="1"/>\n{"".join(rows)} </object>\n')
    bases = "".join(f'<base name="{hex_color(c)}" displaycolor="{hex_color(c)}FF"/>' for c in colors)
    head = '<?xml version="1.0" encoding="UTF-8"?>\n'
    model = (head + '<model unit="millimeter" xml:lang="en-US" '
             'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">'
             f'<metadata name="Title">{quoteattr(title)[1:-1]}</metadata>'
             '<metadata name="Application">ClickFactory for FreeCAD</metadata>'
             f'<resources><basematerials id="1">{bases}</basematerials>{"".join(objects)}</resources>'
             f'<build>{"".join(items)}</build></model>')
    files = (
        ("[Content_Types].xml", head + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
         '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
         '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
         '<Default Extension="config" ContentType="text/xml"/></Types>'),
        ("_rels/.rels", head + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
         '<Relationship Target="/3D/3dmodel.model" Id="rel0" '
         'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>'),
        ("3D/3dmodel.model", model),
        ("Metadata/model_settings.config", head + "<config>\n" + "".join(settings) + "</config>\n"))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in files:
            z.writestr(name, text.encode("utf-8"))
    return out.getvalue()
