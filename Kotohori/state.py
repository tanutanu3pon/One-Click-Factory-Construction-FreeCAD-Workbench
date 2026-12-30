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
from . import tools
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
