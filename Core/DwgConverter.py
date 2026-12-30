# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/DwgConverter.py
"""DWG と DXF を変換する。中身が公開されていない形式なので、変換は LibreDWG か ODA File Converter に任せる"""
import glob
import hashlib
import os
import shutil
import subprocess
import tempfile
import time
import urllib.request
import zipfile

import FreeCAD

from Core.Language import get_language
from Core.QtCompat import QtWidgets

# GNU LibreDWG（GPL-3.0-or-later）の公式の配布物。中身が違えば、使わずに捨てる
LIBREDWG_PAGE = "https://github.com/LibreDWG/libredwg/releases/tag/0.15"
LIBREDWG_URL = "https://github.com/LibreDWG/libredwg/releases/download/0.15/libredwg-0.15-win64.zip"
LIBREDWG_SHA256 = "d1470a554df855d6adc6423e6e6dc564ff1ac64506d552c34816ce6b454e23da"
ODA_PAGE = "https://www.opendesign.com/guestfiles/oda_file_converter"
WAIT = 600              # 変換を待つ時間（秒）


class DwgError(Exception):
    pass


def _t(ja, en):
    return en if get_language() == "English" else ja


def home():
    return os.path.join(FreeCAD.getUserAppDataDir(), "ClickFactory", "libredwg")


def _exe(name):
    return name + ".exe" if os.name == "nt" else name


def _file(path):
    return path if path and os.path.isfile(path) else None


def find_oda():
    set_path = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Draft").GetString("TeighaFileConverter", "")
    if "ODAFileConverter" in set_path and _file(set_path):
        return set_path
    found = []
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramW6432")):
        if base:
            found += glob.glob(os.path.join(glob.escape(base), "ODA", "*", "ODAFileConverter.exe"))
    found += [p for p in ("/usr/bin/ODAFileConverter",
                          "/Applications/ODAFileConverter.app/Contents/MacOS/ODAFileConverter") if _file(p)]
    return max(found, key=os.path.getmtime) if found else shutil.which("ODAFileConverter")


def find_libredwg(name):
    """name: "dwg2dxf" か "dxf2dwg" """
    own = glob.glob(os.path.join(glob.escape(home()), "**", _exe(name)), recursive=True)
    if own:
        return own[0]
    set_path = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Draft").GetString("TeighaFileConverter", "")
    if "dwg2dxf" in set_path or "dxf2dwg" in set_path:
        near = _file(os.path.join(os.path.dirname(set_path), _exe(name)))
        if near:
            return near
    return shutil.which(name)


def ready(write=False):
    return bool(find_oda() or find_libredwg("dxf2dwg" if write else "dwg2dxf"))


def _run(command, folder):
    """黒い窓を出さずに実行する。待っている間も画面を固まらせない"""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("QT_", "PYTHON"))}      # FreeCAD の Qt と混ざらないように
    more = {}
    if os.name == "nt":
        info = subprocess.STARTUPINFO()
        info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        info.wShowWindow = 0
        more = {"startupinfo": info, "creationflags": 0x08000000}
    with open(os.path.join(folder, "log.txt"), "wb") as log:
        work = subprocess.Popen(command, cwd=folder, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log, **more)
        limit = time.time() + WAIT
        while work.poll() is None:
            if time.time() > limit:
                work.kill()
                work.wait()
                raise DwgError(_t("変換に時間がかかりすぎるので、やめました。", "The conversion took too long."))
            QtWidgets.QApplication.processEvents()
            time.sleep(0.03)
    return work.returncode


def _convert(source, kind):
    """source を kind（"DXF" / "DWG"）に変える。戻り値: 中身（bytes）"""
    old = "dwg" if kind == "DXF" else "dxf"
    folder = tempfile.mkdtemp(prefix="click_dwg_")
    problems = []
    try:
        os.mkdir(os.path.join(folder, "in"))
        os.mkdir(os.path.join(folder, "out"))
        start = os.path.join(folder, "in", "drawing." + old)
        goal = os.path.join(folder, "out", "drawing." + kind.lower())
        shutil.copyfile(source, start)
        # ファイル名に日本語があると失敗する物があるので、名前は drawing に変え、場所も短く書く
        tools = []
        if find_oda():
            tools.append([find_oda(), os.path.join(folder, "in"), os.path.join(folder, "out"),
                          "ACAD2018" if kind == "DXF" else "ACAD2000", kind, "0", "1", "drawing." + old])
        tool = find_libredwg("dwg2dxf" if kind == "DXF" else "dxf2dwg")
        if tool:
            tools.append([tool] + ([] if kind == "DXF" else ["--as", "r2000"]) + [
                "-y", "-o", os.path.join("out", os.path.basename(goal)), os.path.join("in", "drawing." + old)])
        if not tools:
            raise DwgError(_t("DWGを変換するソフトが見つかりません。", "No DWG converter was found."))
        for command in tools:
            name = os.path.basename(command[0])
            try:
                code = _run(command, folder)
            except (OSError, DwgError) as e:
                problems.append(f"{name}: {e}")
                continue
            if os.path.isfile(goal) and os.path.getsize(goal) > 100:
                if code:
                    FreeCAD.Console.PrintWarning(f"{name}: code {code}\n")
                with open(goal, "rb") as f:
                    return f.read()
            problems.append(f"{name}: code {code}")
        raise DwgError("\n".join(problems))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def to_dxf(path):
    """DWG ファイルを DXF の中身（bytes）にする"""
    with open(path, "rb") as f:
        mark = f.read(6)
    if not mark.startswith((b"AC1", b"AC2", b"MC0")):
        raise DwgError(_t("DWGの図面ではないか、壊れています。", "This is not a valid DWG file."))
    return _convert(path, "DXF")


