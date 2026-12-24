"""Decision practice. Questions are generated at a causal boundary, before the next tick.

Human answers are recorded as timeline events, so undoing to the same frame asks again.
The optional lookahead uses independent restored simulators. It cannot affect a real run.
"""
from __future__ import annotations
from .cup_policy import evidence, lookup
from .readiness import FIRST
from .timeline import Snapshot

LESSONS={
    "arm":("jam",0,"抽屉回弹","碰过把手，是否已经拉开？"),
    "go2":("normal",0,"路口选路","转身看过左路，该走哪一边？"),
    "g1":("offset",0,"差一步","第一次没按下，该改手还是脚？"),
    "home":("routine",0,"送杯入位","托盘滑动和门回弹接连发生，如何保护已经完成的步骤？"),
    "piano":("normal",0,"赶上节拍","补弹当前音还是保住下一个节拍？"),
}
LABELS={"door":"柜门","drawer":"抽屉","switch":"按钮"}
GATES={"drawer":126,"door":173,"switch":13}


def catalog():
    return {k:dict(task=v[0],seed=v[1],title=v[2],text=v[3]) for k,v in LESSONS.items()}


def cup_due(w):
    """Decide from the task clock even if prediction and stored advice are absent."""
    return w.current=="grasp" and w.phase_age==21 and w.attempts["grasp"]==1


def question(w):
    if not hasattr(w,"answers") or w.terminal or w.mode=="manual":return
    if hasattr(w,"ask"):return w.ask()
    prior={x["id"] for x in w.answers}
    def ask(tag,label,info,choices,**extra):
        if tag in prior:return None
        return dict(id=tag,frame=w.frame,title=label,info=info,choices=choices,**extra)
    if w.scene=="home":
        if cup_due(w) and "cup" not in prior:
            choices={"reuse":"沿用测量","inspect":"复测杯位"}
            views=[v for v in (w.first_view,w.optic) if v and v["kind"]=="cup"]
            # A saved decision can be resumed in a tab with no camera history.
            wrist=[dict(rgb=v["rgb"],size=v["size"]) for v in views]
            ages=[w.frame-v["tick"] for v in views]
            captured=[w.frame-v.get("capture_tick",v["tick"]+1) for v in views]
            when=getattr(w,"estimate_tick",None)
            age=w.frame-when if when is not None else None
            info=f"上次杯位测量在 {age*40} ms 前。" if age is not None else "杯位测量时刻未知。"
            extra={}
            data=evidence(w) if w.use_prediction else None
            if data:
                choices["rule"]="按 JEPA 阈值"
                extra["advice"]=lookup(w)
                raw=list(getattr(w,"raw_recent",()))[-19:]
                if len(raw)==19:
                    info+=f"最近 19 帧预测偏差峰值为阈值的 {max(raw):.2f} 倍。"
            return ask("cup","要在下降前再看一次吗？",info,choices,age=ages,
                       capture_age=captured,estimate_age=age,wrist=wrist,**extra)
        if w.current=="verify" and w.violations and w.secured and w.attempts["verify"]==1:
            return ask("door","撤手时柜门又开了，怎么做？",
                       "杯子已经放好。门的位置发生变化，最后会同时检查杯子、柜门与撤手状态。",
                       {"leave":"继续撤离","repair":"复查并补关门"})
    elif w.scene=="arm":
        if not w.current and len(w.stroke_samples)==1:
            a=w.stroke_samples[0]
            k=a["item"]
            msg=f"视觉行程约 {a['visual']*1000:.1f} mm，目标至少 {GATES[k]} mm。" + ("已记录手指接触。" if a["seen"] else "没有记录到手指接触。")
            if k in w.blocked:msg+="滑轨与固定底座持续碰撞。两种策略都保留未完成项。"
            return ask("stroke",LABELS[k]+"动作结束，可以继续吗？",msg,
                       {"nominal":"余下动作各做一次","check":"复查，必要时重试"})
    elif w.scene in ("go2","g1"):
        if (w.picked is None and w.scan_start is not None and w.frame-w.scan_start==FIRST
                and w.probe_age is None and not w.request_probe):
            obs={"blocked":"左侧被挡住","clear":"左侧可通行"}.get(w.view.get(1),"左侧没有有效测距")
            age="尚无时间戳" if w.last_sample is None else f"采样在 {(w.frame-1-w.last_sample)*40} ms 前"
            return ask("fork","转身结束，下一步走哪里？",
                       f"最近一次测距显示{obs}，{age}。再观察会多花 0.84 秒。",
                       {"left":"直接走左侧","right":"直接走右侧","look":"停稳再测"})
        if (w.scene=="g1" and w.arm_start is not None and w.frame-w.arm_start==44
                and w.pressed is None and w.presses==1):
            seen="手部有接触" if w.arm_touch else "手部没有碰到面板"
            return ask("panel","没有触发面板，该调整哪里？",
                       f"{seen}。本次最大行程 {w.attempt_peak*1000:.1f} mm，开关需要压入 9 mm。",
                       {"hand":"原地再伸手","feet":"按接触情况修正站位"})
    elif w.scene=="piano" and not w.free:
        for i,hit in w.awaiting.items():
            onset,j,_=w.notes[i]
            if hit or w.matches[i] or w.frame!=onset:continue
            from .piano import KEY_NAMES
            return ask("note-"+str(onset),"琴键没有响应，怎么处理？",
                       f"{KEY_NAMES[j]} 没有触发。每帧 40 ms，起音容差 ±80 ms，过晚的音会被计为额外按键。",
                       {"skip":"跳过","window":"限时补弹","retry":"一直追弹"})
    return None


