"""A finite planning language shared by the offline Flash experiment and local simulator.

No instruction from a remote model is parsed as code, a coordinate, or an actuator target.
"""
from __future__ import annotations

import json
from functools import lru_cache
from paths import DATA

FROZEN=DATA/"playground/policies/flash-playground-01.json"
IDENTITY="deepseek-v4.1-flash-1214-w4a8-ascend"
SCHEMA="sim-contract-1"
# Clause order: simulator preset, observable, bounded information-gathering action, recovery, expiry.
TEMPLATES={
 "fork":{
  "release_now":("direct","末端位姿","不试探","立即交还原策略","交还"),
  "grip_fixed":("hold","试探前指间距","闭爪 5 步","固定交还，不读取新反馈","交还"),
  "grip_feedback":("feedback","新指间距、双视角","闭爪 5 步","由 Fast-RUA 从合法技能中选择一次","交还")},
 "arm":{
  "inspect_travel":("auto","撤手后滑轨行程、按钮接触峰值","离开机构并复查","未达标时再接触，最多补做两次","撤手复查"),
  "contact_only":("direct","指尖接触","按标称轨迹操作一次","无论回弹与否都继续下一项","撤手复查")},
 "go2":{
  "take_prior":("direct","原定通道","立即按先验选路","直接进入左侧","刹停"),
  "turn_blind":("fixed","原定通道","原地转向 37 帧，忽略测距","继续按左侧计划走","刹停"),
  "turn_observe":("auto","窄视野测距","原地转向 37 帧并采样","左侧封闭时改走右侧","刹停")},
 "g1":{
  "turn_observe":("auto","窄视野测距","原地转向 37 帧并采样","左侧封闭时改走右侧","刹停"),
  "turn_blind":("fixed","原定通道","原地转向 37 帧，忽略测距","继续按左侧计划走","刹停"),
  "take_prior":("direct","原定通道","立即按先验选路","直接进入左侧","刹停")},
 "home":{
  "single_pass":("direct","第一次测距","取杯一次","放好后关一次柜门","撤手复查"),
  "protect_progress":("auto","杯体测距、双指接触、门位移、杯垫位置","检查有无脱落及关门回弹","失手时重新找杯，柜门回弹仅补关门","撤手复查")},
 "piano":{
  "ignore":("direct","乐谱时钟","不尝试补音","放弃受阻音符","保留下个节拍"),
  "deadline":("auto","时钟、按键行程","仅在容差内等待","尚可命中时补音，过期后跳过","保留下个节拍"),
  "insist":("retry","按键行程","等待阻塞解除","即使错过容差仍补弹该音","保留下个节拍")},
}
PROBLEMS={
 "fork":"机械臂抓碗后即将交还。两指可能夹空。最多先花 5 步做一次局部检查，后续动作必须服从本地守护。追求完整回合的成功，避免无效重试。",
 "arm":"机械臂依次开抽屉、推上滑门、压下按钮。触碰不代表行程足够，滑轨可能回弹。希望最终三项目标全部达标，冗余动作有时间代价。",
 "go2":"四足机器人走向终点，中路封闭，左右仅一条支路可走，转向后才能看清左侧。需优先避免撞栏和跌倒，其次缩短用时。允许用 1.48 秒复查。",
 "g1":"人形机器人走向终点，停稳后伸手按下按钮。中路封闭，左右仅一条支路可走，转向后才能看清左侧。优先避免碰撞和跌倒，其次缩短用时。允许用 1.48 秒复查。各方案的到站按压技能相同。",
 "home":"在同一物理场景内找到货架上的杯子，夹到杯垫上，关门后撤手。不能重新初始化。杯子可能移位或柜门可能回弹。优先保持已经完成的条件，最后检查是否全部成立。",
 "piano":"双手按原谱演奏。琴指可能阻塞 80 ms 或 240 ms。音高正确且起音误差不超过 80 ms 才匹配，漏音和多弹均要扣分。不能平移后续整段节拍。"}
DEFAULTS={"fork":"grip_feedback","arm":"inspect_travel","home":"protect_progress",
          "go2":"turn_observe","g1":"turn_observe","piano":"deadline"}


@lru_cache(maxsize=1)
def registry():
    try:
        data=json.loads(FROZEN.read_text())
    except (OSError,ValueError):return {}
    if data.get("schema")!=SCHEMA or data.get("model")!=IDENTITY:return {}
    return data


def frozen(scene):
    data=registry()
    runs=[r for r in data.get("runs",[]) if r.get("scene")==scene]
    agreed=(len(runs)==2 and all(r.get("valid") and r.get("model")==IDENTITY and
            r.get("choice") in TEMPLATES[scene] for r in runs) and
            {r.get("order") for r in runs}=={"normal","reverse"} and
            runs[0].get("choice")==runs[1].get("choice"))
    choice=runs[0]["choice"] if agreed else DEFAULTS[scene]
    mode,observe,probe,recovery,expiry=TEMPLATES[scene][choice]
    return dict(id=choice,source="flash" if agreed else "local",
                observe=observe,probe=probe,recover=recovery,expire=expiry,mode=mode,
                votes=[r["choice"] if r.get("valid") and r.get("choice") in TEMPLATES[scene] else None for r in runs])


def plans_public():
    return {key:frozen(key) for key in TEMPLATES}
