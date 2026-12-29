# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/Undo.py
"""「元に戻す」1回で取り消せる区切りを作る"""
from contextlib import contextmanager


@contextmanager
def undo_step(doc, name):
    """この中での変更を、1回の「元に戻す」にまとめる。途中で失敗したら、変更をすべて取り消す"""
    doc.openTransaction(name)
    try:
        yield
    except BaseException:
        doc.abortTransaction()
        raise
    doc.commitTransaction()
