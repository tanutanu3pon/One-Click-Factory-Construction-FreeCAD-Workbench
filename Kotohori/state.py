# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
"""ボタンと操作画面が共同で使うもの。Claude用の受付、Ollama用の受付、タイマー、設定の保存"""
import os
import sys

import FreeCAD
import FreeCADGui

from . import bridge as bridge_module
from .lang import share, tr
from . import tools, toolspec
from .qt import QtCore, QtWidgets

HERE = os.path.dirname(os.path.abspath(__file__))
ICONS = os.path.join(HERE, "icons").replace("\\", "/")
SERVER_PY = os.path.join(HERE, "mcp_server.py")
SESSION = os.path.join(FreeCAD.getUserAppDataDir(), "KOTOHORI", "session.json")
share(os.path.dirname(SESSION))

run_tool = tools.run
bridge = bridge_module.Bridge(run_tool, SESSION)     # Claude用。通信を受け付ける
_local = bridge_module.Bridge(run_tool, None)        # Ollama用。通信は受け付けない
_timer, _listeners = None, []


def local_tool(name, args):
    return _local.submit(name, args, local=True)


def _tick():
    bridge.pump()
    _local.pump()
    for func in _listeners:
        func()


def _start_timer():
    global _timer
    if _timer is None:
        _timer = QtCore.QTimer(FreeCADGui.getMainWindow())
        _timer.timeout.connect(_tick)
        QtWidgets.QApplication.instance().aboutToQuit.connect(stop_link)
        _timer.start(50)


def on_tick(func):
    _listeners.append(func)
    _start_timer()


def start_link():
    bridge.start()
    _start_timer()


def risk_text():
    """連携を始める前に見せる確認と注意"""
    n = len(toolspec.TOOLS)
    return tr("<h3>連携を始める前に、Claudeの設定を確認してください</h3>"
        "<p><b>1. 学習への利用が OFF</b><br>設定 → プライバシー（Privacy）</p>"
        "<p><b>2. パソコンの操作（Computer use）が OFF</b><br>設定 → 機能（Capabilities）。ないときは システム（System）<br>"
        "OFFでも、KOTOHORIは使えます。</p><hr>"
        "<p><b>つないだAIアプリは、あなたと同じ権限で動きます。</b><br>"
        f"KOTOHORIの道具{n}個ではプログラムを実行できませんが、AIアプリのほかの道具は制限できません。"
        "許可を聞かれたら、内容を読んでから許可してください。</p>"
        "<p>学習がOFFでも、モデルの名前、寸法、画面の画像はClaudeへ送られます。</p>",
        "<h3>Check these Claude settings before you connect</h3>"
        "<p><b>1. Use of your chats for model training: OFF</b><br>Settings &gt; Privacy</p>"
        "<p><b>2. Computer use: OFF</b><br>Settings &gt; Capabilities, or Settings &gt; System if it is not there<br>"
        "KOTOHORI works with it off.</p><hr>"
        "<p><b>Connected AI agents act with your full user permissions.</b><br>"
        f"KOTOHORI's {n} tools cannot run code, but KOTOHORI cannot limit other tools the AI app has. "
        "When asked for permission, read the request before you allow it.</p>"
        "<p>Even with training off, model names, sizes and images of the view are sent to Claude.</p>")


def open_link():
    """注意を見せ、同意を得てから受付を開く。開いたら True"""
    if not params().GetBool("RiskAccepted", False):
        box = QtWidgets.QMessageBox(FreeCADGui.getMainWindow())
        box.setIcon(QtWidgets.QMessageBox.Warning)
        box.setWindowTitle("KOTOHORI")
        box.setTextFormat(QtCore.Qt.RichText)
        box.setText(risk_text())
        skip = QtWidgets.QCheckBox(tr("次からこの画面を出さない", "Do not show this again"))
        box.setCheckBox(skip)
        yes = box.addButton(tr("確認して開始", "Checked, start"), QtWidgets.QMessageBox.AcceptRole)
        no = box.addButton(tr("やめる", "Cancel"), QtWidgets.QMessageBox.RejectRole)
        box.setDefaultButton(no)
        box.setEscapeButton(no)
        (box.exec if hasattr(box, "exec") else box.exec_)()
        if box.clickedButton() != yes:
            return False
        if skip.isChecked():
            params().SetBool("RiskAccepted", True)
    start_link()
    FreeCAD.Console.PrintWarning(tr(
        "KOTOHORI: 連携を開始しました。つないだAIアプリは、あなたと同じ権限で動きます。\n",
        "KOTOHORI: The link is running. Connected AI agents act with your full user permissions.\n"))
    return True


def stop_link():
    bridge.stop()


def params():
    return FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/KOTOHORI")


def auto_start():
    return params().GetBool("AutoStart", False)


def set_auto_start(on):
    params().SetBool("AutoStart", bool(on))


def find_python():
    """FreeCADに付いてくるPythonを探す"""
    home, here = FreeCAD.getHomePath(), os.path.dirname(sys.executable or "")
    names = ["bin/python.exe", "python.exe", "bin/python3", "bin/python", "usr/bin/python3", "usr/bin/python"]
    found = [os.path.join(home, n) for n in names] + [os.path.join(here, n) for n in ("python.exe", "python3", "python")]
    return next((os.path.normpath(p) for p in found if os.path.isfile(p)), None)


def claude_entry():
    exe = find_python()
    return {"command": exe, "args": [os.path.normpath(SERVER_PY), os.path.normpath(SESSION)]} if exe else None


def say(text, bad=False):
    box = QtWidgets.QMessageBox.warning if bad else QtWidgets.QMessageBox.information
    box(FreeCADGui.getMainWindow(), "KOTOHORI", text)


def self_test():
    from . import selftest
    started = not bridge.running                     # 診断のあいだだけ受付を開く
    try:
        if started:
            start_link()
        rows = selftest.run_all(find_python() or "python", SERVER_PY, SESSION, bridge.running)
    except OSError as e:
        say(tr(f"診断のための受付を開けませんでした。\n{e}", f"The link for the test could not be opened.\n{e}"), True)
        return
    finally:
        if started:
            stop_link()
    good = sum(1 for r in rows if r[0])
    report = tr(f"KOTOHORI 自己診断　FreeCAD {'.'.join(FreeCAD.Version()[:3])}　合格 {good}／{len(rows)}\n\n",
        f"KOTOHORI self-test   FreeCAD {'.'.join(FreeCAD.Version()[:3])}   Passed {good}/{len(rows)}\n\n") + "\n".join(
        f"{'○' if ok else '×'} {title}{tr('：', ': ')}{text}" for ok, title, text in rows)
    FreeCAD.Console.PrintMessage(report + "\n")
    QtWidgets.QApplication.clipboard().setText(report)
    say(report + tr("\n\n（この結果はコピーしてあります）", "\n\n(This result has been copied.)"), good != len(rows))
