# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/PackageInstaller.py
# Pure-ASCII source file to prevent Shift-JIS / UTF-8 encoding errors on Windows.
import os
import sys
import site
import tempfile
import importlib
import FreeCAD
import FreeCADGui

from Core.QtCompat import QtWidgets, QtCore, QtGui
from Core.Controller import TranslatedDialog
from Core.Language import get_language


def _exec_dialog(dlg):
    """Execute modal QDialog across PySide2 and PySide6."""
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


def get_user_package_dir():
    """Return user-writable directory for additional Python packages in FreeCAD."""
    try:
        import addonmanager_utilities as amu
        if hasattr(amu, "get_pip_target_directory"):
            target = amu.get_pip_target_directory()
            if target:
                os.makedirs(target, exist_ok=True)
                return target
    except Exception:
        pass

    target = os.path.join(FreeCAD.getUserAppDataDir(), "AdditionalPythonPackages")
    os.makedirs(target, exist_ok=True)
    return target


def register_user_package_dir():
    """Ensure the user package directory is registered in sys.path."""
    pkg_dir = get_user_package_dir()
    if os.path.isdir(pkg_dir):
        norm_target = os.path.normcase(os.path.normpath(pkg_dir))
        exists = any(
            os.path.normcase(os.path.normpath(p)) == norm_target
            for p in sys.path if isinstance(p, str) and p
        )
        if not exists:
            site.addsitedir(pkg_dir)
        importlib.invalidate_caches()
    return pkg_dir


def find_freecad_python():
    """Locate FreeCAD's bundled Python executable (avoiding FreeCAD.exe)."""
    try:
        import addonmanager_utilities as amu
        if hasattr(amu, "get_python_exe"):
            exe = amu.get_python_exe()
            if exe and os.path.isfile(exe):
                bname = os.path.basename(exe).lower()
                if "freecad" not in bname and not bname.startswith("pythonw"):
                    return exe
    except Exception:
        pass

    if sys.executable and os.path.isfile(sys.executable):
        bname = os.path.basename(sys.executable).lower()
        if bname.startswith("python") and not bname.startswith("pythonw"):
            return sys.executable

    search_dirs = []
    if sys.executable:
        search_dirs.append(os.path.dirname(sys.executable))
    for prefix in (sys.exec_prefix, sys.prefix, FreeCAD.getHomePath()):
        if prefix:
            search_dirs.append(prefix)
            search_dirs.append(os.path.join(prefix, "bin"))

    exe_names = (
        ("python.exe", "python3.exe", "python3", "python")
        if os.name == "nt"
        else ("python3", "python")
    )

    for d in search_dirs:
        if not d or not os.path.isdir(d):
            continue
        for name in exe_names:
            cand = os.path.join(d, name)
            if os.path.isfile(cand):
                return cand

    return ""


