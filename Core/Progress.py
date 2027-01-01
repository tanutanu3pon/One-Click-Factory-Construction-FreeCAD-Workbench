# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/Progress.py
# Pure-ASCII source file to avoid Shift-JIS / UTF-8 encoding issues on Windows.
import FreeCADGui
from Core.QtCompat import QtWidgets, QtCore

_ACTIVE_MANAGERS = []


def _get_exclude_input_flag():
    """Return ExcludeUserInputEvents flag compatible with PySide2 and PySide6."""
    if hasattr(QtCore.QEventLoop, "ProcessEventsFlag"):
        return QtCore.QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents
    return QtCore.QEventLoop.ExcludeUserInputEvents


def _safe_translate(text):
    """Translate progress text according to current language setting if available."""
    if not text:
        return text
    try:
        import Core.Language as Language
        import Core.Controller as Controller
        lang = Language.get_language()
        return Controller.translate_text(text, lang)
    except Exception:
        return text


def _restore_main_window_updates():
    """Re-enable main window updates and flush pending paint events."""
    main_win = FreeCADGui.getMainWindow()
    if main_win is not None:
        if not main_win.updatesEnabled():
            main_win.setUpdatesEnabled(True)
        main_win.update()
    QtWidgets.QApplication.processEvents(_get_exclude_input_flag())


def suspend_active_progress_for_modal():
    """Hide active progress dialogs and restore painting before a modal dialog opens."""
    if not _ACTIVE_MANAGERS:
        return
    for mgr in list(_ACTIVE_MANAGERS):
        try:
            mgr.suspend_for_dialog()
        except Exception:
            pass
    _restore_main_window_updates()


def _localized(args):
    """お知らせの窓に出す英語の文を、3つ目からの言語に訳す（日本語と英語では、そのまま）"""
    try:
        from Core.Language import localize
        return tuple(localize(a) if isinstance(a, str) else a for a in args)
    except Exception:
        return args


def _install_modal_dialog_hooks():
    """Hook modal dialogs so main window updates are restored before showing messages."""
    if getattr(QtWidgets.QMessageBox, "_cf_progress_hooked", False):
        return

    def _make_static_wrapper(orig_fn):
        @staticmethod
        def _wrapped(*args, **kwargs):
            suspend_active_progress_for_modal()
            return orig_fn(*_localized(args), **kwargs)
        return _wrapped

    def _make_instance_wrapper(orig_method):
        def _wrapped(self, *args, **kwargs):
            suspend_active_progress_for_modal()
            return orig_method(self, *args, **kwargs)
        return _wrapped

    try:
        for static_name in ("information", "warning", "critical", "question", "about", "aboutQt"):
            orig = getattr(QtWidgets.QMessageBox, static_name, None)
            if callable(orig):
                setattr(QtWidgets.QMessageBox, static_name, _make_static_wrapper(orig))

        orig_exec = getattr(QtWidgets.QMessageBox, "exec", None)
        orig_exec_ = getattr(QtWidgets.QMessageBox, "exec_", None)
        if callable(orig_exec):
            setattr(QtWidgets.QMessageBox, "exec", _make_instance_wrapper(orig_exec))
        if callable(orig_exec_):
            setattr(QtWidgets.QMessageBox, "exec_", _make_instance_wrapper(orig_exec_))

        for inp_name in ("getDouble", "getInt", "getText", "getMultiLineText", "getItem"):
            orig = getattr(QtWidgets.QInputDialog, inp_name, None)
            if callable(orig):
                setattr(QtWidgets.QInputDialog, inp_name, _make_static_wrapper(orig))

        for fd_name in ("getOpenFileName", "getOpenFileNames", "getSaveFileName", "getExistingDirectory"):
            orig = getattr(QtWidgets.QFileDialog, fd_name, None)
            if callable(orig):
                setattr(QtWidgets.QFileDialog, fd_name, _make_static_wrapper(orig))

        QtWidgets.QMessageBox._cf_progress_hooked = True
    except Exception:
        pass


