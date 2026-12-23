"""Produce a private self-contained HTML replay for the current user, including attribution.

No data URI import from external servers, remote policies, credentials or simulation code.
The viewer uses actual controller ticks; changing a camera does not change a rollout.
"""
from __future__ import annotations
import argparse
import base64
import gzip
import hashlib
import json
from pathlib import Path
import html
from functools import lru_cache

from paths import DATA

X=DATA/"playground"
HERE=Path(__file__).resolve().parent
STATIC=HERE/"static"
FRONT=HERE/"portable"
ASSETS=X/"assets"
VENDOR=X/"vendor/three"
WORK=X/"film/portable"
OUT=X/"offline"
ARCHIVE=OUT/"Embodied-replay.html"

# Anchors in controller ticks. Each side stores actual poses until its own last step.
CHAPTERS={
    "dash":[[52,"压板"],[99,"提前离开"],[117,"碰撞"],[189,"G1 过门"],[295,"锁存"]],
    "signal":[[44,"踩板"],[129,"发送信号"],[179,"迟到两秒"],[212,"左侧松板"],[230,"撞闸"],[294,"按键放行"]],
    "handover":[[44,"踩板"],[68,"后退"],[114,"失压"],[157,"重踩"],[195,"接力"],[255,"穿过"],[364,"按键"]],
    "turn":[[46,"封路"],[70,"复查"],[91,"选路"],[215,"穿过岔路"]],
    "steps":[[82,"伸手"],[127,"未触及"],[142,"重新站位"],[159,"再按"]],
    "stale":[[83,"读数中断"],[88,"路障换侧"],[108,"再次测量"]],
    "spring":[[75,"拉出"],[90,"回弹"],[100,"复查"],[322,"按钮"]],
    "cabinet":[[115,"找杯子"],[168,"托盘滑动"],[236,"夹起"],[375,"松手"],[514,"回弹"],[552,"补关门"]],
    "keys":[[96,"短延迟"],[224,"长延迟"],[240,"重新加入"],[512,"收尾"]],
    "advice":[[20,"找杯子"],[54,"杯位变化"],[73,"选择"],[108,"夹取"]],
    "button":[[82,"伸手"],[91,"接触面板"],[130,"行程不足"],[164,"触发成功"]],
    "route":[[51,"封路"],[96,"选路"],[330,"站位"],[369,"按按钮"]],
    "ware":[[56,"货箱变化"],[85,"重算路径"],[190,"转向"],[375,"绕行"]],
    "aisle":[[62,"新货箱"],[95,"重算路径"],[250,"避障"],[475,"回到原路"]],
    "dock":[[57,"双手接触"],[101,"阻力变化"],[137,"继续前进"],[155,"松手"]],
    "stroke":[[106,"遇到阻力"],[122,"看行程"],[130,"补关门"],[245,"撤手"]],
    "keycap":[[66,"看行程"],[77,"复查"],[84,"是否重按"]],
    "cups":[[227,"找杯"],[304,"夹住"],[335,"抬手"],[450,"放杯"]],
    "latch":[[226,"站稳"],[304,"夹住"],[450,"放杯"],[704,"门回弹"],[721,"复查"],[865,"再关"]],
    "pinch":[[272,"接近"],[304,"夹具卡住"],[335,"没有接触"],[381,"重夹"],[527,"放杯"]],
    "right":[[689,"放稳"],[932,"关门"],[949,"倒杯"],[996,"手腕受阻"],[1156,"让出空间"],[1336,"侧夹"],[1396,"转腕"],[1472,"放正"],[1800,"补关"]],
    "restore":[[332,"开门"],[532,"夹住"],[689,"放杯"],[932,"合门"],[949,"复查"],[1069,"重新夹杯"],[1218,"放回"],[1450,"补关"]],
    "supper":[[227,"到站"],[332,"开门"],[532,"卡住"],[586,"重夹"],[755,"放杯"],[1009,"回弹"],[1149,"补关"],[1344,"离场"]],
    "reopen":[[108,"夹取"],[260,"放杯"],[400,"回弹"],[437,"补关"]],
    "octaves":[[32,"两端起音"],[96,"移向中间"],[176,"双手靠近"],[224,"换黑键"],[329,"收尾"]],
    "tempo":[[81,"开始换位"],[104,"短延迟"],[281,"移向黑键"],[299,"错过一拍"],[304,"按拍回来"]],
    "notes":[[96,"短延迟"],[224,"长延迟"],[240,"重新加入"],[512,"收尾"]],
    "layout":[[46,"拉动"],[66,"底座卡住"],[127,"下一项"]],
}
ORDER=["turn","ware","route","steps","stale","button","aisle","dock","dash","signal","handover","supper","restore","right","cups","pinch",
       "latch","spring","layout","stroke","keycap","cabinet","advice","reopen","octaves","tempo","keys","notes"]