class PackageInstallDialog(TranslatedDialog):
    """Asynchronous pip installer dialog with live console output."""
    def __init__(self, python_exe, pip_args, target_dir, constraint_file, lang, parent=None):
        super(PackageInstallDialog, self).__init__(parent)
        self.python_exe = python_exe
        self.pip_args = pip_args
        self.target_dir = target_dir
        self.constraint_file = constraint_file
        self.lang = lang
        self.install_succeeded = False
        self._canceled = False

        # JP: "ライブラリの自動インストール中"
        title_jp = (
            "\u30e9\u30a4\u30d6\u30e9\u30ea\u306e"
            "\u81ea\u52d5\u30a4\u30f3\u30b9\u30c8\u30fc\u30eb\u4e2d"
        )
        self.setWindowTitle(
            "Installing Required Libraries" if lang == "English" else title_jp
        )
        self.resize(540, 340)

        layout = QtWidgets.QVBoxLayout(self)

        # JP: "必要なライブラリをダウンロード・インストールしています（数十秒かかります）..."
        status_jp = (
            "\u5fc5\u8981\u306a\u30e9\u30a4\u30d6\u30e9\u30ea\u3092"
            "\u30c0\u30a6\u30f3\u30ed\u30fc\u30c9\u30fb"
            "\u30a4\u30f3\u30b9\u30c8\u30fc\u30eb\u3057\u3066\u3044\u307e\u3059"
            "\uff08\u6570\u5341\u79d2\u304b\u304b\u308a\u307e\u3059\uff09..."
        )
        self.lbl_status = QtWidgets.QLabel(
            "Downloading and installing packages... Please wait."
            if lang == "English"
            else status_jp
        )
        self.lbl_status.setWordWrap(True)
        layout.addWidget(self.lbl_status)

        self.progress_bar = QtWidgets.QProgressBar()
        self.progress_bar.setRange(0, 0)
        layout.addWidget(self.progress_bar)

        self.log_view = QtWidgets.QPlainTextEdit()
        self.log_view.setReadOnly(True)
        font = QtGui.QFont("Consolas" if os.name == "nt" else "Monospace", 9)
        self.log_view.setFont(font)
        self.log_view.setStyleSheet(
            "QPlainTextEdit { background-color: #1e1e1e; color: #dcdcdc; padding: 6px; }"
        )
        layout.addWidget(self.log_view)

        btn_layout = QtWidgets.QHBoxLayout()
        btn_layout.addStretch(1)
        # JP: "中止"
        self.btn_action = QtWidgets.QPushButton(
            "Cancel" if lang == "English" else "\u4e2d\u6b62"
        )
        self.btn_action.clicked.connect(self._on_action_clicked)
        btn_layout.addWidget(self.btn_action)
        layout.addLayout(btn_layout)

        self.proc = QtCore.QProcess(self)
        chan_enum = getattr(QtCore.QProcess, "ProcessChannelMode", QtCore.QProcess)
        self.proc.setProcessChannelMode(chan_enum.MergedChannels)
        self.proc.readyReadStandardOutput.connect(self._on_ready_read)
        self.proc.finished.connect(self._on_finished)
        if hasattr(self.proc, "errorOccurred"):
            self.proc.errorOccurred.connect(self._on_proc_error)

        QtCore.QTimer.singleShot(100, self._start_install)

    def _append_log(self, text):
        if not text:
            return
        self.log_view.moveCursor(QtGui.QTextCursor.End)
        self.log_view.insertPlainText(text)
        self.log_view.moveCursor(QtGui.QTextCursor.End)

    def _start_install(self):
        env = QtCore.QProcessEnvironment.systemEnvironment()
        env.insert("PYTHONIOENCODING", "utf-8")
        env.insert("PYTHONUTF8", "1")
        env.insert("PIP_DISABLE_PIP_VERSION_CHECK", "1")

        py_dir = os.path.dirname(self.python_exe)
        lib_bin = os.path.join(py_dir, "Library", "bin")
        old_path = env.value("PATH", "")
        extra_paths = [p for p in (py_dir, lib_bin) if os.path.isdir(p)]
        if extra_paths:
            env.insert("PATH", os.pathsep.join(extra_paths + [old_path]))

        self.proc.setProcessEnvironment(env)

        bootstrap_code = (
            "import sys, subprocess\n"
            "try:\n"
            "    import pip\n"
            "except ImportError:\n"
            "    print('Bootstrapping pip via ensurepip...', flush=True)\n"
            "    subprocess.check_call([sys.executable, '-m', 'ensurepip', '--upgrade'])\n"
            "sys.exit(subprocess.call([sys.executable, '-m', 'pip'] + sys.argv[1:]))\n"
        )

        cmd_args = ["-u", "-c", bootstrap_code] + self.pip_args
        self._append_log(
            f"> {os.path.basename(self.python_exe)} -m pip {' '.join(self.pip_args)}\n\n"
        )
        self.proc.start(self.python_exe, cmd_args)

    def _on_ready_read(self):
        raw_ba = self.proc.readAllStandardOutput()
        raw_bytes = raw_ba.data() if hasattr(raw_ba, "data") else bytes(raw_ba)
        text = raw_bytes.decode("utf-8", errors="replace")
        self._append_log(text)

    def _on_proc_error(self, err):
        if self._canceled:
            return
        self.progress_bar.setRange(0, 1)
        self.progress_bar.setValue(0)
        self._append_log(f"\n[Process Error]: {err}\n")
        # JP: "インストーラーの起動に失敗しました。"
        err_jp = (
            "\u30a4\u30f3\u30b9\u30c8\u30fc\u30e9\u30fc\u306e"
            "\u8d77\u52d5\u306b\u5931\u6557\u3057\u307e\u3057\u305f\u3002"
        )
        self.lbl_status.setText(
            "Failed to launch Python installer process."
            if self.lang == "English"
            else err_jp
        )
        # JP: "閉じる"
        self.btn_action.setText(
            "Close" if self.lang == "English" else "\u9589\u3058\u308b"
        )

    def _on_finished(self, exit_code, exit_status=None):
        self._on_ready_read()
        self._cleanup_constraint_file()

        self.progress_bar.setRange(0, 1)
        if not self._canceled and exit_code == 0:
            self.progress_bar.setValue(1)
            self.install_succeeded = True
            # JP: "\n=== インストールが正常に完了しました！ ===\n"
            ok_jp = (
                "\n=== \u30a4\u30f3\u30b9\u30c8\u30fc\u30eb\u304c"
                "\u6b63\u5e38\u306b\u5b8c\u4e86\u3057\u307e\u3057\u305f\uff01 ===\n"
            )
            self._append_log(
                "\n=== Installation Completed Successfully! ===\n"
                if self.lang == "English"
                else ok_jp
            )
            self.accept()
        else:
            self.progress_bar.setValue(0)
            # JP: "インストールに失敗、または中止されました。下のログを確認してください。"
            fail_jp = (
                "\u30a4\u30f3\u30b9\u30c8\u30fc\u30eb\u306b\u5931\u6557\u3001"
                "\u307e\u305f\u306f\u4e2d\u6b62\u3055\u308c\u307e\u3057\u305f\u3002"
                "\u4e0b\u306e\u30ed\u30b0\u3092\u78ba\u8a8d\u3057\u3066\u304f\u3060\u3055\u3044\u3002"
            )
            self.lbl_status.setText(
                "Installation failed or was canceled. Check the log below for details."
                if self.lang == "English"
                else fail_jp
            )
            # JP: "閉じる"
            self.btn_action.setText(
                "Close" if self.lang == "English" else "\u9589\u3058\u308b"
            )

    def _cleanup_constraint_file(self):
        if self.constraint_file and os.path.exists(self.constraint_file):
            try:
                os.remove(self.constraint_file)
            except Exception:
                pass
            self.constraint_file = None

    def _is_running(self):
        state_enum = getattr(QtCore.QProcess, "ProcessState", QtCore.QProcess)
        return self.proc.state() != state_enum.NotRunning

    def _on_action_clicked(self):
        if self._is_running():
            self._canceled = True
            self.proc.kill()
            self.proc.waitForFinished(2000)
            self._cleanup_constraint_file()
            self.reject()
        else:
            self._cleanup_constraint_file()
            if self.install_succeeded:
                self.accept()
            else:
                self.reject()

    def closeEvent(self, event):
        if self._is_running():
            self._canceled = True
            self.proc.kill()
            self.proc.waitForFinished(2000)
        self._cleanup_constraint_file()
        super(PackageInstallDialog, self).closeEvent(event)