def apply_answer(w,entry):
    q=question(w)
    if not q or entry.get("id")!=q["id"] or entry.get("frame")!=w.frame:
        raise ValueError("decision is out of date")
    which=entry.get("choice")
    if which not in q["choices"]:raise ValueError("unsupported action")
    tag=q["id"]
    if tag in ("fingers","exit","upright"):w.choose(which)
    elif tag=="cup":
        w.cup_selector=which if which!="rule" else "default"
        if "advice" in entry:w.advice=dict(entry["advice"])
    elif tag=="door":
        w.mode="direct" if which=="leave" else "auto"
    elif tag=="stroke":
        if which=="nominal":
            w.mode="direct"
            if w.pending and w.pending[0]==w.stroke_samples[-1]["item"]:w.pending.popleft()
        else:w.mode="auto"
    elif tag=="fork":
        if which=="look":w.control("scan")
        else:
            w.mode="direct"
            w.default_lane=1 if which=="left" else -1
    elif tag=="panel":
        w.mode="reach" if which=="hand" else "auto"
    elif tag.startswith("note-"):
        w.mode={"retry":"retry","skip":"direct","window":"auto"}[which]
        w.use_prediction=which=="window"
    else:raise ValueError("unknown decision")
    label=q["choices"][which]
    w.answers.append(dict(id=tag,frame=w.frame,label=label,choice=which,source=entry.get("source","user")))
    w.log("你的选择 · "+label,"练习模式，第 "+str(w.frame)+" 帧","agent")


def try_options(snapshot):
    """Privileged sandbox readout, explicitly separated from observations and scoring."""
    q=question(snapshot.logic)
    if not q:raise ValueError("not at a decision")
    out={}
    for choice in q["choices"]:
        w=snapshot.restore()
        apply_answer(w,dict(frame=w.frame,id=q["id"],choice=choice))
        while not w.terminal:
            w.advance()
            if w.frame>2200:raise RuntimeError("unexpected practice length")
            # A later question is continued by the nominal feedback controller.
            if w.scene=="piano" and question(w):
                w.mode="auto";w.use_prediction=True
        label=w.headline
        if w.scene=="piano":
            stats=w.stats()
            label=f"F1 {stats['f1']*100:.1f}% · 额外 {stats['fp']} 音"
        out[choice]=dict(ok=w.terminal=="success",seconds=round(w.clock,2),outcome=label)
    return out
