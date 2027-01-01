# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
"""
AIアプリとFreeCADをつなぐ「通訳」。AIアプリがこのファイルを起動する。
Pythonの標準機能だけで動くので、追加のインストールはいらない。
標準出力はAIとの会話専用。ほかの文字を出すと会話が壊れるため、記録は標準エラーへ出す。
"""
import json
import os
import socket
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import toolspec  # noqa: E402
from lang import ai  # noqa: E402

NEW = "2026-07-28"                                  # 握手なしの新しい方式
OLD = ["2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"]   # 最初に握手する方式
META = "io.modelcontextprotocol/"
INFO = {"name": "kotohori", "title": "KOTOHORI", "version": toolspec.VERSION}
NOT_RUNNING = (ai("FreeCADにつながりません。FreeCADを開き、KOTOHORIの「Claudeとつなぐ」の画面で"
               "「連携を開始」を押してから、もう一度試してください。",
    "Cannot reach FreeCAD. Open FreeCAD, press \"Start link\" on the \"Connect Claude\" page of KOTOHORI, and try again."))


class RpcError(Exception):
    def __init__(self, code, message, data=None):
        super().__init__(message)
        self.code, self.data = code, data


def ask_freecad(session_path, request, timeout=150):
    """合言葉を付けてFreeCADに頼み、答えを受け取る"""
    try:
        with open(session_path, encoding="utf-8") as f:
            session = json.load(f)
        body = dict(request, token=session["token"])
        with socket.create_connection(("127.0.0.1", int(session["port"])), timeout=5) as s:
            s.settimeout(timeout)
            s.sendall(json.dumps(body).encode("utf-8") + b"\n")
            with s.makefile("rb") as f:
                line = f.readline()
        if not line:
            raise OSError("no answer")
        return json.loads(line.decode("utf-8"))
    except socket.timeout:
        return {"ok": False, "error": ai("FreeCADの返事に時間がかかっています。画面を確かめてください。",
            "FreeCAD is taking a long time to answer. Check its screen.")}
    except (OSError, ValueError, KeyError):
        return {"ok": False, "error": NOT_RUNNING}


def call_tool(session_path, params):
    name, args = params.get("name"), params.get("arguments") or {}
    if name not in toolspec.BY_NAME:
        raise RpcError(-32602, f"Unknown tool: {name}")
    try:
        answer = ask_freecad(session_path, {"tool": name, "args": toolspec.validate(name, args)})
    except toolspec.ToolError as e:
        answer = {"ok": False, "error": str(e)}
    if not answer.get("ok"):
        return {"content": [{"type": "text", "text": answer.get("error", ai("失敗しました。", "It failed."))}], "isError": True}
    result = dict(answer["result"])
    image = result.pop("image_png", None)
    content = [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}]
    if image:
        content.append({"type": "image", "data": image, "mimeType": "image/png"})
    return {"content": content, "isError": False}


def handle(session_path, method, params):
    meta = params.get("_meta") if isinstance(params.get("_meta"), dict) else {}
    version = meta.get(META + "protocolVersion")
    modern = version is not None or method == "server/discover"
    if version is not None and version != NEW:
        raise RpcError(-32022, "Unsupported protocol version", {"supported": [NEW], "requested": version})
    caps = {"tools": {}}
    if method == "initialize":
        asked = params.get("protocolVersion")
        return {"protocolVersion": asked if asked in OLD else OLD[0], "capabilities": caps,
                "serverInfo": INFO, "instructions": toolspec.INSTRUCTIONS}
    if method == "server/discover":
        result = {"supportedVersions": [NEW], "capabilities": caps, "instructions": toolspec.INSTRUCTIONS,
                  "ttlMs": 0, "cacheScope": "private"}
    elif method == "tools/list":
        result = {"tools": toolspec.TOOLS}
        if modern:
            result.update(ttlMs=0, cacheScope="private")
    elif method == "tools/call":
        result = call_tool(session_path, params)
    elif method == "ping":
        result = {}
    else:
        raise RpcError(-32601, f"Method not found: {method}")
    if modern:
        result["resultType"] = "complete"
        result["_meta"] = {META + "serverInfo": INFO}
    return result


def reply_to(session_path, line):
    try:
        msg = json.loads(line.decode("utf-8"))
    except ValueError:
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
    if not isinstance(msg, dict) or not isinstance(msg.get("method"), str):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}
    if "id" not in msg:
        return None                                  # お知らせには返事をしない
    out = {"jsonrpc": "2.0", "id": msg["id"]}
    try:
        params = msg.get("params")
        out["result"] = handle(session_path, msg["method"], params if isinstance(params, dict) else {})
    except RpcError as e:
        out["error"] = {"code": e.code, "message": str(e)}
        if e.data:
            out["error"]["data"] = e.data
    except Exception as e:                           # 1回の失敗で通訳を止めない
        print(f"kotohori: {type(e).__name__}: {e}", file=sys.stderr)
        out["error"] = {"code": -32603, "message": "Internal error"}
    return out


def main():
    if len(sys.argv) < 2:
        print(ai("使い方: python mcp_server.py <接続情報のファイル> [--check]",
            "Usage: python mcp_server.py <session file> [--check]"), file=sys.stderr)
        return 2
    session_path = sys.argv[1]
    if "--check" in sys.argv:
        ok = ask_freecad(session_path, {"tool": "ping"}, timeout=5).get("ok")
        print("OK" if ok else "NG")
        return 0 if ok else 1
    for line in iter(sys.stdin.buffer.readline, b""):
        if not line.strip():
            continue
        answer = reply_to(session_path, line)
        if answer is not None:
            sys.stdout.buffer.write(json.dumps(answer, ensure_ascii=False).encode("utf-8") + b"\n")
            sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
