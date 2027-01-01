# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
"""FreeCADの右側に出る操作画面。「はじめに」「Claude」「Ollama」「ボタン」の4枚"""
import html
import json
import os
import time

import FreeCAD
import FreeCADGui

from . import buttons, claude_config, ollama, state
from .lang import show, tr
from .qt import QtCore, QtGui, QtWidgets

EXAMPLES = (
    tr("直径90mm、厚さ5mmのコースターを作って", "Make a coaster 90 mm in diameter and 5 mm thick"),
    tr("そのコースターの外側に、直径5mmの穴を12個、円形に並べてあけて",
        "Cut 12 holes, 5 mm in diameter, in a circle near the edge of that coaster"),
    tr("上の縁を1mm丸めて", "Round the top edge by 1 mm"),
    tr("幅80、奥行60、高さ30の箱を作って。壁の厚さは2.4mmで、上は開けて",
        "Make a box 80 wide, 60 deep and 30 high, with 2.4 mm walls and an open top"),
    tr("コースターをSTLで書き出して", "Export the coaster as STL"),
)
BIG = "QPushButton{padding:8px;font-weight:bold;background:#1B365D;color:white;border-radius:4px;}" \
      "QPushButton:disabled{background:#9AA5B1;}"


def icon(name):
    return QtGui.QIcon(os.path.join(state.ICONS, name + ".svg"))


def _text(words, small=False):
    label = QtWidgets.QLabel(words)
    label.setWordWrap(True)
    label.setTextFormat(QtCore.Qt.RichText)
    label.setOpenExternalLinks(True)
    if small:
        label.setStyleSheet("color:#6E737D;")
    return label


def _button(words, func, big=False):
    b = QtWidgets.QPushButton(words)
    b.clicked.connect(lambda *_a: func())
    if big:
        b.setStyleSheet(BIG)
    return b


def _page(*items):
    """縦に並べ、狭いときはスクロールできる1枚"""
    inner = QtWidgets.QWidget()
    box = QtWidgets.QVBoxLayout(inner)
    for item in items:
        if isinstance(item, tuple):
            row = QtWidgets.QHBoxLayout()
            for w in item:
                row.addWidget(w)
            box.addLayout(row)
        else:
            box.addWidget(item)
    box.addStretch(1)
    area = QtWidgets.QScrollArea()
    area.setWidgetResizable(True)
    area.setWidget(inner)
    return area