def _prepare_pip_args(missing_items, target_dir):
    """Build pip arguments while protecting FreeCAD's existing NumPy version."""
    installed_np_ver = None
    try:
        import numpy as _np
        installed_np_ver = _np.__version__
    except Exception:
        pass

    missing_import_names = {item[0] for item in missing_items}
    pip_specs = []
    for imp_name, pkg_spec, _ in missing_items:
        if imp_name == "cv2" and installed_np_ver and "numpy" not in missing_import_names:
            try:
                np_major = int(installed_np_ver.split(".")[0])
            except Exception:
                np_major = 2
            if np_major < 2 and "<" not in pkg_spec and "==" not in pkg_spec:
                pip_specs.append(f"{pkg_spec}<4.12")
            else:
                pip_specs.append(pkg_spec)
        else:
            pip_specs.append(pkg_spec)

    args = [
        "install",
        "--disable-pip-version-check",
        "--prefer-binary",
        "--no-warn-script-location",
        "--target", target_dir,
        "--upgrade",    # Replace a broken or half-installed copy left in the folder
    ]

    constraint_file = None
    if installed_np_ver and "numpy" not in missing_import_names:
        if missing_import_names == {"cv2"}:
            args.append("--no-deps")
        else:
            fd, c_path = tempfile.mkstemp(prefix="cf_pip_constraints_", suffix=".txt")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(f"numpy=={installed_np_ver}\n")
            constraint_file = c_path
            args.extend(["-c", constraint_file])

    args.extend(pip_specs)
    return args, constraint_file


