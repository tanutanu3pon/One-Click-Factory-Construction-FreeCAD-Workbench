# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
"""
FreeCADの中で動く「受付」。
・このパソコンの中（127.0.0.1）からの接続だけを受ける
・始めるたびに新しい合言葉を作り、合言葉のない頼みは断る
・モデルの操作は、必ずFreeCAD本体の流れ（メインスレッド）で1つずつ行う
"""
import hmac
import json
import os
import queue
import secrets
import socketserver
import threading
import time

from .lang import base

MAX_BYTES = 1_000_000


class Job:
    def __init__(self, tool, args):
        self.tool, self.args = tool, args
        self.answer, self.state = None, "waiting"
        self.lock, self.done = threading.Lock(), threading.Event()

    def begin(self):
        with self.lock:
            if self.state != "waiting":
                return False
            self.state = "running"
            return True

    def cancel(self):
        """まだ始まっていなければ取りやめる。待ちきれなかった頼みが後から動くのを防ぐ"""
        with self.lock:
            if self.state != "waiting":
                return False
            self.state = "cancelled"
            return True


class Bridge:
    def __init__(self, run_tool, session_path, wait=120):
        self.run_tool, self.session_path, self.wait = run_tool, session_path, wait
        self.jobs, self.server, self.token = queue.Queue(), None, ""
        self.last_request = None                     # 最後に頼まれた時刻（画面に出す）

    @property
    def running(self):
        return self.server is not None

    def start(self):
        if self.running:
            return
        self.token = token = secrets.token_urlsafe(32)
        bridge = self

        class Handler(socketserver.StreamRequestHandler):
            timeout = 10

            def handle(self):
                try:
                    line = self.rfile.readline(MAX_BYTES + 1)
                    if len(line) > MAX_BYTES:
                        return
                    req = json.loads(line.decode("utf-8"))
                    given = req.get("token") if isinstance(req, dict) else None
                    if not isinstance(given, str) or not hmac.compare_digest(given.encode(), token.encode()):
                        return
                    if req.get("tool") != "ping":
                        bridge.last_request = time.time()
                    answer = bridge.submit(req.get("tool"), req.get("args") or {})
                    self.wfile.write(json.dumps(answer, ensure_ascii=False).encode("utf-8") + b"\n")
                except (OSError, ValueError):
                    return

        class Server(socketserver.ThreadingTCPServer):
            daemon_threads = True
            allow_reuse_address = False

            def handle_error(self, request, client_address):
                pass

        self.server = Server(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        try:
            folder = os.path.dirname(self.session_path)
            os.makedirs(folder, exist_ok=True)
            tmp = self.session_path + ".tmp"
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"port": self.server.server_address[1], "token": token}, f)
            os.replace(tmp, self.session_path)
        except OSError:
            self.stop()
            raise

    def stop(self):
        if not self.running:
            return
        server, self.server = self.server, None
        server.shutdown()
        server.server_close()
        while True:
            try:
                job = self.jobs.get_nowait()
            except queue.Empty:
                break
            if job.cancel():
                job.answer = {"ok": False, "error": base("AI連携が停止されました。", "The AI link was stopped.")}
                job.done.set()
        try:                                         # ほかのFreeCADが始めた連携の情報は消さない
            with open(self.session_path, encoding="utf-8") as f:
                mine = json.load(f).get("token") == self.token
            if mine:
                os.remove(self.session_path)
        except (OSError, ValueError):
            pass

    def submit(self, tool, args, local=False):
        """順番待ちに入れて、結果を待つ。local=True はFreeCADの中の会話画面からの頼み"""
        if tool == "ping":
            return {"ok": True, "result": {}}
        if not local and not self.running:
            return {"ok": False, "error": base("AI連携は停止しています。", "The AI link is stopped.")}
        job = Job(tool, args)
        self.jobs.put(job)
        if not job.done.wait(self.wait):
            if job.cancel():
                return {"ok": False, "error": base("FreeCADが別の作業中のため、実行しませんでした。", "FreeCAD was busy with something else, so this was not run.")}
            return {"ok": False, "error": base("時間がかかっています。まだ処理中かもしれないので、"
                                          "同じ操作を繰り返さず、FreeCADの画面を確かめてください。",
                "This is taking a while and may still be running. Do not repeat it; check the FreeCAD screen.")}
        return job.answer

    def pump(self):
        """FreeCAD本体のタイマーから呼ばれる。頼みを1つだけ実行する"""
        try:
            job = self.jobs.get_nowait()
        except queue.Empty:
            return
        if not job.begin():
            return
        try:
            job.answer = self.run_tool(job.tool, job.args)
        except Exception as e:
            job.answer = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        finally:
            job.state = "done"
            job.done.set()
