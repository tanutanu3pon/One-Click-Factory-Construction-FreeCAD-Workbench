# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
"""
Ollamaとの会話。接続先は、このパソコンの中（127.0.0.1）だけに固定してある。
Ollamaには外部のコンピューターで動く「クラウドモデル」もあるため、それは一覧から外し、使わせない。
"""
import http.client
import json
import os
import queue
import re
import socket
import threading
import unicodedata

from . import toolspec
from .lang import ai, base

HOST = "127.0.0.1"
NUM_CTX = 16384
MAX_ROUNDS = 25
HISTORY_CHARS = 12000
HIDDEN = {"look_at_model", "save_as_button", "list_buttons"}      # 画像を扱えないモデルが多いため、見た目は利用者が画面で確かめる

SYSTEM = (
    ai("あなたはFreeCADで3Dモデルを作る助手です。必ず日本語で、短く分かりやすく答えます。\n"
    "モデルを作る、変える、調べるときは、説明だけで済ませず必ず道具を使います。\n"
    "いちばん大切な決まり:\n"
    "・頼まれた形だけを作る。頼まれていない穴、模様、角の丸めを足さない。\n"
    "・「直径」「半径」「丸い」と言われたら円柱（kind=cylinder）。直径の数字は diameter にそのまま入れる。\n"
    "・「幅」「奥行」「四角」と言われたら箱（kind=box）。\n"
    "そのほかの決まり:\n"
    "・単位はmm。Zが上。底面はZ=0。positionは底面の中心。真ん中に置くなら position は省く。\n"
    "・穴を頼まれたときだけ: 1) 穴の形を作る（高さは本体の厚さ+2、positionのZは-1）"
    " 2) 同じ穴が複数なら repeat で並べる 3) combine の cut で切り取る。\n"
    "・「その」「さっきの」と言われたら、前の道具の結果に出た name を使う。\n"
    "・寸法を変えてほしいと言われたら、作り直さず adjust_solid を使う。\n"
    "・道具が失敗したり warning が出たりしたら、文を読んで直す。\n"
    "・終わったら、道具の結果に出た事実だけを使い、何をどの寸法で作ったかを1〜2文で伝える。",
        "You are an assistant that builds 3D models in FreeCAD. Reply in the user's language, briefly and clearly.\n"
        "To build, change or inspect a model, always use the tools instead of only explaining.\n"
        "Most important rules:\n- Build only what was asked. Do not add holes, patterns or rounded edges nobody asked "
        "for.\n- \"diameter\", \"radius\" or \"round\" means a cylinder (kind=cylinder). Put the diameter number "
        "straight into diameter.\n- \"width\", \"depth\" or \"square\" means a box (kind=box).\n"
        "Other rules:\n- Units are mm. Z is up. The bottom is at Z=0. position is the center of the bottom. Omit "
        "position to place it in the middle.\n- Only when a hole is asked for: 1) make the hole shape (height = body "
        "thickness + 2, Z of position = -1) 2) use repeat for several equal holes 3) remove it with cut in combine.\n"
        "- For \"it\" or \"that one\", use the name from the earlier tool result.\n"
        "- To change a size, use adjust_solid instead of rebuilding.\n"
        "- If a tool fails or returns a warning, read it and fix the call.\n"
        "- When done, say in 1 or 2 sentences what you made and its sizes, using only facts from the tool results.")
)

# 日本語、英語、ドイツ語、フランス語、イタリア語、スペイン語、ロシア語の頼み方を見分ける。単語の始まりだけを見る（boxes や drilled も拾う）
_ROUND = re.compile("直径|半径|円形|円柱|円板|円盤|丸い|まるい|φ|"
                    r"\b(?:diameter|radius|circular|circle|round\b|cylind|dis[ck]\b|"
                    r"durchmesser|rund(?:e[nrsm]?)?\b|kreis|zylind|diam[eèé]tr|rayon|rond(?:e|s|es)?\b|cercle|circ[ou]l|raggio|rotond|tond[oaie]\b|cilindr|diámetro|radio\b|"
                    r"redond|círculo|диаметр|радиус|кругл|круг|цилиндр|диск)", re.I)