def ensure_packages(requirements, parent=None):
    """
    Check required packages and offer one-click auto-installation if missing.

    requirements: list of (import_name, pip_package_name, display_name)
    """
    lang = get_language()
    target_dir = register_user_package_dir()

    missing = []
    for imp_name, pip_name, disp_name in requirements:
        try:
            importlib.import_module(imp_name)
        except ImportError:
            missing.append((imp_name, pip_name, disp_name))

    if not missing:
        return True

    if parent is None:
        parent = FreeCADGui.getMainWindow()

    bullet_lines = "\n".join([f"  \u30fb{disp} ({pip_n})" for _, pip_n, disp in missing])

    msg = QtWidgets.QMessageBox(parent)
    msg.setIcon(QtWidgets.QMessageBox.Question)
    if lang == "English":
        msg.setWindowTitle("Auto-Install Required Libraries")
        msg.setText(
            f"The following Python libraries are required to use this tool:\n\n"
            f"{bullet_lines}\n\n"
            f"Would you like to download and install them automatically now?\n"
            f"(Internet connection required)"
        )
        btn_install = msg.addButton("Install Now", QtWidgets.QMessageBox.AcceptRole)
        msg.addButton("Cancel", QtWidgets.QMessageBox.RejectRole)
    else:
        # JP: "不足ライブラリの自動インストール"
        msg.setWindowTitle(
            "\u4e0d\u8db3\u30e9\u30a4\u30d6\u30e9\u30ea\u306e"
            "\u81ea\u52d5\u30a4\u30f3\u30b9\u30c8\u30fc\u30eb"
        )
        # JP: "この機能を使用するには、以下のライブラリが必要です：\n\n...\n\n
        #      「今すぐインストール」をクリックしてFreeCADへ自動インストールしますか？\n
        #      （インターネット接続が必要です）"
        prompt_jp = (
            "\u3053\u306e\u6a5f\u80fd\u3092\u4f7f\u7528\u3059\u308b\u306b\u306f\u3001"
            "\u4ee5\u4e0b\u306e\u30e9\u30a4\u30d6\u30e9\u30ea\u304c\u5fc5\u8981\u3067\u3059\uff1a\n\n"
            f"{bullet_lines}\n\n"
            "\u300c\u4eca\u3059\u3050\u30a4\u30f3\u30b9\u30c8\u30fc\u30eb\u300d\u3092"
            "\u30af\u30ea\u30c3\u30af\u3057\u3066FreeCAD\u3078"
            "\u81ea\u52d5\u30a4\u30f3\u30b9\u30c8\u30fc\u30eb\u3057\u307e\u3059\u304b\uff1f\n"
            "\uff08\u30a4\u30f3\u30bf\u30fc\u30cd\u30c3\u30c8\u63a5\u7d9a\u304c\u5fc5\u8981\u3067\u3059\uff09"
        )
        msg.setText(prompt_jp)
        # JP: "今すぐインストール" / "キャンセル"
        btn_install = msg.addButton(
            "\u4eca\u3059\u3050\u30a4\u30f3\u30b9\u30c8\u30fc\u30eb",
            QtWidgets.QMessageBox.AcceptRole
        )
        msg.addButton("\u30ad\u30e3\u30f3\u30bb\u30eb", QtWidgets.QMessageBox.RejectRole)

    msg.setDefaultButton(btn_install)
    _exec_dialog(msg)

    if msg.clickedButton() != btn_install:
        return False

    python_exe = find_freecad_python()
    if not python_exe:
        err_title = "Error" if lang == "English" else "\u30a8\u30e9\u30fc"
        # JP: "FreeCADのPython実行ファイルが見つかりませんでした。"
        no_py_jp = (
            "FreeCAD\u306ePython\u5b9f\u884c\u30d5\u30a1\u30a4\u30eb\u304c"
            "\u898b\u3064\u304b\u308a\u307e\u305b\u3093\u3067\u3057\u305f\u3002"
        )
        err_msg = (
            "Could not locate FreeCAD's bundled Python executable."
            if lang == "English"
            else no_py_jp
        )
        QtWidgets.QMessageBox.critical(parent, err_title, err_msg)
        return False

    pip_args, constraint_file = _prepare_pip_args(missing, target_dir)
    dlg = PackageInstallDialog(
        python_exe, pip_args, target_dir, constraint_file, lang, parent=parent
    )
    res = _exec_dialog(dlg)
    if res != QtWidgets.QDialog.Accepted or not dlg.install_succeeded:
        return False

    site.addsitedir(target_dir)
    importlib.invalidate_caches()

    still_missing = []
    for imp_name, _, disp_name in missing:
        sys.modules.pop(imp_name, None)
        try:
            importlib.import_module(imp_name)
        except Exception as e:
            FreeCAD.Console.PrintError(f"Post-install import failed ({imp_name}): {e}\n")
            still_missing.append(disp_name)

    if still_missing:
        # JP: "FreeCADの再起動が必要です"
        warn_title = (
            "Restart Required"
            if lang == "English"
            else "FreeCAD\u306e\u518d\u8d77\u52d5\u304c\u5fc5\u8981\u3067\u3059"
        )
        # JP: "インストールは完了しましたが、読み込むために一度FreeCADを再起動してください："
        restart_jp = (
            "\u30a4\u30f3\u30b9\u30c8\u30fc\u30eb\u306f\u5b8c\u4e86\u3057\u307e\u3057\u305f\u304c\u3001"
            "\u8aad\u307f\u8fbc\u3080\u305f\u3081\u306b\u4e00\u5ea6FreeCAD\u3092"
            "\u518d\u8d77\u52d5\u3057\u3066\u304f\u3060\u3055\u3044\uff1a\n"
            f"{', '.join(still_missing)}"
        )
        warn_msg = (
            f"Packages were installed, but FreeCAD needs to be restarted to load: {', '.join(still_missing)}"
            if lang == "English"
            else restart_jp
        )
        QtWidgets.QMessageBox.information(parent, warn_title, warn_msg)
        return False

    # JP: "インストール完了"
    done_title = (
        "Installation Complete"
        if lang == "English"
        else "\u30a4\u30f3\u30b9\u30c8\u30fc\u30eb\u5b8c\u4e86"
    )
    # JP: "ライブラリのインストールが完了しました！続けてツールを起動します。"
    done_jp = (
        "\u30e9\u30a4\u30d6\u30e9\u30ea\u306e\u30a4\u30f3\u30b9\u30c8\u30fc\u30eb\u304c"
        "\u5b8c\u4e86\u3057\u307e\u3057\u305f\uff01"
        "\u7d9a\u3051\u3066\u30c4\u30fc\u30eb\u3092\u8d77\u52d5\u3057\u307e\u3059\u3002"
    )
    done_msg = (
        "Required libraries have been installed! Opening the tool now."
        if lang == "English"
        else done_jp
    )
    QtWidgets.QMessageBox.information(parent, done_title, done_msg)
    return True