def from_dxf(data, path):
    """DXF の中身（bytes）を DWG ファイルにする"""
    folder = tempfile.mkdtemp(prefix="click_dxf_")
    try:
        source = os.path.join(folder, "a.dxf")
        with open(source, "wb") as f:
            f.write(data)
        made = _convert(source, "DWG")
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    with open(path, "wb") as f:
        f.write(made)


# ---------------------------------------------------------------- 準備
def unpack(path):
    """LibreDWG の ZIP を確かめてから、ユーザーのフォルダーに広げる"""
    with open(path, "rb") as f:
        if hashlib.sha256(f.read()).hexdigest() != LIBREDWG_SHA256:
            raise DwgError(_t("公式の配布物と中身が違うので、使いませんでした。",
                              "The file does not match the official release, so it was not used."))
    goal = os.path.realpath(home())
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            if not os.path.realpath(os.path.join(goal, name)).startswith(goal + os.sep):
                raise DwgError(name)
        shutil.rmtree(goal, ignore_errors=True)
        os.makedirs(goal, exist_ok=True)
        z.extractall(goal)
    if not (find_libredwg("dwg2dxf") and find_libredwg("dxf2dwg")):
        raise DwgError(_t("変換するプログラムが入っていませんでした。", "The converter programs were not found."))


def download(step=None):
    folder = tempfile.mkdtemp(prefix="click_get_")
    try:
        path = os.path.join(folder, "libredwg.zip")
        with urllib.request.urlopen(LIBREDWG_URL, timeout=30) as r, open(path, "wb") as f:
            total, done = int(r.headers.get("Content-Length") or 0), 0
            while True:
                part = r.read(1 << 17)
                if not part:
                    break
                f.write(part)
                done += len(part)
                if step and total:
                    step(done / total)
        unpack(path)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def prepare(parent=None, write=False):
    """変換ソフトがなければ、入れてよいか聞いてから準備する。使えるようになったら True"""
    if ready(write):
        return True
    title = _t("DWGを使う準備（最初の1回だけ）", "Set up DWG (first time only)")
    if os.name != "nt":
        QtWidgets.QMessageBox.information(parent, title, _t(
            f"DWGの変換には、無料の LibreDWG か ODA File Converter が必要です。\n入れてから、もう一度押してください。\n\n{LIBREDWG_PAGE}\n{ODA_PAGE}",
            f"DWG needs LibreDWG or the ODA File Converter (both free).\nInstall one and run this tool again.\n\n{LIBREDWG_PAGE}\n{ODA_PAGE}"))
        return False
    yes = QtWidgets.QMessageBox.Yes
    answer = QtWidgets.QMessageBox.question(parent, title, _t(
        "DWGは中身が公開されていない形式なので、変換用の無料ソフト「GNU LibreDWG」を使います。\n\n"
        "公式のページから、今ダウンロードしてよいですか？（約13MB）\n"
        "・FreeCAD本体や、Windowsの設定は変わりません\n"
        "・公式の配布物と同じ中身かどうかを、確かめてから使います\n"
        f"・入れる場所: {home()}\n\n「いいえ」でも、DXFはそのまま使えます。",
        "DWG is a closed format, so the free \"GNU LibreDWG\" is used to convert it.\n\n"
        "Download it now from the official page? (about 13 MB)\n"
        "- FreeCAD itself and your Windows settings are not changed\n"
        "- The file is checked against the official release before use\n"
        f"- Folder: {home()}\n\nDXF works without it."), yes | QtWidgets.QMessageBox.No, yes)
    if answer != yes:
        return False
    import Core.Progress as Progress
    try:
        with Progress.ProgressManager() as bar:
            bar.start(title=title, initial_text=_t("ダウンロードしています...", "Downloading..."))
            download(lambda done: bar.update(int(done * 95)))
            bar.update(100, _t("完了しました", "Done"))
    except Exception as e:
        FreeCAD.Console.PrintError(f"LibreDWG: {e}\n")
        QtWidgets.QMessageBox.warning(parent, title, _t(
            f"準備できませんでした。\n{e}\n\n代わりに、無料の ODA File Converter を入れても使えます（自動で見つけます）。\n{ODA_PAGE}",
            f"The setup failed.\n{e}\n\nYou can also install the free ODA File Converter; it is found automatically.\n{ODA_PAGE}"))
        return False
    return True