KEEP=("pose","label","note","result","f","t","tip","metrics","ray","checks","contact",
      "decision","gap","gate","keys","mode","press","route","yaw","events","forecast",
      "cart","kitchen","relay","hall","registers","stroke","contacts","strokes")


def tracks():
    from .paired import Paired, presets
    from .server import new_trial, wire
    menu=presets()
    if set(ORDER)!=set(CHAPTERS) or set(menu)!=set(ORDER):raise ValueError("missing demo")
    WORK.mkdir(parents=True,exist_ok=True)
    for key in ORDER:
        setup=menu[key]
        pair=Paired(dict(pair=key),new_trial)
        tracks=[[],[]]
        reasons=["",""]
        divider=None
        while True:
            s=pair.packet()
            aa,bb=s["sides"]
            if divider is None and aa["pose"]!=bb["pose"]:divider=pair.frame
            for j,state in enumerate((aa,bb)):
                if len(tracks[j])>state["f"]:continue
                data={k:state[k] for k in KEEP if k in state}
                if state["log"]:reasons[j]=state["log"][-1][2]
                data.update(event=reasons[j])
                tracks[j].append(data)
            if pair.terminal:break
            if pair.frame>2400:raise ValueError("unexpected timeline length")
            pair.advance()
        ch=[[f,s] for f,s in CHAPTERS[key] if f<pair.frame]
        payload=wire(dict(config=setup,initial=pair.initial,detail=pair.info,frames=tracks,
                          anchors=ch,diff=divider,last=pair.frame))
        (WORK/f"{key}.json.gz").write_bytes(gzip.compress(payload.encode(),compresslevel=7,mtime=0))
        print(key,pair.frame,divider,[x[-1]["result"] for x in tracks])
    (WORK/"menu.json").write_text(wire({k:menu[k] for k in ORDER}))


def encode(raw,compress=True):
    if compress:raw=gzip.compress(raw,compresslevel=8,mtime=0)
    return base64.b64encode(raw).decode('ascii')


def bundle():
    menu=json.loads((WORK/"menu.json").read_text())
    packed={}
    meshes=set()
    for key in menu:
        pair=json.loads(gzip.decompress((WORK/f"{key}.json.gz").read_bytes()))
        for info in pair["detail"]:meshes.add(info.get("geometry") or info["id"])
        pair["anchors"]=[[f,t] for f,t in CHAPTERS[key] if f<pair["last"]]
        packed[key]=encode(json.dumps(pair,ensure_ascii=False,separators=(",",":")).encode())
    fork=(X/"showcase/fork.mp4").read_bytes()
    assert b"ftyp" in fork[:30]
    from .challenge import comparison_evidence
    menu["advice"]["models"]=comparison_evidence()
    page=render(menu,packed,meshes,fork)
    OUT.mkdir(exist_ok=True)
    tmp=WORK/"replay.tmp"
    tmp.write_text(page)
    digest=hashlib.sha256(tmp.read_bytes()).hexdigest()
    tmp.replace(ARCHIVE)
    (OUT/"replay.sha256").write_text(digest+"  "+ARCHIVE.name+"\n")
    print(ARCHIVE,ARCHIVE.stat().st_size,"bytes",digest)


MARKER="_EMBODIED_GZ_TAKE_1_"
SCENES={k:k for k in ("arm","home","piano","go2","g1")}
SCENES.update({"cart":"g1","kitchen":"g1","relay":"g1","hall-g1":"g1","hall-go2":"go2"})