_SQUARE = re.compile("四角|正方形|長方形|箱|ケース|板|幅|奥行|縦|横|"
                     r"\b(?:square|rectang|box|cube|case|plate|board|panel|block|wide|width|deep|depth|long\b|length|"
                     r"quadrat|rechteck|kasten|kiste|würfel|platte|breit|tief|läng|carr[ée]|boîte|plaque|larg|profond|longueur|quadrato|scatol|piastr|lunghezz|"
                     r"cuadrad|rectáng|caj[ao]|placa|ancho|fondo\b|квадрат|прямоуг|коробк|ящик|куб|пластин|плит|ширин|глубин|длин)", re.I)
_HOLE = re.compile("穴|孔|あけ|開け|空け|抜|切|削|彫|空洞|中空|へこ|凹|くぼ|溝|コップ|カップ|ケース|箱|入れ|皿|トレイ|筒|パイプ|"
                   "リング|輪|ナット|ワッシャ|座金|壁|差|挿|アダプ|器|鉢|花瓶|立て|スタンド|ホルダ|フック|キャップ|蓋|ふた|歯|"
                   r"\b(?:hole|cut|drill|bor(?:e|ing)|hollow|groove|slot|notch|pocket|recess|dent|open|carv|engrav|remov|subtract|"
                   r"cup|mug|case|box|bin\b|tray|dish|bowl|vase|pot\b|contain|tube|pipe|ring|nut\b|washer|bush|spacer|sleeve|wall|"
                   r"insert|adapt|stand|hold|hook|mount|bracket|frame|cap\b|lid|gear|teeth|tooth|half|through|inside|inner|"
                   r"loch|löcher|bohr|schneid|ausschn|aussparung|nut(?:en)?\b|offen|hohl|gravi|becher|tasse|kasten|kiste|gehäuse|schale|schüssel|topf\b|behälter|rohr|scheibe|"
                   r"buchse|wand|wände|halter|ständer|haken|rahmen|kappe|deckel|zahn|zähne|innen|trou|perc|coup|découp|creus|rainure|encoche|ouvert|gobelet|tasse|boîte|boîtier|"
                   r"bol\b|assiette|plateau|pot\b|tuyau|bague|anneau|écrou|rondelle|parois?\b|support|crochet|cadre|capuchon|couvercle|engrenage|intérieur|for[oia]\b|forat|buc[oah]|"
                   r"tagli|scav|scanal|apert|cavo\b|cava\b|incid|bicchier|tazz|scatol|custodia|ciotol|vassoi|vaso\b|contenitor|anell|dado\b|rondell|paret|gancio|telaio|tappo|"
                   r"coperchi|ingranagg|intern|agujer|perfor|taladr|cort[aeo]|ranura|muesca|abiert|huec|grab|vaso|taza|caja|cuenco|bandeja|maceta|tubo|anillo|tuerca|arandela|"
                   r"soporte|gancho|marco\b|tapa|tapón|engranaj|interior|отверст|дыр|вырез|сверл|паз\b|пазы|канавк|открыт|полый|полая|полое|стакан|кружк|чашк|короб|ящик|корпус|миск|"
                   r"тарелк|поднос|ваз[аыу]|горшок|контейнер|труб|кольц|гайк|шайб|втулк|стенк|держател|крючок|рамк|крышк|колпач|шестер|зуб|внутр)", re.I)
_DIA = r"(?:diameter|durchmesser|diam[eè]tr[eo]|diámetro|диаметр(?:ом|а|е)?)"
_NEAR = r"(?:\s*(?:of|is|=|:|von|de|di|в))?"
_DIAMETER = re.compile(r"(?:直径|φ|\b" + _DIA + _NEAR + r")\s*(\d+(?:[.,]\d+)?)|(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(?:mm|мм)?[ -]*(?:in |de |di |в )?" + _DIA, re.I)
_RAD = r"(?:半径|(?:radius|rayon|raggio|radio|радиус(?:ом|а|е)?)" + _NEAR + r")"


