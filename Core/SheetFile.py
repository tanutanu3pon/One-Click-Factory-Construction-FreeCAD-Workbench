# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/SheetFile.py
"""エクセルのファイル（.xlsx）を書く。追加のライブラリは使わない"""
import re
import zipfile
from xml.sax.saxutils import escape

# 書式の名前: (太字, 文字の大きさ, 塗り, 枠, 横の位置, 数字の形)
STYLES = {
    "text": (False, 11, None, False, "left", 0), "title": (True, 16, None, False, "left", 0),
    "bold": (True, 11, None, False, "left", 0), "note": (False, 9, None, False, "left", 0),
    "head": (True, 10, "DCE6F1", True, "center", 0), "label": (True, 11, "F2F2F2", True, "left", 0),
    "cell": (False, 11, None, True, "left", 0), "center": (False, 11, None, True, "center", 0),
    "metre": (False, 11, None, True, "right", 164), "strong": (True, 12, "FFF9DB", True, "right", 164),
    "angle": (True, 12, "FFF9DB", True, "right", 0), "deg": (False, 11, None, True, "right", 0),
    "factor": (False, 11, None, True, "right", 165), "write": (False, 11, None, True, "right", 164),
    "milli": (False, 11, None, True, "right", 166),
    # 文字として扱う欄。12-30-15 や 1-2 が、Excelで日付に変わらないようにする
    "word": (False, 11, None, True, "left", 49), "mark": (False, 11, None, True, "right", 49),
}
_NAMES = list(STYLES)
_XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PACK = "http://schemas.openxmlformats.org/package/2006"


def column(n):
    """0 → A, 26 → AA"""
    name = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        name = chr(65 + r) + name
    return name


class Formula:
    def __init__(self, text):
        self.text = text


