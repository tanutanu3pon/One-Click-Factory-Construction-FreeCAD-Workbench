# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/RuleTable.py
"""「使った基準」の表。画面のページと、エクセルのシートを作る

rows = [(項目, 今の値, 基準の値, 出どころの鍵, 基準どおりか（比べないものは None）), ...]
sources = {鍵: (日本語, 英語, アドレス)}。"own" は、その道具で決めた目安
"""
import Core.MakeKit as Kit
import Core.SheetFile as SheetFile
from Core.Language import tr as _t
from Core.QtCompat import QtCore, QtWidgets


def html(rows, sources):
    """画面に出す表"""
    used, out = [], []
    for row in rows:
        if row[3] not in used and row[3] != "own":
            used.append(row[3])
    used.append("own")
    head = "".join(f"<th align='left' style='background:#DCE6F1; white-space:nowrap;'>{h}</th>" for h in (_t("項目", "Item"), _t("今の値", "Current"), _t("基準の値", "Standard"), _t("出どころ", "Source")))
    for name, now, rule, source, same in rows:
        color = f" style='color:{Kit.NOTE};'" if same is False else ""
        mark = "<br>" + _t("（基準と違います）", "(differs)") if same is False else ""
        out.append(f"<tr><td>{name}</td><td{color}><b>{now}</b>{mark}</td><td>{rule}</td><td align='center'>[{used.index(source) + 1}]</td></tr>")
    notes = "".join(f"<br>[{i + 1}] " + (f"<a href='{sources[k][2]}'>{_t(*sources[k][:2])}</a>" if sources[k][2] else _t(*sources[k][:2])) for i, k in enumerate(used))
    return f"<table border='1' cellspacing='0' cellpadding='4' width='100%'><tr>{head}</tr>{''.join(out)}</table><br><b>{_t('出どころ', 'Source')}</b>{notes}<br><br>" + _t("基準は改訂されることがあります。工事に使うときは、発注者の最新の基準を確かめてください。", "Standards are revised from time to time. For construction, check the latest edition required by your client.")


def sheet(rows, sources):
    """エクセルのシート"""
    out = [[(_t("使った基準", "Standards Used"), "title")], [], [(h, "head") for h in (_t("項目", "Item"), _t("今の値", "Current"), _t("基準の値", "Standard"), _t("基準どおりか", "As standard"), _t("出どころ", "Source"))]]
    for name, now, rule, source, same in rows:
        out.append([(name, "label"), (now, "word"), (rule, "word"), ("" if same is None else _t("はい", "Yes") if same else _t("違う", "No"), "center"), (_t(*sources[source][:2]), "word")])
    out += [[], [(_t("出どころのアドレス", "Source addresses"), "bold")]] + [[(f"{_t(*s[:2])}: {s[2]}", "note")] for s in sources.values() if s[2]]
    return SheetFile.Sheet(_t("使った基準", "Standards"), [32, 44, 52, 14, 60], out, 3)


def page(dialog):
    """画面に「使った基準」のページを足す。戻り値: 表を入れるラベル"""
    dialog.page(_t("使った基準", "Standards"))
    label = QtWidgets.QLabel()
    label.setWordWrap(True)
    label.setTextFormat(QtCore.Qt.RichText)
    label.setTextInteractionFlags(QtCore.Qt.TextBrowserInteraction)
    label.setOpenExternalLinks(True)
    area = QtWidgets.QScrollArea()
    area.setWidgetResizable(True)
    area.setMinimumWidth(520)
    area.setWidget(label)
    dialog.form.addRow(area)
    return label