def objection(text, name, args, told):
    """頼まれた言葉と明らかに食い違う操作を、行う前に止める。同じ指摘は1回だけ（2回目はAIの判断に任せる）"""
    if not isinstance(args, dict):
        return None
    text = unicodedata.normalize("NFKC", text)
    label = str(args.get("label", ""))
    found = None
    if name == "create_primitive":
        if args.get("kind") == "box" and _ROUND.search(text) and not _SQUARE.search(text):
            found = ("round", ai("利用者は丸い形を頼んでいます。kind=cylinder と diameter を使ってください。",
                "The user asked for a round shape. Use kind=cylinder with diameter."))
        elif re.search(r"穴|くり抜|切り取|\bhole|\bcut-?out", label, re.I) and not _HOLE.search(text):
            found = ("hole", ai("利用者は穴を頼んでいません。穴を作らず、本体だけで終えてください。",
                "The user did not ask for a hole. Do not make one; finish with the body only."))
        else:
            for d in (a or b for a, b in _DIAMETER.findall(text)):
                if args.get("radius") == float(d.replace(",", ".")) and not re.search(
                        _RAD + r"\s*" + re.escape(d) + r"(?![\d.])|(?<![\d.])" + re.escape(d) + r"\s*(?:mm|мм)?[ -]*(?:in |de |di |в )?(?:radius|rayon|raggio|radio|радиус)",
                        text, re.I):
                    found = ("diameter", ai(f"{d}は直径です。radius ではなく diameter={d} にしてください。",
                        f"{d} is the diameter. Use diameter={d}, not radius."))
    elif name == "combine" and args.get("operation") == "cut" and not _HOLE.search(text):
        found = ("hole", ai("利用者は穴や切り取りを頼んでいません。本体だけで終えてください。",
            "The user did not ask for a hole or a cut. Finish with the body only."))
    if found is None or found[0] in told:
        return None
    told.add(found[0])
    return found[1]


class OllamaError(Exception):
    """利用者にそのまま見せてよい日本語のエラー"""


class Stopped(Exception):
    pass


def port():
    m = re.search(r":(\d{2,5})/?$", os.environ.get("OLLAMA_HOST", "").strip())
    return int(m.group(1)) if m and 0 < int(m.group(1)) < 65536 else 11434


def is_cloud(info):
    tag = str(info.get("name") or info.get("model") or "").rpartition(":")[2].lower()
    return bool(info.get("remote_host") or info.get("remote_model")) or tag == "cloud" or tag.endswith("-cloud")


class Client:
    def __init__(self):
        self._conn, self._lock, self.stopped = None, threading.Lock(), False

    def stop(self):
        """途中で止める。返事を待っている通信も切る"""
        with self._lock:
            self.stopped = True
            sock = self._conn.sock if self._conn else None
            if sock is not None:
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

    def _lines(self, method, path, body=None, timeout=10):
        conn = http.client.HTTPConnection(HOST, port(), timeout=timeout)
        with self._lock:
            if self.stopped:
                raise Stopped()
            self._conn = conn
        try:
            data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
            conn.request(method, path, data, {"Content-Type": "application/json"})
            res = conn.getresponse()
            if res.status != 200:
                try:
                    detail = json.loads(res.read(4000).decode("utf-8", "replace")).get("error", "")
                except (ValueError, AttributeError):
                    detail = ""
                raise OllamaError(base(f"Ollamaがエラーを返しました（{res.status}）。{detail}",
                    f"Ollama returned an error ({res.status}). {detail}"))
            for raw in iter(res.readline, b""):
                if self.stopped:
                    raise Stopped()
                if raw.strip():
                    yield json.loads(raw.decode("utf-8"))
        except (OSError, http.client.HTTPException, ValueError) as e:
            if self.stopped:
                raise Stopped()
            if isinstance(e, socket.timeout):
                raise OllamaError(base("Ollamaの返事に時間がかかりすぎています。小さいモデルを試してください。",
                    "Ollama is taking too long to answer. Try a smaller model."))
            raise OllamaError(base("Ollamaにつながりません。Ollamaを起動してください。", "Cannot reach Ollama. Please start Ollama."))
        finally:
            with self._lock:
                self._conn = None
            conn.close()

    def _one(self, method, path, body=None):
        for data in self._lines(method, path, body):
            return data
        return {}

    def models(self):
        """(使えるモデルの名前, 使えないモデルと理由)"""
        good, bad = [], []
        for info in self._one("GET", "/api/tags").get("models", []):
            name = info.get("name") or info.get("model")
            if is_cloud(info):
                bad.append((name, base("インターネットの向こうで動くため", "runs over the internet")))
                continue
            caps = info.get("capabilities")
            if caps is None:
                try:
                    caps = self._one("POST", "/api/show", {"model": name}).get("capabilities")
                except OllamaError:
                    caps = []
            if caps is None or "tools" in caps:
                good.append(name)
            else:
                bad.append((name, base("道具を使う機能がないため", "cannot use tools")))
        return good, bad

    def chat(self, model, messages, tools, on_text, fast=True):
        """1回分の返事を受け取る。fast=True なら、答える前の長い考え込みを省く"""
        body = {"model": model, "messages": messages, "tools": tools, "stream": True,
                "options": {"num_ctx": NUM_CTX, "temperature": 0.2}, "keep_alive": "30m"}
        if fast:
            body["think"] = False
        try:
            return self._chat(body, on_text)
        except OllamaError as e:
            if fast and "think" in str(e).lower():       # 考え込みを切れないモデル
                body.pop("think")
                return self._chat(body, on_text)
            raise

    def _chat(self, body, on_text):
        text, thinking, calls, done = [], [], [], False
        for part in self._lines("POST", "/api/chat", body, timeout=1800):
            if part.get("error"):
                raise OllamaError(base(f"Ollamaのエラー: {part['error']}", f"Ollama error: {part['error']}"))
            msg = part.get("message") or {}
            if msg.get("thinking"):
                thinking.append(msg["thinking"])
            if msg.get("content"):
                text.append(msg["content"])
                on_text(msg["content"])
            calls += msg.get("tool_calls") or []
            done = done or bool(part.get("done"))
        if self.stopped:
            raise Stopped()
        if not done:
            raise OllamaError(base("Ollamaの返事が途中で切れました。もう一度試してください。", "The answer from Ollama was cut off. Please try again."))
        out = {"role": "assistant", "content": "".join(text)}
        if thinking:
            out["thinking"] = "".join(thinking)
        if calls:
            out["tool_calls"] = calls
        return out