class Panel(QtWidgets.QDockWidget):
    def __init__(self, parent):
        super().__init__(tr("KOTOHORI ― 言葉で、彫る。", "KOTOHORI - Carve with words"), parent)
        self.setObjectName("KotohoriPanel")
        self.talk = ollama.Conversation(state.local_tool, buttons.names)
        self.log, self.reply, self.ticks = [], "", 0
        self.wait, self.started, self.shown = "", 0.0, -1
        self.tabs = QtWidgets.QTabWidget()
        self.tabs.addTab(self._home(), icon("guide"), tr("はじめに", "Start"))
        self.tabs.addTab(self._claude(), icon("claude"), "Claude")
        self.tabs.addTab(self._ollama(), icon("ollama"), "Ollama")
        self.shelf = buttons.Shelf()
        self.tabs.addTab(self.shelf, icon("buttons"), tr("ボタン", "Buttons"))
        self.tabs.currentChanged.connect(self._tab_changed)
        self.setWidget(self.tabs)
        self.setMinimumWidth(340)
        self.refresh_claude()

    # ------------------------------------------------------------ はじめに
    def _home(self):
        def card(name, words, page):
            b = QtWidgets.QToolButton()
            b.setIcon(icon(name))
            b.setIconSize(QtCore.QSize(56, 56))
            b.setText(words)
            b.setToolButtonStyle(QtCore.Qt.ToolButtonTextUnderIcon)
            b.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
            b.setMinimumHeight(110)
            b.clicked.connect(lambda *_a: self.show_page(page))
            return b
        return _page(
            _text(tr("<h3>どのAIと作りますか？</h3>", "<h3>Which AI do you want to build with?</h3>")),
            (card("claude", tr("Claudeとつなぐ", "Connect Claude"), 1), card("ollama", tr("Ollamaで作る", "Build with Ollama"), 2)),
            (card("buttons", tr("マイボタン（AIなしで作る）", "My Buttons (no AI needed)"), 3),),
            _text(tr("<table cellpadding='4'>"
                  "<tr><td></td><td><b>Claude</b></td><td><b>Ollama</b></td></tr>"
                  "<tr><td>話す場所</td><td>Claudeのアプリ</td><td>この画面</td></tr>"
                  "<tr><td>インターネット</td><td>必要</td><td>不要（モデルの入手後）</td></tr>"
                  "<tr><td>得意なこと</td><td>複雑な形、相談しながらの設計</td><td>簡単な形、外に出せないデータ</td></tr>"
                  "<tr><td>速さ</td><td>安定</td><td>パソコンの性能しだい</td></tr></table>",
                "<table cellpadding='4'><tr><td></td><td><b>Claude</b></td><td><b>Ollama</b></td></tr><tr><td>Where you "
                "talk</td><td>Claude app</td><td>This panel</td></tr><tr><td>Internet</td><td>Required</td><td>Not needed (after "
                "getting a model)</td></tr><tr><td>Good at</td><td>Complex shapes, designing together</td><td>Simple shapes, "
                "private data</td></tr><tr><td>Speed</td><td>Steady</td><td>Depends on your computer</td></tr></table>")),
            _text(tr("<b>困ったときは</b><br>・AIの操作は、1回ごとに Ctrl＋Z で戻せます。<br>"
                  "・うまく動かないときは、下の「自己診断」を押してください。",
                "<b>If you get stuck</b><br>- Undo each AI action with Ctrl+Z.<br>- If something does not work, press "
                "\"Self-Test\" below."), True),
            _button(tr("自己診断", "Self-Test"), state.self_test))

    # ------------------------------------------------------------ Claude
    def _claude(self):
        self.link_state, self.reg_state, self.seen = _text(""), _text(""), _text("", True)
        self.link_button = _button(tr("連携を開始", "Start link"), self.toggle_link, True)
        self.auto = QtWidgets.QCheckBox(tr("次から、KOTOHORIを開いたら自動で開始する", "Start automatically when KOTOHORI opens"))
        self.auto.setChecked(state.auto_start())
        self.auto.toggled.connect(state.set_auto_start)
        self.samples = QtWidgets.QComboBox()
        self.samples.addItems(EXAMPLES)
        return _page(
            _text(tr("<h3>Claudeとつなぐ</h3>Claudeのパソコン用アプリに話しかけて作ります。",
                "<h3>Connect Claude</h3>Build by talking to the Claude desktop app.")),
            _text(tr("<b>手順1　FreeCAD側の受付を開く</b>", "<b>Step 1: Open the link in FreeCAD</b>")), self.link_state, self.link_button, self.auto,
            _text(tr("<b>手順2　Claudeに登録する（最初の1回だけ）</b><br>先に、Claudeを完全に終了します。"
                  "画面右下、時計の近くにあるClaudeのアイコンを右クリックし、終了を選びます。",
                "<b>Step 2: Register with Claude (first time only)</b><br>First, quit Claude completely. On Windows, right-click "
                "the Claude icon near the clock and choose Quit.")),
            self.reg_state, _button(tr("Claudeに自動で登録", "Register with Claude"), self.register, True),
            (_button(tr("設定をコピー", "Copy settings"), self.copy_config), _button(tr("登録を外す", "Unregister"), self.unregister)),
            _text(tr("<b>手順3　Claudeを開き直して話しかける</b><br>例文をコピーして、Claudeに貼り付けてみましょう。"
                  "道具を使ってよいか聞かれたら、内容を読んで許可します。",
                "<b>Step 3: Reopen Claude and talk</b><br>Copy an example and paste it into Claude. When asked whether a tool "
                "may be used, read the request and allow it.")),
            self.samples, _button(tr("例文をコピー", "Copy example"), self.copy_sample), self.seen,
            _text(tr("<font color='#B9770E'><b>⚠ つないだAIアプリは、あなたと同じ権限で動きます。</b></font><br>"
                  "KOTOHORIの道具はプログラムを実行できませんが、AIアプリがほかに持つ道具は制限できません。"
                  "使わないときは、連携を停止してください。",
                "<font color='#B9770E'><b>⚠ Connected AI agents act with your full user permissions.</b></font><br>"
                "KOTOHORI's tools cannot run code, but KOTOHORI cannot limit other tools the AI app has. "
                "Stop the link when you are not using it.")),
            _text(tr("※モデルの名前、寸法、画面の画像はClaudeへ送られます。外に出せない図面にはOllamaを使ってください。",
                "Note: Model names, sizes and images of the view are sent to Claude. Use Ollama for drawings you cannot share."), True))

    def refresh_claude(self):
        on = state.bridge.running
        self.link_state.setText(tr("<font color='#2E8B57'>● 開始しています</font>", "<font color='#2E8B57'>● Running</font>") if on
                                else tr("<font color='#C0392B'>● 止まっています</font>", "<font color='#C0392B'>● Stopped</font>"))
        self.link_button.setText(tr("連携を停止", "Stop link") if on else tr("連携を開始", "Start link"))
        path, entry = claude_config.find_config(), state.claude_entry()
        if path is None:
            words = tr("<font color='#C0392B'>● Claudeのアプリが見つかりません。</font>" 
            "<a href='https://claude.ai/download'>入手先を開く</a>",
                "<font color='#C0392B'>● The Claude app was not found. </font><a href='https://claude.ai/download'>Get it here</a>")
        elif claude_config.is_registered(path, entry):
            words = tr("<font color='#2E8B57'>● 登録済みです</font>", "<font color='#2E8B57'>● Registered</font>")
        else:
            words = tr("<font color='#C0392B'>● まだ登録していません</font>",
                "<font color='#C0392B'>● Not registered yet</font>")
        self.reg_state.setText(words)

    def refresh_seen(self):
        when = state.bridge.last_request
        self.seen.setText(tr("Claudeからの操作：", "Last request from Claude: ") + (time.strftime(tr("%H:%M:%S に届きました", "%H:%M:%S"), time.localtime(when))
                                             if when else tr("まだ届いていません", "none yet")))

    def toggle_link(self):
        try:
            state.stop_link() if state.bridge.running else state.open_link()
        except OSError as e:
            state.say(tr(f"開始できませんでした。\n{e}", f"The link could not be started.\n{e}"), True)
        self.refresh_claude()

    def register(self):
        path, entry = claude_config.find_config(), state.claude_entry()
        if entry is None:
            state.say(tr("FreeCADに付属するPythonが見つかりませんでした。", "The Python that comes with FreeCAD was not found."), True)
            return
        if path is None:
            state.say(tr("Claudeのパソコン用アプリが見つかりませんでした。\n"
                      "アプリを入れて一度開いてから、もう一度押してください。",
                "The Claude desktop app was not found.\nInstall it, open it once, and press this button again."), True)
            return
        box = QtWidgets.QMessageBox
        if box.question(self, "KOTOHORI", tr("Claudeの設定ファイルに、KOTOHORIを追加します。\n"
                        "ほかの設定は変えず、元のファイルの控えも残します。\n\n"
                        f"{path}\n\nClaudeを完全に終了しましたか？",
            "KOTOHORI will be added to the Claude settings file.\nOther settings are kept, and a backup of the original file "
            f"is saved.\n\n{path}\n\nHave you quit Claude completely?")) != box.Yes:
            return
        try:
            claude_config.register(path, entry)
        except claude_config.ConfigError as e:
            state.say(show(str(e)), True)
            return
        self.refresh_claude()
        state.say(tr("登録しました。\n\nClaudeを開き直して、例文を貼り付けてみてください。",
            "Registered.\n\nReopen Claude and paste an example."))

    def unregister(self):
        path = claude_config.find_config()
        try:
            done = path and claude_config.unregister(path)
        except claude_config.ConfigError as e:
            state.say(show(str(e)), True)
            return
        self.refresh_claude()
        state.say(tr("登録を外しました。Claudeを開き直すと反映されます。", "Unregistered. This takes effect when you reopen Claude.") if done else tr("登録はありませんでした。", "It was not registered."))

    def copy_config(self):
        text = json.dumps({"mcpServers": {claude_config.KEY: state.claude_entry()}}, ensure_ascii=False, indent=2)
        QtWidgets.QApplication.clipboard().setText(text)
        state.say(tr("設定をコピーしました。\n自動の登録がうまくいかないときに、Claudeの設定ファイルへ貼り付けます。\n\n",
            "Settings copied.\nIf automatic registration does not work, paste them into the Claude settings file.\n\n") + text)

    def copy_sample(self):
        QtWidgets.QApplication.clipboard().setText(self.samples.currentText())

    # ------------------------------------------------------------ Ollama
    def _ollama(self):
        self.ollama_state = _text("")
        self.model = QtWidgets.QComboBox()
        self.model.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        self.fast = QtWidgets.QCheckBox(tr("速さを優先する（考え込みを省く）", "Prefer speed (skip long thinking)"))
        self.fast.setChecked(state.params().GetBool("Fast", True))
        self.fast.toggled.connect(lambda on: state.params().SetBool("Fast", bool(on)))
        self.view = QtWidgets.QTextBrowser()
        self.view.setMinimumHeight(180)
        self.view.setOpenExternalLinks(True)
        self.example = QtWidgets.QComboBox()
        self.example.addItem(tr("例文を選ぶと、下の欄に入ります", "Choose an example to fill the box below"))
        self.example.addItems(EXAMPLES)
        self.example.activated.connect(self._use_example)
        self.input = QtWidgets.QPlainTextEdit()
        self.input.setPlaceholderText(tr("作りたい物を日本語で書いてください（Ctrl＋Enterで送信）", "Describe what you want to make (Ctrl+Enter to send)"))
        self.input.setMaximumHeight(80)
        self.input.installEventFilter(self)
        self.send_button = _button(tr("作ってもらう", "Build it"), self.send, True)
        self.stop_button = _button(tr("止める", "Stop"), self.talk.stop)
        self.stop_button.setEnabled(False)
        page = QtWidgets.QWidget()
        box = QtWidgets.QVBoxLayout(page)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel(tr("モデル", "Model")))
        row.addWidget(self.model, 1)
        row.addWidget(_button(tr("更新", "Refresh"), self.refresh_ollama))
        box.addWidget(self.ollama_state)
        box.addLayout(row)
        box.addWidget(self.fast)
        box.addWidget(self.view, 1)
        box.addWidget(self.example)
        box.addWidget(self.input)
        box.addWidget(_text(tr("AIは、開いている書類をあなたの権限で直接変えます。使えるのは決められた道具だけで、Ctrl＋Z で戻せます。",
            "The AI changes the open document directly, with your permissions. It can use only fixed tools, and Ctrl+Z undoes each action."), True))
        row = QtWidgets.QHBoxLayout()
        for w in (self.send_button, self.stop_button, _button(tr("1つ戻す", "Undo"), self.undo), _button(tr("新しい会話", "New chat"), self.clear)):
            row.addWidget(w)
        box.addLayout(row)
        return page

    def _guide(self, reason):
        return (tr(f"<p><b>{html.escape(reason)}</b></p><h3>Ollamaの準備</h3><ol>"
                "<li><a href='https://ollama.com/download'>Ollamaの公式サイト</a>から入手して、入れます。</li>"
                "<li>Windowsの「ターミナル」を開き、次のどれか1つを入力してEnterを押します。"
                "<ul><li>軽め：<code>ollama pull qwen3.5:4b</code></li>"
                "<li>標準：<code>ollama pull qwen3.5:9b</code>（グラフィックメモリ8GB以上が目安）</li>"
                "<li>高性能：<code>ollama pull gpt-oss:20b</code>（16GB以上が目安）</li></ul></li>"
                "<li>終わったら、上の「更新」を押します。</li></ol>"
                "<p>インターネットが必要なのは、この準備のときだけです。"
                "会話とモデル作りは、このパソコンの中だけで行います。</p>",
            f"<p><b>{html.escape(reason)}</b></p><h3>Setting up Ollama</h3><ol><li>Get it from the <a "
            "href='https://ollama.com/download'>Ollama website</a> and install it.</li><li>Open a terminal, type one of "
            "these and press Enter.<ul><li>Light: <code>ollama pull qwen3.5:4b</code></li><li>Standard: <code>ollama pull "
            "qwen3.5:9b</code> (about 8 GB of graphics memory or more)</li><li>High-end: <code>ollama pull "
            "gpt-oss:20b</code> (about 16 GB or more)</li></ul></li><li>When it finishes, press \"Refresh\" "
            "above.</li></ol><p>The internet is needed only for this setup. Chatting and building stay on this computer.</p>"))

    def refresh_ollama(self):
        old = self.model.currentText()
        self.model.clear()
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            good, bad = ollama.Client().models()
            reason = tr("使えるモデルが、まだありません。", "There are no usable models yet.")
        except ollama.OllamaError as e:
            good, bad, reason = [], [], show(str(e))
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.model.addItems(good)
        keep = old or state.params().GetString("OllamaModel", "")
        if keep in good:
            self.model.setCurrentIndex(good.index(keep))
        if good:
            self.ollama_state.setText(tr("<font color='#2E8B57'>● このパソコンのOllamaとつながっています</font>",
                "<font color='#2E8B57'>● Connected to Ollama on this computer</font>"))
        else:
            self.ollama_state.setText(tr("<font color='#C0392B'>● 準備が必要です</font>", "<font color='#C0392B'>● Setup needed</font>"))
        if not self.log:
            words = tr("<p>作りたい物を、下の欄に日本語で書いてください。<br>寸法を具体的に書くほど、うまく作れます。</p>",
                "<p>Describe what you want to make in the box below.<br>Exact sizes give better results.</p>") \
                if good else self._guide(reason)
            if bad:
                words += tr("<p><font color='#6E737D'>使えないモデル：<br>",
                    "<p><font color='#6E737D'>Models that cannot be used:<br>") + "<br>".join(
                    tr(f"・{html.escape(str(n))}（{html.escape(show(why))}）",
                        f"- {html.escape(str(n))} ({html.escape(show(why))})") for n, why in bad) + "</font></p>"
            self.view.setHtml(words)
        self.send_button.setEnabled(bool(good) and not self.talk.busy)

    def _use_example(self, index):
        if index > 0:
            self.input.setPlainText(EXAMPLES[index - 1])
            self.example.setCurrentIndex(0)

    def eventFilter(self, watched, event):
        if watched is getattr(self, "input", None) and event.type() == QtCore.QEvent.KeyPress \
                and event.key() in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter) \
                and event.modifiers() & QtCore.Qt.ControlModifier:
            self.send()
            return True
        return super().eventFilter(watched, event)

    def send(self):
        text, model = self.input.toPlainText().strip(), self.model.currentText()
        if not text or not model or self.talk.busy:
            return
        if not self.talk.send(model, text, self.fast.isChecked()):
            return
        state.params().SetString("OllamaModel", model)
        self.input.clear()
        self.log.append(tr(f"<p><b>あなた</b><br>{self._plain(text)}</p>", f"<p><b>You</b><br>{self._plain(text)}</p>"))
        self.reply = ""
        self.send_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.started, self.shown = time.time(), -1
        self.wait = tr("モデルを準備しています…", "Preparing the model...")
        self._draw(self.wait)

    def undo(self):
        if self.talk.busy:
            return
        answer = state.run_tool("undo", {})
        self.log.append(self._note(tr("1つ戻しました。", "Undone.") if answer["ok"] else show(answer["error"]), answer["ok"]))
        self._draw()

    def clear(self):
        if self.talk.busy:
            return
        self.talk.clear()
        self.log, self.reply = [], ""
        self.refresh_ollama()

    def _elapsed(self):
        s = int(time.time() - self.started)
        return tr(f"{s // 60}分{s % 60}秒", f"{s // 60} min {s % 60} s") if s >= 60 else tr(f"{s}秒", f"{s} s")

    @staticmethod
    def _plain(text):
        return html.escape(text).replace("\n", "<br>")

    def _note(self, text, good):
        return f"<p><font color='{'#2E8B57' if good else '#C0392B'}'>{'✓' if good else '×'} {self._plain(text)}</font></p>"

    def _flush(self):
        if self.reply.strip():
            self.log.append(f"<p><b>AI</b><br>{self._plain(self.reply.strip())}</p>")
        self.reply = ""

    def _draw(self, wait=""):
        words = "".join(self.log)
        if self.reply.strip():
            words += f"<p><b>AI</b><br>{self._plain(self.reply.strip())}</p>"
        if wait:
            words += f"<p><font color='#6E737D'>{html.escape(wait)}</font></p>"
        self.view.setHtml(words)
        bar = self.view.verticalScrollBar()
        bar.setValue(bar.maximum())

    def tick(self):
        """FreeCAD本体のタイマーから呼ばれる。AIから届いた出来事を画面に出す"""
        changed = False
        while not self.talk.events.empty():
            kind, data = self.talk.events.get()
            changed = True
            if kind == "text":
                self.reply, self.wait = self.reply + data, ""
            elif kind == "thinking":
                self._flush()
                self.wait = tr("考えています…", "Thinking...")
            elif kind == "tool":
                self._flush()
                title, good, error = data
                self.log.append(self._note(show(title) + ("" if good else tr("：", ": ") + show(error)), good))
            elif kind == "doubt":
                self._flush()
                self.log.append(tr("<p><font color='#B9770E'>↻ 頼まれた形と違うため、やり直させています</font></p>",
                    "<p><font color='#B9770E'>↻ This differs from your request, so the AI is trying again</font></p>"))
            elif kind == "fact":
                self._flush()
                self.log.append(f"<p><font color='#1F618D'>📏 {self._plain(show(data))}</font></p>")
            elif kind in ("error", "stopped"):
                self._flush()
                self.log.append(self._note(show(data) if data else tr("止めました。", "Stopped."), False))
            elif kind == "done":
                self._flush()
                self.wait = ""
                self.log.append(tr(f"<p><font color='#6E737D'>所要時間 {self._elapsed()}</font></p>",
                    f"<p><font color='#6E737D'>Time: {self._elapsed()}</font></p>"))
                self.stop_button.setEnabled(False)
                self.send_button.setEnabled(self.model.count() > 0)
        second = int(time.time() - self.started)
        if changed or (self.wait and second != self.shown):
            self.shown = second
            self._draw(f"{self.wait} {self._elapsed()}" if self.wait else "")
        self.ticks += 1
        if self.ticks % 20 == 0 and self.isVisible():
            self.refresh_seen()

    # ------------------------------------------------------------ 共通
    def _tab_changed(self, index):
        if index == 1:
            self.refresh_claude()
        elif index == 2:
            self.refresh_ollama()
        elif index == 3:
            self.shelf.refresh()

    def show_page(self, index):
        self.show()
        self.raise_()
        if self.tabs.currentIndex() == index:
            self._tab_changed(index)
        else:
            self.tabs.setCurrentIndex(index)


_panel = None


def get():
    global _panel
    if _panel is None:
        main = FreeCADGui.getMainWindow()
        _panel = Panel(main)
        main.addDockWidget(QtCore.Qt.RightDockWidgetArea, _panel)
        main.resizeDocks([_panel], [620], QtCore.Qt.Vertical)
        state.on_tick(_panel.tick)
    return _panel
