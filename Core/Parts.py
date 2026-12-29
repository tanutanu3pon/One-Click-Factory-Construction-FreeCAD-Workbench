# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/Parts.py
"""1回の作成でできた複数の部品を、1つの Part（入れ物）にまとめる"""
import os
import re

import FreeCAD

from Core.Controller import translate_text
from Core.Language import get_language

_before = {}


def begin_parts(doc):
    """作成を始める前に呼ぶ。すでにある物を覚えておく"""
    _before[doc.Name] = {o.Name for o in doc.Objects}


def bundle_parts(doc, label):
    """作成が終わったら、確定（commitTransaction）の前に呼ぶ。部品が1つだけなら何もしない

    同じ取り消し単位の中で行うので、「元に戻す」1回で部品ごと消える。
    """
    before = _before.pop(doc.Name, None)
    if before is None:
        return None
    try:
        new = [o for o in doc.Objects if o.Name not in before and not o.InList]
        if len(new) < 2:
            return None
        name = os.path.commonprefix([o.Name for o in new]).split("_")[0]
        if len(name) < 3:
            name = "Assembly"
        part = doc.addObject("App::Part", name)
        part.Label = re.sub(r"^Create | Maker$", "", translate_text(label, get_language()))
        for o in new:
            part.addObject(o)
        doc.recompute()
        return part
    except Exception as e:      # まとめられなくても、作った部品はそのまま残す
        FreeCAD.Console.PrintWarning(f"[ClickFactory] {label}: {e}\n")
        return None