def tool_list(buttons=()):
    hidden = HIDDEN if buttons else HIDDEN | {"press_button", "resize_button_solid"}
    return [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                              "parameters": t["inputSchema"]}}
            for t in toolspec.TOOLS if t["name"] not in hidden]


def button_words(buttons):
    """保存してあるボタンを、AIへの説明に足す"""
    if not buttons:
        return ""
    lines = [ai(f"・{n}（{'、'.join(f'{k}={v}' for k, v in i.items())}）",
        f"- {n} ({', '.join(f'{k}={v}' for k, v in i.items())})") for n, i in buttons[:20]]
    return (ai("\n頼まれた物が次の「ボタン」と同じなら、自分で作らず press_button を使う。"
            "values には変える寸法だけを入れる:\n",
        "\nIf the request matches one of these buttons, use press_button instead of building it yourself. Put only the "
        "sizes to change in values:\n") + "\n".join(lines))


def tidy(value, spec):
    """小さなモデルがよくする書き間違い（数字を文字で書く、など）を直す。範囲の検査は別に行う"""
    kind = spec.get("type")
    if isinstance(value, str):
        s = value.strip()
        if kind in ("number", "integer"):
            m = re.fullmatch(r"([-+]?\d+(?:\.\d+)?)\s*(?:mm|度|°|deg(?:rees?)?)?", s)
            return float(m.group(1)) if m else value
        if kind == "boolean" and s.lower() in ("true", "false"):
            return s.lower() == "true"
        if kind == "array":
            try:
                value = json.loads(s)
            except ValueError:
                value = [s]
            if not isinstance(value, list):
                value = [value]
    if kind == "object":
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except ValueError:
                return value
        extra = spec.get("additionalProperties")
        return {k: tidy(v, extra) for k, v in value.items()} if extra and isinstance(value, dict) else value
    if kind == "array" and isinstance(value, list):
        return [tidy(v, spec["items"]) for v in value]
    return value


def tidy_args(name, args):
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            return args
    if name not in toolspec.BY_NAME or not isinstance(args, dict):
        return args
    props = toolspec.BY_NAME[name]["inputSchema"]["properties"]
    return {k: tidy(v, props[k]) if k in props else v for k, v in args.items() if v not in (None, "")}