class Sheet:
    """rows = [[(値, 書式の名前) か None, ...], ...]。repeat = 印刷で毎ページに出す見出しの行（1から）"""
    def __init__(self, name, widths, rows, repeat=0, landscape=True, merges=()):
        self.name, self.widths, self.rows, self.repeat = name, widths, rows, repeat
        self.landscape, self.merges = landscape, list(merges)

    def xml(self):
        out = [f'{_XML}<worksheet xmlns="{_MAIN}"><sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>']
        view = '<sheetView workbookViewId="0" showGridLines="0">'
        if self.repeat:
            view += (f'<pane ySplit="{self.repeat}" topLeftCell="A{self.repeat + 1}" activePane="bottomLeft" state="frozen"/>'
                     '<selection pane="bottomLeft"/>')
        out.append(f"<sheetViews>{view}</sheetView></sheetViews><sheetFormatPr defaultRowHeight=\"18\"/><cols>")
        out += [f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>' for i, w in enumerate(self.widths, 1)]
        out.append("</cols><sheetData>")
        for r, row in enumerate(self.rows, 1):
            tall = max([STYLES[c[1]][1] for c in row if c] or [11])
            out.append(f'<row r="{r}" ht="{26 if tall > 14 else 20}" customHeight="1">')
            for i, cell in enumerate(row):
                if cell is None:
                    continue
                value, style = cell
                head = f'<c r="{column(i)}{r}" s="{_NAMES.index(style) + 1}"'
                if value is None or value == "":
                    out.append(head + "/>")
                elif isinstance(value, Formula):
                    out.append(f'{head} t="str"><f>{escape(value.text)}</f><v></v></c>')
                elif isinstance(value, (int, float)):
                    out.append(f"{head}><v>{value!r}</v></c>")
                else:
                    clean = "".join(c for c in str(value) if c >= " " or c in "\t\n")
                    out.append(f'{head} t="inlineStr"><is><t xml:space="preserve">{escape(clean)}</t></is></c>')
            out.append("</row>")
        out.append("</sheetData>")
        if self.merges:
            out.append(f'<mergeCells count="{len(self.merges)}">'
                       + "".join(f'<mergeCell ref="{m}"/>' for m in self.merges) + "</mergeCells>")
        way = "landscape" if self.landscape else "portrait"
        out.append('<printOptions horizontalCentered="1"/>'
                   '<pageMargins left="0.4" right="0.4" top="0.5" bottom="0.5" header="0.25" footer="0.25"/>'
                   f'<pageSetup paperSize="9" orientation="{way}" fitToWidth="1" fitToHeight="0"/>'
                   "<headerFooter><oddFooter>&amp;C&amp;P / &amp;N</oddFooter></headerFooter></worksheet>")
        return "".join(out)


def _styles():
    fonts, fills, cells = ['<font><sz val="11"/><name val="Yu Gothic"/></font>'], [
        '<fill><patternFill patternType="none"/></fill>', '<fill><patternFill patternType="gray125"/></fill>'], []
    for bold, size, fill, box, side, form in STYLES.values():
        font = f'<font>{"<b/>" if bold else ""}<sz val="{size}"/><name val="Yu Gothic"/></font>'
        if font not in fonts:
            fonts.append(font)
        paint = 0
        if fill:
            text = f'<fill><patternFill patternType="solid"><fgColor rgb="FF{fill}"/><bgColor indexed="64"/></patternFill></fill>'
            if text not in fills:
                fills.append(text)
            paint = fills.index(text)
        cells.append(f'<xf numFmtId="{form}" fontId="{fonts.index(font)}" fillId="{paint}" borderId="{int(box)}" xfId="0" '
                     'applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">'
                     f'<alignment horizontal="{side}" vertical="center"/></xf>')
    thin = "".join(f'<{s} style="thin"><color rgb="FF7F7F7F"/></{s}>' for s in ("left", "right", "top", "bottom"))
    return (f'{_XML}<styleSheet xmlns="{_MAIN}"><numFmts count="3"><numFmt numFmtId="164" formatCode="#,##0.000"/>'
            '<numFmt numFmtId="165" formatCode="0.00000000"/><numFmt numFmtId="166" formatCode="+0;-0;0"/></numFmts>'
            f'<fonts count="{len(fonts)}">{"".join(fonts)}</fonts><fills count="{len(fills)}">{"".join(fills)}</fills>'
            f'<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border><border>{thin}<diagonal/></border></borders>'
            '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
            f'<cellXfs count="{len(cells) + 1}"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>{"".join(cells)}</cellXfs>'
            '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')


def tab_names(sheets):
    """シートの名前。エクセルの決まり（31文字まで、使えない文字、同じ名前は不可）に合わせる"""
    out = []
    for n, s in enumerate(sheets, 1):
        base = re.sub(r"\s+", " ", re.sub(r"[\[\]:*?/\\\x00-\x1f]", " ", str(s.name))).strip(" '")[:31].rstrip(" '") or f"Sheet{n}"
        name, again = base, 2
        while name.lower() in [o.lower() for o in out]:
            tail = f" ({again})"
            name, again = base[:31 - len(tail)].rstrip() + tail, again + 1
        out.append(name)
    return out


def save(path, sheets):
    tabs = tab_names(sheets)
    kind = "application/vnd.openxmlformats-officedocument.spreadsheetml"
    parts = "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="{kind}.worksheet+xml"/>'
                    for i in range(1, len(sheets) + 1))
    names = "".join(
        f'<definedName name="_xlnm.Print_Titles" localSheetId="{i}">\'{escape(tabs[i].replace(chr(39), chr(39) * 2))}\'!${s.repeat}:${s.repeat}</definedName>'
        for i, s in enumerate(sheets) if s.repeat)
    book = "".join(f'<sheet name="{escape(tab, {chr(34): "&quot;"})}" sheetId="{i}" r:id="rId{i}"/>' for i, tab in enumerate(tabs, 1))
    links = "".join(f'<Relationship Id="rId{i}" Type="{_REL}/worksheet" Target="worksheets/sheet{i}.xml"/>'
                    for i in range(1, len(sheets) + 1))
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", f'{_XML}<Types xmlns="{_PACK}/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   f'<Override PartName="/xl/workbook.xml" ContentType="{kind}.sheet.main+xml"/>{parts}'
                   f'<Override PartName="/xl/styles.xml" ContentType="{kind}.styles+xml"/></Types>')
        z.writestr("_rels/.rels", f'{_XML}<Relationships xmlns="{_PACK}/relationships">'
                   f'<Relationship Id="rId1" Type="{_REL}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml", f'{_XML}<workbook xmlns="{_MAIN}" xmlns:r="{_REL}"><sheets>{book}</sheets>'
                   + (f"<definedNames>{names}</definedNames>" if names else "") + '<calcPr calcId="0" fullCalcOnLoad="1"/></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", f'{_XML}<Relationships xmlns="{_PACK}/relationships">{links}'
                   f'<Relationship Id="rId{len(sheets) + 1}" Type="{_REL}/styles" Target="styles.xml"/></Relationships>')
        z.writestr("xl/styles.xml", _styles())
        for i, s in enumerate(sheets, 1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", s.xml())