@lru_cache(maxsize=3)
def shell(geometry,sha):
    """Static, scene-specific offline player. No client frames or names reach this process."""
    menu={"mine":{"scene":SCENES[geometry],"title":"我的回放"}}
    page=render(menu,{"mine":MARKER},{geometry},b"",sha)
    if page.count(MARKER)!=1:raise ValueError("unexpected template")
    return page.encode()


def render(menu,packed,meshes,fork,expected=None,*,edition="index"):
    if edition not in ("index","challenge","models"):raise ValueError("unknown portable edition")
    packs=json.loads((ASSETS/"packs/index.json").read_text())
    for scene in sorted(meshes):
        folder=ASSETS/("packs" if scene in packs else scene)
        detail=packs[scene] if scene in packs else json.loads((folder/"index.json").read_text())
        if expected and detail["sha"]!=expected:raise ValueError("stale geometry")
        content=(folder/f"{scene}.bin.gz").read_bytes()
        assert hashlib.sha256(gzip.decompress(content)).hexdigest().startswith(detail["sha"])
        packed[scene+"/pack"]=encode(content,False)
    code={
        "core":(VENDOR/"build/three.core.js").read_text(),
        "three":(VENDOR/"build/three.module.js").read_text(),
        "OrbitControls":(VENDOR/"examples/jsm/controls/OrbitControls.js").read_text(),
        "RoundedBoxGeometry":(VENDOR/"examples/jsm/geometries/RoundedBoxGeometry.js").read_text(),
        "BufferGeometryUtils":(VENDOR/"examples/jsm/utils/BufferGeometryUtils.js").read_text(),
        "viewer":(STATIC/"viewer.js").read_text(),
        "schematic":(STATIC/"schematic.js").read_text(),
        "counter":(STATIC/"counter.js").read_text(),
        "field":(STATIC/"field.js").read_text(),
        "ui":(STATIC/"ui.js").read_text(),
    }
    source=(STATIC/"instrument.js").read_text()
    code["audio"]=source[source.index("export class KeysAudio"):source.index("export const keyPanel")]
    for k,v in code.items():packed[k+"/js"]=encode(v.encode())
    notices=[]
    for title,path in [
        ("Three.js",VENDOR/"LICENSE"),
        ("Franka Panda · MuJoCo Menagerie",X/"deps/menagerie/panda/LICENSE"),
        ("Safe Robotics Lab · Go2 Atomic Skills",X/"deps/go2_atomic/LICENSE"),
        ("Unitree Robotics · Unitree RL Gym",X/"deps/unitree_rl_gym/LICENSE")]:
        notices.append("<h3>"+html.escape(title)+"</h3><pre>"+html.escape(path.read_text())+"</pre>")
    common=(FRONT/"loader.js").read_text()+"\n"+(STATIC/"i18n.js").read_text()+"\n"
    if edition=="models":
        common+=(STATIC/"modelEn.js").read_text()+"\ninitI18n(modelEn);\n"
        common+=(STATIC/"predictor.js").read_text()+"\n"
        common+=(STATIC/"modelroom.js").read_text()+"\n"
        sheet=STATIC/"models.css"
    else:
        common+=(STATIC/"replayEn.js").read_text()+"\ninitI18n(replayEn);\n"
        sheet=FRONT/("style.css" if edition=="index" else "challenge.css")
    files={"DATA":json.dumps(packed,separators=(",",":")),"FORK":encode(fork,False),
           "MENU":json.dumps(menu,ensure_ascii=False).replace("<","\\u003c"),
           "CREDITS":"".join(notices),"SCRIPT":common+(FRONT/f"{edition}.js").read_text(),
           "ICON":"data:image/svg+xml;base64,"+encode((STATIC/"emblem.svg").read_bytes(),False),
           "STYLE":(STATIC/"base.css").read_text()+"\n"+sheet.read_text()}
    page=(FRONT/f"{edition}.html").read_text()
    for tag,insert in files.items():
        anchor="{{"+tag+"}}"
        if anchor not in page:raise ValueError(anchor)
        page=page.replace(anchor,insert)
    return page


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--tracks",action="store_true")
    parser.add_argument("--html",action="store_true")
    args=parser.parse_args()
    if args.tracks or not args.html:tracks()
    if args.html or not args.tracks:bundle()