class Conversation:
    """利用者の一言ごとに別スレッドで動き、起きたことを events に入れる"""

    def __init__(self, call_tool, buttons=lambda: []):
        self.buttons = buttons
        self.call_tool, self.events = call_tool, queue.Queue()
        self.turns, self.client, self.thread, self.fast = [], None, None, True

    @property
    def busy(self):
        return self.thread is not None and self.thread.is_alive()

    def clear(self):
        self.turns = []

    def send(self, model, text, fast=True):
        if self.busy:
            return False
        self.fast = fast
        self.client = Client()
        self.thread = threading.Thread(target=self._work, args=(model, text, self.client), daemon=True)
        self.thread.start()
        return True

    def stop(self):
        if self.client is not None:
            self.client.stop()

    def _history(self):
        """古い会話から順に落とし、モデルが覚えられる長さに収める"""
        kept, size = [], 0
        for turn in reversed(self.turns):
            size += len(json.dumps(turn, ensure_ascii=False))
            if kept and size > HISTORY_CHARS:
                break
            kept.insert(0, turn)
        return [m for turn in kept for m in turn]

    def _work(self, model, text, client):
        say = self.events.put
        turn = [{"role": "user", "content": text}]
        self.turns.append(turn)
        failures, told, made = {}, set(), None
        try:
            buttons = self.buttons()
            tools, system = tool_list(buttons), SYSTEM + button_words(buttons)
            for _ in range(MAX_ROUNDS):
                say(("thinking", ""))
                msg = client.chat(model, [{"role": "system", "content": system}] + self._history(), tools,
                                  lambda t: say(("text", t)), self.fast)
                turn.append(msg)
                calls = msg.get("tool_calls")
                if not calls:
                    if not msg["content"].strip():
                        say(("error", base("AIから返事がありませんでした。言い方を変えるか、別のモデルを試してください。",
                            "The AI gave no answer. Rephrase the request or try another model.")))
                    elif made and made.get("bounds"):
                        size = " × ".join(f"{x:g}" for x in made["bounds"]["size"])
                        say(("fact", base(f"実際にできた形「{made['label']}」：大きさ {size} mm、体積 {made['volume_mm3']:,.0f} mm³",
                            f"Actual result \"{made['label']}\": size {size} mm, volume {made['volume_mm3']:,.0f} mm³")))
                    return
                for call in calls:
                    if client.stopped:
                        raise Stopped()
                    f = call.get("function") or {}
                    name, args = str(f.get("name", "")), tidy_args(f.get("name", ""), f.get("arguments") or {})
                    title = toolspec.BY_NAME.get(name, {}).get("title", name)
                    doubt = objection(text, name, args, told)
                    if doubt:
                        say(("doubt", doubt))
                        turn.append({"role": "tool", "tool_name": name,
                                     "content": json.dumps({"error": ai("まだ実行していません。", "Not run yet. ") + doubt}, ensure_ascii=False)})
                        continue
                    if name in HIDDEN:
                        answer = {"ok": False, "error": base("この道具は使えません。check_model を使ってください。", "This tool is not available. Use check_model.")}
                    else:
                        answer = self.call_tool(name, args)
                    say(("tool", (title, answer.get("ok", False), "" if answer.get("ok") else answer.get("error", ""))))
                    result = answer["result"] if answer.get("ok") else {"error": answer.get("error")}
                    if answer.get("ok") and isinstance(result, dict) and not toolspec.BY_NAME[name]["annotations"]["readOnlyHint"] \
                            and "volume_mm3" in result:
                        made = result
                    if isinstance(result, dict) and len(result.get("edges", [])) > 30:
                        result = dict(result, edges=result["edges"][:30])
                    turn.append({"role": "tool", "tool_name": name, "content": json.dumps(result, ensure_ascii=False)})
                    if not answer.get("ok"):
                        key = json.dumps([name, args], ensure_ascii=False, sort_keys=True)
                        failures[key] = failures.get(key, 0) + 1
                        if failures[key] >= 3:
                            raise OllamaError(base("AIが同じ失敗を繰り返したため止めました。"
                                              "寸法を具体的に伝えるか、1つずつ頼んでみてください。",
                                "Stopped because the AI kept making the same mistake. Give exact sizes, or ask for one step at a time."))
            raise OllamaError(base("手順が長くなりすぎたため止めました。小さく分けて頼んでみてください。",
                "Stopped because there were too many steps. Ask for smaller pieces."))
        except Stopped:
            self._drop(turn)
            say(("stopped", ""))
        except OllamaError as e:
            self._drop(turn)
            say(("error", str(e)))
        except Exception as e:
            self._drop(turn)
            say(("error", base(f"思わぬエラーです（{type(e).__name__}: {e}）", f"Unexpected error ({type(e).__name__}: {e})")))
        finally:
            say(("done", ""))

    def _drop(self, turn):
        """途中で終わったやり取りは、次の会話を混乱させるので忘れる"""
        if turn in self.turns:
            self.turns.remove(turn)
