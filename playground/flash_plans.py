"""Explicit, opt-in offline planning. Never imported by the interactive server."""
from __future__ import annotations
import argparse
import json
import time

from inference.deepseek_client import Gateway, FUNCTION, payload, digest, encode
from .plans import TEMPLATES, SCHEMA, IDENTITY, PROBLEMS, FROZEN, plans_public

SYSTEM=("你为虚拟机器人选择一次有限的闭环恢复计划。只调用给定函数，选择一个合法的计划 ID。"
        "候选都是已注册的安全模拟技能。不要输出参数、额外文字或未提供的标识。"
        "候选的顺序没有优先级，请按本任务目标权衡观测成本、错过时限和失败风险。")


def request(key,reverse):
    menu=TEMPLATES[key]
    ordered=list(menu)[::-1] if reverse else list(menu)
    text=PROBLEMS[key]+"\n每项依次为计划 ID、可读信号、信息动作、恢复规则、结束规则。\n"
    text+="\n".join(" ｜ ".join((k,*menu[k][1:])) for k in ordered)
    data=payload(SYSTEM,text,max_tokens=128)
    properties={"tool":{"type":"string","enum":sorted(menu)}}
    definition={"type":"object","properties":properties,"required":["tool"],"additionalProperties":False}
    data["tools"]=[dict(type="function",function=dict(name=FUNCTION,description="Choose exactly one registered simulator plan ID.",parameters=definition))]
    return data


def save(path,result):
    tmp=path.with_suffix(".part")
    tmp.write_text(encode(result))
    tmp.replace(path)


def main():
    a=argparse.ArgumentParser()
    a.add_argument("--send-12",action="store_true",help="12 synthetic text decisions in a separate batch, no retries")
    args=a.parse_args()
    items=[(k,order,request(k,order=="reverse")) for order in ("normal","reverse") for k in TEMPLATES]
    assert len(items)==12
    if not args.send_12:
        print("Dry run, no network. Plan digests:",[digest(x[2])[:10] for x in items])
        return
    if FROZEN.exists():raise SystemExit("Existing frozen batch. Refusing duplicate requests.")
    transport=Gateway(timeout=20)
    result=dict(schema=SCHEMA,model=IDENTITY,created=int(time.time()),max_requests=12,
                menu_sha=digest(TEMPLATES),runs=[])
    FROZEN.parent.mkdir(parents=True,exist_ok=True)
    with FROZEN.open("x") as out:out.write(encode(result))
    for key,order,data in items:
        stat=transport.decide(data,tuple(TEMPLATES[key]),expected_model=IDENTITY)
        row={k:stat[k] for k in ("elapsed_ms","valid","choice","model","tokens","error","status") if k in stat}
        row.update(scene=key,order=order,prompt_sha=digest(data))
        result["runs"].append(row)
        save(FROZEN,result)
        print(key,order,row.get("choice"),row.get("error","ok"),row["elapsed_ms"],flush=True)
        if stat.get("status") in (401,403,429) or stat.get("error")=="model_drift":break
    print("Consensus",sum(v["source"]=="flash" for v in plans_public().values()),"/ 6")


if __name__=="__main__":main()