_install_modal_dialog_hooks()


class ProgressManager:
    def __init__(self):
        self.pd = None
        self.doc = None
        self._closed = False
        self._paused_for_modal = False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    def start(self, title, initial_text):
        if self.pd is not None:
            self.close()

        for stale in list(_ACTIVE_MANAGERS):
            if stale.pd is None or not stale.pd.isVisible():
                stale.close()

        self._closed = False
        self._paused_for_modal = False

        main_win = FreeCADGui.getMainWindow()
        if main_win is not None:
            main_win.setUpdatesEnabled(True)

        trans_title = _safe_translate(title)
        trans_text = _safe_translate(initial_text)

        self.pd = QtWidgets.QProgressDialog(trans_text, None, 0, 100, None)
        self.pd.setWindowTitle(trans_title)
        self.pd.setMinimumDuration(0)
        self.pd.setAutoReset(False)
        self.pd.setAutoClose(False)
        self.pd.setMinimumWidth(340)

        # WindowFlags compatible with PySide2 and PySide6
        if hasattr(QtCore.Qt, "WindowType"):
            flags = (
                QtCore.Qt.WindowType.Window
                | QtCore.Qt.WindowType.WindowTitleHint
                | QtCore.Qt.WindowType.CustomizeWindowHint
            )
        else:
            flags = (
                QtCore.Qt.Window
                | QtCore.Qt.WindowTitleHint
                | QtCore.Qt.CustomizeWindowHint
            )
        self.pd.setWindowFlags(flags)

        # WindowModality compatible with PySide2 and PySide6
        if hasattr(QtCore.Qt, "WindowModality"):
            modality = QtCore.Qt.WindowModality.ApplicationModal
        else:
            modality = QtCore.Qt.ApplicationModal
        self.pd.setWindowModality(modality)

        if main_win is not None:
            try:
                mw_geo = main_win.frameGeometry()
                hint = self.pd.sizeHint()
                w = max(340, hint.width())
                h = max(110, hint.height())
                self.pd.move(
                    mw_geo.center().x() - (w // 2),
                    mw_geo.center().y() - (h // 2)
                )
            except Exception:
                pass

        self.pd.setValue(0)
        self.pd.show()

        if self not in _ACTIVE_MANAGERS:
            _ACTIVE_MANAGERS.append(self)

        QtWidgets.QApplication.processEvents()
        if main_win is not None:
            main_win.setUpdatesEnabled(False)

    def suspend_for_dialog(self):
        """Hide progress window temporarily before displaying a modal dialog."""
        if self._closed or self._paused_for_modal:
            return
        self._paused_for_modal = True
        if self.pd is not None:
            try:
                self.pd.hide()
            except Exception:
                pass

    def update(self, percent, text=None):
        if self._closed or self.pd is None:
            return

        pct = max(0, min(100, int(percent)))

        if self._paused_for_modal and pct < 100:
            self._paused_for_modal = False
            self.pd.show()
            QtWidgets.QApplication.processEvents()
            main_win = FreeCADGui.getMainWindow()
            if main_win is not None:
                main_win.setUpdatesEnabled(False)

        if text:
            trans_text = _safe_translate(text)
            self.pd.setLabelText(f"{trans_text} ({pct}%)")
        self.pd.setValue(pct)
        QtWidgets.QApplication.processEvents()

        if pct >= 100:
            self.close()

    def close(self):
        self._closed = True
        self._paused_for_modal = False

        if self in _ACTIVE_MANAGERS:
            _ACTIVE_MANAGERS.remove(self)

        pd_ref = self.pd
        self.pd = None
        if pd_ref is not None:
            try:
                pd_ref.hide()
                pd_ref.close()
                pd_ref.deleteLater()
            except RuntimeError:
                pass
            except Exception:
                pass

        has_running = any(not m._paused_for_modal for m in _ACTIVE_MANAGERS)
        if not has_running:
            _restore_main_window_updates()