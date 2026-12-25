"""Model catalogue and simultaneous decisions. No physical time elapses here."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, wait
import json
import re
import time

from inference.deepseek_client import Gateway, token_fields
from .skills import BOTS, bot, menu

SYSTEM = ("你在同场机器人闯关赛中指挥观测里robot指定的一台机器人。只输出本轮调用的一个工具编号（阿拉伯数字），"
          "不要输出说明。目标是在60秒内最先冲线。")
RULES = (
    "每2秒同时决策。所有选手用相同RUA工具和RL步态。slam=地标导航，vla=按色标视觉导航。"
    "二者均自动转向、对准、避障。+boost整场仅一次，持续4秒，限速0.60升到0.85m/s。"
    "hold停2秒。x前进，y左正右负，单位米和秒。"
)
GUIDE = {
    "wave": "left走左侧，right走右侧。挡板按周期横摆，预判抵达时哪边空。靠近后锁定路线，危险时自动刹车。",
    "fork": "left走左侧，right走右侧。绕过岛，选离自己近或出口有利的一侧。靠近后锁定路线。",
    "gate": "press绕行踩板为全场开门，draft走直线借门。门没开会刹停，没人踩就得回去踩。已开尽快过。",
    "button": "选push_left或push_right，向左或右走，用对应的手按下开门按钮。任选其一，解锁后自动通过。",
    "lever": "选tip_left或tip_right，向左或右走，用对应的手推倒拨杆。任选其一，解锁后自动通过。",
    "dual": "两手都要按实。both双手同时按，sequence先左后右更稳。解锁后自动通过。",
    "code": "按面板order的顺序用两手按键，left_first先左后右，right_first先右后左。顺序错会清零，要重新选。解锁自动通过。",
    "bridge": "left左桥，right右桥。moving为窄横移桥，近但会滑落。另一侧宽且固定。wind_N是桥心横风，正向左。提前选边，进桥后锁定。",
    "rotor": "绕旋转扫杆，left或right会在入口等空档，rush_left或rush_right直接抢过，可能被扫落。tip_y和tip_v是杆头横坐标和横向速度。",
    "pendulum": "躲重摆，left或right等安全窗口，rush_left或rush_right直接抢过。tip_y和tip_v是摆锤横坐标和横向速度。",
    "cargo": "双手推轨道车进泊位，haul_left停好后从左绕过，haul_right从右绕过。靠近时锁定，避开车身再加速。",
    "finish": "finish冲过终点。",
}
MODEL_ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_./:-]{0,95}")
NON_CHAT = re.compile(r"tts|voice|asr|whisper|^bge-|reranker|embed(?:ding)?-text|ocr", re.I)


def catalog(gateway):
    body, info = gateway.exchange()
    if not body:
        raise ValueError("Model catalogue unavailable: " + info.get("error", "network"))
    return list(dict.fromkeys(row["id"] for row in body.get("data", []) if isinstance(row, dict)
                              and isinstance(row.get("id"), str) and MODEL_ID.fullmatch(row["id"])
                              and not NON_CHAT.search(row["id"])))


def prompt(obs, choices):
    items = " ".join(f"{i}={item.label()}" for i, item in enumerate(choices))
    view = json.dumps(obs, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return RULES + GUIDE[obs["stage"]] + "\n" + view + "\n" + items + "\n只输出一个编号。"


def index_of(content, count):
    """Accept a final standalone integer, never search prose or hidden reasoning for a vote."""
    if not isinstance(content, str) or not content.strip():
        return None
    final = content.rsplit("</think>", 1)[-1].rsplit("[unused17]", 1)[-1].strip()
    if not final or "<think>" in final or "[unused16]" in final:
        return None
    line = final.splitlines()[-1].strip()
    match = re.fullmatch(r"(?:\[(\d{1,2})\]|(\d{1,2})|\\boxed\{(\d{1,2})\})", line)
    if match:
        number = int(next(x for x in match.groups() if x is not None))
        if number < count:
            return number
    return None


def ask(gateway, name, text, count):
    # These templates need the short-answer switch in the user message. The
    # Qwen3 gateway otherwise places a one-digit reply outside final content.
    fast_template = name in ("qwen3-8b", "qwen3-32b", "openpangu-embedded-7b-v1.1")
    if fast_template:
        text += "\n/no_think"
    body = dict(model=name, temperature=0, stream=False, max_tokens=1024,
                messages=[dict(role="system", content=SYSTEM), dict(role="user", content=text)])
    # Keep deployment-specific template options off other OpenAI-compatible endpoints.
    if name in ("qwen3.8-27b", "qwen2.5-14B", "qwen3.8-flash-next", "chatbit_30b",
                "ceep-70b", "deepseek-v4.1-flash", "deepseek-v4-flash"):
        body["chat_template_kwargs"] = dict(thinking=False, enable_thinking=False)
    if name == "ceep-70b":
        body["response_format"] = dict(type="json_schema", json_schema=dict(
            name="pick", strict=True, schema=dict(type="integer", enum=list(range(count)))))
    reply, info = gateway.exchange(body)
    result = dict(status=info.get("error", "format"), pick=None, ms=info.get("elapsed_ms", 0))
    if reply:
        result["usage"] = token_fields(reply)
        version = reply.get("model")
        if isinstance(version, str) and MODEL_ID.fullmatch(version):
            result["version"] = version
        choices = reply.get("choices")
        if isinstance(choices, list) and len(choices) == 1 and isinstance(choices[0], dict):
            msg = choices[0].get("message")
            if choices[0].get("finish_reason") == "length":
                result["status"] = "truncated"
            elif isinstance(msg, dict) and choices[0].get("finish_reason") == "stop" and not msg.get("tool_calls"):
                pick = index_of(msg.get("content"), count)
                if pick is not None:
                    result.update(status="ok", pick=pick)
    return result


def probe(gateway, names):
    def test(name):
        result = ask(gateway, name, "赛前测试，选择“踩下踏板”。0 原地等待，1 踩下踏板，2 直行。只回复数字。", 3)
        if result["status"] == "ok" and result["pick"] != 1:
            result["status"] = "wrong"
        return dict(name=name, **result)
    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(test, names))


class Field:
    """Freeze every lane's view, start all calls, then release commands together."""

    def __init__(self, names, gateway=None, timeout=40.):
        self.names, self.gateway, self.timeout = names, gateway, timeout
        self.pool = ThreadPoolExecutor(max_workers=len(names))

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.pool.shutdown(wait=False, cancel_futures=True)

    def choose(self, views, human=None):
        calls = {}
        votes = {}
        deadline = time.monotonic() + self.timeout
        for lane, obs in views.items():
            name = self.names[lane]
            choices = menu(obs)
            if name in BOTS:
                votes[lane] = dict(status="ok", pick=bot(name, obs, choices), ms=0)
            elif name != "human":
                calls[lane] = self.pool.submit(ask, self.gateway, name, prompt(obs, choices), len(choices))
        if calls:
            ready, _ = wait(calls.values(), timeout=max(0., deadline - time.monotonic()))
            for lane, task in calls.items():
                if task in ready:
                    votes[lane] = task.result()
                else:
                    task.cancel()
                    votes[lane] = dict(status="timeout", pick=None, ms=round(self.timeout * 1000))
        for lane in views:
            if self.names[lane] == "human":
                votes[lane] = dict(status="ok", pick=human(lane, views[lane]), ms=0)
        return votes
