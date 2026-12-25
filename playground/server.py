"""Private local studio. One CPU-only simulator and branch history per WebSocket."""
from __future__ import annotations
from contextlib import asynccontextmanager
import asyncio
import json
import logging
import math
import os
import contextlib
import time
from urllib.parse import urlsplit

import numpy as np
import mujoco as mj
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.datastructures import MutableHeaders
from starlette.middleware.gzip import GZipMiddleware
from easyembodied.games.server import install as install_games

from .catalog import create, SCENES, ACTIONS
from .common import ASSETS, ROOT, DT, HERE
from .plans import plans_public, registry, frozen
from .timeline import Timeline, Snapshot
from .practice import catalog as lessons, question, try_options
from .paired import Paired, presets
from .predict import attach
from .cup_policy import CACHE as ADVICE, evidence
from . import saves, portable, restore, righting
from . import advisor, vla, dev_assets, cart, hall, kitchen, recital, finger_task, finger_policy, relay
from .finger_watch import NETWORK as FINGER_NET, CALIBRATION as FINGER_LIMIT
from .strokes import FILE as STROKES, POLICIES as STROKE_MODES, StrokeTrial

STATIC=HERE/"static"
FORK=ROOT/"demos/fork"
BRANCH_PY=ROOT.parent/"sim-venv/bin/python"
branch_rooms=set()
PACKS=ASSETS/"packs"
KEYSET=set("wasdfgqehjkl;")
LOG=logging.getLogger("uvicorn.error")
SPEEDS=(.25,.5,1.,1.5,2.)
running=set()
packs={}
relay_pack={}
cart_pack={}
kitchen_pack={}
hall_packs={}


def load():
    packs.update(json.loads((PACKS/"index.json").read_text()))
    counter=ASSETS/"kitchen/index.json"
    if counter.exists():
        kitchen_pack.update(json.loads(counter.read_text()))
        if kitchen_pack["nb"]!=kitchen.counter().nbody:raise RuntimeError("stale kitchen model")
    team=ASSETS/"relay/index.json"
    if team.exists():
        relay_pack.update(json.loads(team.read_text()))
        if relay_pack["nb"]!=relay.world().nbody:raise RuntimeError("stale relay model")
    extra=ASSETS/"cart/index.json"
    if extra.exists():
        cart_pack.update(json.loads(extra.read_text()))
        if cart_pack["nb"]!=cart.garage().nbody:raise RuntimeError("stale cart model, run ./studio bake")
    for robot in ("go2","g1"):
        code="hall-"+robot
        manifest=ASSETS/code/"index.json"
        if manifest.exists():
            hall_packs[code]=json.loads(manifest.read_text())
            if hall_packs[code]["nb"]!=hall.board(robot).nbody:raise RuntimeError("stale navigation model")
    for scene in SCENES:
        world=create(scene)
        if packs[scene]["nb"]!=world.m.nbody:
            raise RuntimeError("geometry is stale, run python -m playground.geometry")
        world.packet()
    registry()


@asynccontextmanager
async def lifespan(app):
    await asyncio.to_thread(load)
    yield


app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None,lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware,allowed_hosts=["localhost","127.0.0.1","[::1]"])
class LocalHTTP:
    """Use pure ASGI so cancelled video reads can disconnect during seeks.

    Byte ranges for the MP4 and packaged replay must refer to unmodified bytes.
    The geometry endpoint already serves compressed data with its own ETag.
    """
    def __init__(self,app):
        self.inner=app
        self.compressed=GZipMiddleware(app,minimum_size=2500,compresslevel=3)

    async def __call__(self,scope,receive,send):
        if scope["type"]!="http":return await self.inner(scope,receive,send)
        path=scope["path"]
        async def write(message):
            if message["type"]=="http.response.start":
                h=MutableHeaders(scope=message)
                h["X-Content-Type-Options"]="nosniff"
                h["Referrer-Policy"]="no-referrer"
                h["X-Frame-Options"]="DENY"
                h["Cross-Origin-Resource-Policy"]="same-origin"
                if path.startswith("/static/") or path in ("/","/api/index"):
                    h["Cache-Control"]="no-cache"
            await send(message)
        encode=(path.endswith((".css",".js",".json",".svg")) or path.startswith("/api/"))
        if any(k.lower()==b"range" for k,_ in scope["headers"]):encode=False
        handler=self.compressed if encode else self.inner
        return await handler(scope,receive,write)


app.add_middleware(LocalHTTP)
install_games(app)
app.mount("/static",StaticFiles(directory=STATIC),name="static")
app.mount("/vendor",StaticFiles(directory=ROOT/"vendor/three"),name="vendor")
if dev_assets.DEV.is_dir():
    app.mount("/studydata",StaticFiles(directory=dev_assets.DEV),name="studydata")
app.mount("/forkdata",StaticFiles(directory=FORK,check_dir=False),name="forkdata")
app.mount("/showcase",StaticFiles(directory=ROOT/"showcase",check_dir=False),name="showcase")
app.mount("/gallery",StaticFiles(directory=ASSETS/"thumbs",check_dir=False),name="gallery")


@app.get("/")
async def index():
    return FileResponse(STATIC/"index.html")


@app.get("/api/health")
async def health():
    return dict(ready=True,studio="EasyEmbodied-Lab",instance=os.environ.get("EASYEMBODIED_INSTANCE","foreground"),
                handroom=has_handroom(),scenes=list(packs),mujoco=mj.__version__,fork=(FORK/"index.json").exists())


@app.get("/api/index")
async def catalog():
    data=registry()
    runs=data.get("runs",[])
    flash=dict(backend=data.get("model"),attempts=len(runs),valid=sum(int(r["valid"]) for r in runs),
               tokens=sum(r.get("tokens",{}).get("total_tokens",0) for r in runs))
    return dict(packs=packs,saves=True,reel=True,handroom=has_handroom(),composer=True,recital=True,recital_study=(ASSETS/"recital-study.json").is_file(),plans=plans_public(),physics=mj.__version__,flash=flash,
                pair=presets(ADVICE.exists(),(ROOT/"policies/probe-age-v1.json").exists(),STROKES.is_file(),bool(cart_pack),len(hall_packs)==2,bool(kitchen_pack),bool(relay_pack)),
                relay=relay_pack or None,relay_study=(ASSETS/"relay-study.json").is_file(),
                finger=FINGER_NET.is_file() and FINGER_LIMIT.is_file() and bool(kitchen_pack),
                finger_study=finger_policy.CACHE.is_file() and finger_policy.ASSET.is_file(),
                righting=bool(kitchen_pack),upright_study=(ASSETS/"upright-study.json").is_file(),
                restore=bool(kitchen_pack),restore_study=(ASSETS/"restore-study.json").is_file(),
                kitchen=kitchen_pack or None,kitchen_study=(ASSETS/"kitchen-study.json").is_file(),
                halls=hall_packs or None,hall_study=(ASSETS/"hall-study.json").is_file(),
                cart=cart_pack or None,cart_study=(ASSETS/"cart-study.json").is_file(),strokes=STROKES.is_file(),
                practice=lessons(),live_advice=advisor.available(),live_vla=has_handroom() and vla.available(),
                audit=all((ROOT/"export"/name).is_file() for name in ("Embodied-evidence.zip","Embodied-analysis.html")),
                offline=(ROOT/"offline/Embodied-replay.html").is_file(),
                challenge=(ROOT/"offline/Embodied-challenge.html").is_file(),
                movies=[p.stem for p in (ROOT/"showcase").glob("*.mp4")],
                thumbs=[p.stem for p in (ASSETS/"thumbs").glob("*.webp")],
                cup_advice=ADVICE.exists() and (ASSETS/"cup-choices.json").is_file(),
                late=dev_assets.LATE.is_file(),
                development=dev_assets.PUBLIC.is_file() and any(getattr(r,"name","")=="studydata" for r in app.routes),
                transfer=(ASSETS/"transfer.json").exists() and (ROOT/"policies/probe-age-v1.json").exists(),
                review=(ASSETS/"review.json").is_file(),fork=(FORK/"index.json").is_file())


@app.get("/evidence")
async def evidence_view():
    file=ROOT/"export/Embodied-analysis.html"
    if not file.is_file():raise HTTPException(404)
    return FileResponse(file,media_type="text/html",headers={"Cache-Control":"no-cache"})


@app.get("/download/evidence")
async def evidence_archive():
    file=ROOT/"export/Embodied-evidence.zip"
    if not file.is_file():raise HTTPException(404)
    return FileResponse(file,media_type="application/zip",filename=file.name,headers={"Cache-Control":"no-cache"})


@app.get("/download/{edition}")
async def download_player(edition:str):
    if edition not in ("replay","challenge"):raise HTTPException(404)
    file=ROOT/"offline"/f"Embodied-{edition}.html"
    if not file.is_file():raise HTTPException(404)
    return FileResponse(file,media_type="application/octet-stream",filename=file.name,
                        headers={"Cache-Control":"no-cache","Content-Security-Policy":"default-src 'none'; sandbox"})


@app.get("/api/reel/{mesh}")
async def reel(mesh:str,sha:str):
    manifests={**packs,**hall_packs,"relay":relay_pack,"cart":cart_pack,"kitchen":kitchen_pack}
    if mesh not in portable.SCENES or not manifests.get(mesh):raise HTTPException(404)
    if manifests[mesh]["sha"]!=sha:raise HTTPException(409)
    body=await asyncio.to_thread(portable.shell,mesh,sha)
    return Response(body,media_type="text/plain",
                    headers={"Cache-Control":"no-cache","Content-Security-Policy":"default-src 'none'; sandbox"})


@app.get("/api/review")
async def review():
    file=ASSETS/"review.json"
    if not file.is_file():raise HTTPException(404)
    return FileResponse(file,media_type="application/json",headers={"Cache-Control":"no-cache"})


@app.get("/api/cup-choices")
async def cup_results():
    file=ASSETS/"cup-choices.json"
    if not file.exists():raise HTTPException(404)
    return FileResponse(file,media_type="application/json",headers={"Cache-Control":"no-cache"})


@app.get("/api/strokes")
async def strokes():
    if not STROKES.is_file():raise HTTPException(404)
    return FileResponse(STROKES,media_type="application/json",headers={"Cache-Control":"no-cache"})


@app.get("/api/strokes/records")
async def stroke_pairs():
    file=ASSETS/"stroke-pairs.json"
    if not file.is_file():raise HTTPException(404)
    return FileResponse(file,media_type="application/json",filename="embodied-strokes.json",
                        headers={"Cache-Control":"no-cache"})


@app.get("/api/transfer")
async def transfer():
    file=ASSETS/"transfer.json"
    if not file.exists():raise HTTPException(404)
    return FileResponse(file,media_type="application/json",headers={"Cache-Control":"no-cache"})

@app.get("/api/transfer/records")
async def transfer_pairs():
    file=ASSETS/"transfer-pairs.json"
    if not file.exists():raise HTTPException(404)
    return FileResponse(file,media_type="application/json",filename="embodied-transfer-pairs.json",
                        headers={"Cache-Control":"no-cache"})


@app.get("/api/records")
async def records():
    file=ASSETS/"runs.json"
    if not file.is_file():raise HTTPException(404)
    return FileResponse(file,media_type="application/json",filename="embodied-paired-runs.json",
                        headers={"Cache-Control":"no-cache"})


@app.get("/api/recital-study")
async def recital_results():
    path=ASSETS/"recital-study.json"
    if not path.is_file():raise HTTPException(404)
    return FileResponse(path,media_type="application/json")


@app.get("/api/relay-study")
async def relay_result():
    asset=ASSETS/"relay-study.json"
    if not asset.is_file():raise HTTPException(404)
    return FileResponse(asset,media_type="application/json")


@app.get("/api/finger-study")
async def finger_result():
    if not finger_policy.ASSET.is_file():raise HTTPException(404)
    return FileResponse(finger_policy.ASSET,media_type="application/json")


@app.get("/api/upright-study")
async def upright_results():
    path=ASSETS/"upright-study.json"
    if not path.exists():raise HTTPException(404)
    return FileResponse(path,media_type="application/json",headers={"Cache-Control":"no-cache"})


@app.get("/api/restore-study")
async def restore_results():
    path=ASSETS/"restore-study.json"
    if not path.exists():raise HTTPException(404)
    return FileResponse(path,media_type="application/json",headers={"Cache-Control":"no-cache"})


@app.get("/api/kitchen-study")
async def kitchen_results():
    path=ASSETS/"kitchen-study.json"
    if not path.is_file():raise HTTPException(404)
    return FileResponse(path,media_type="application/json")


@app.get("/api/hall-study")
async def hall_evaluation():
    path=ASSETS/"hall-study.json"
    if not path.is_file():raise HTTPException(404)
    return FileResponse(path,media_type="application/json",headers={"Cache-Control":"no-cache"})


@app.get("/api/cart-study")
async def cart_evaluation():
    path=ASSETS/"cart-study.json"
    if not path.is_file():raise HTTPException(404)
    return FileResponse(path,media_type="application/json",headers={"Cache-Control":"no-cache"})


@app.get("/pack/{scene}")
async def geometry(scene:str,request:Request):
    info=relay_pack if scene=="relay" else kitchen_pack if scene=="kitchen" else cart_pack if scene=="cart" else hall_packs.get(scene,packs.get(scene))
    if not info:raise HTTPException(404)
    folder=ASSETS/scene if scene in ("cart","kitchen","relay") or scene in hall_packs else PACKS
    h={"ETag":'"'+info["sha"]+'"',"Content-Encoding":"gzip","Cache-Control":"private,max-age=3600"}
    if request.headers.get("if-none-match")==h["ETag"]:return Response(status_code=304,headers=h)
    return FileResponse(folder/(scene+".bin.gz"),media_type="application/octet-stream",headers=h)


def native(v):
    if isinstance(v,np.generic):return v.item()
    raise TypeError(type(v).__name__)


def wire(obj):
    return json.dumps(obj,ensure_ascii=False,allow_nan=False,separators=(',',':'),default=native)


def control_value(action,val):
    if action=="keys":
        if not isinstance(val,list) or len(val)>len(KEYSET) or not all(isinstance(k,str) and k in KEYSET for k in val):
            raise ValueError("invalid keys")
        return sorted(set(val))
    if action=="hit":
        if type(val) is not int or not 0<=val<=9:raise ValueError("invalid key")
        return val
    return None


def kitchen_marks(w):
    """Default frame positions for the undisturbed path, always integrated in order."""
    if isinstance(w,righting.Righting):return righting.MARKS
    if isinstance(w,restore.Restore):return restore.MARKS
    if isinstance(w,finger_task.FingerTrial):
        return [(332,"开门"),(532,"夹杯"),(546,"做判断"),(790,"放杯"),(950,"关柜"),(1240,"结局")]
    prefix=[(332,"开门")] if w.entry else []
    delay=228 if w.entry else 0
    points=prefix+[(272+delay,"伸手"),(304+delay,"夹杯")]
    if w.challenge in ("kitchen-slip","kitchen-full") and w.initial_mode=="auto":
        points.append((358+delay,"重夹"))
        delay+=77
    return points+[(450+delay,"放杯"),(612+delay,"推门"),(704+delay,"复查")]


def new_trial(params):
    scene=params.get("scene")
    if not isinstance(scene,str) or scene not in SCENES:raise ValueError("unknown scene")
    policy=params.get("mode","flash")
    config=frozen(scene)
    if policy=="rua" and scene!="home":raise ValueError("wrong policy")
    mode=config["mode"] if policy in ("flash","rua","coach") else policy
    challenge=params.get("challenge","normal")
    house=scene=="g1" and challenge in (*kitchen.TASKS,finger_task.TASK,restore.TASK,righting.TASK)
    cup_coach=scene=="home" and policy=="coach"
    prediction=params.get("prediction","control")
    if "prediction" in params and (not cup_coach or prediction not in ("off","monitor","control")):
        raise ValueError("prediction mode requires the cup exercise")
    if cup_coach:
        from .observed import ObservedPanda
        seed=params.get("seed",0)
        _,modes,challenges=SCENES[scene]
        if type(seed) is not int or not 0<=seed<=9999 or mode not in modes or challenge not in challenges:
            raise ValueError("invalid scenario")
        w=ObservedPanda(scene,seed,mode,challenge)
        if prediction!="off":attach(w)
    elif house and challenge==righting.TASK:
        config=frozen("home")
        init=params.get("seed",0)
        load=5.3 if type(init) is int and 9700<=init<9740 else None
        w=attach(righting.Righting(init,"clearance" if policy=="flash" else policy,load))
    elif house and challenge==restore.TASK:
        config=frozen("home")
        w=attach(restore.Restore(params.get("seed",0),policy))
    elif house and challenge==finger_task.TASK:
        config=frozen("home")
        w=finger_task.FingerTrial(params.get("seed",0),policy)
    elif house:
        config=frozen("home")
        if policy not in (*kitchen.MODES,"flash"):raise ValueError("unknown kitchen policy")
        w=attach(kitchen.Kitchen(params.get("seed",0),config["mode"] if policy=="flash" else policy,challenge))
    elif scene=="piano" and challenge in recital.TASKS:
        if policy not in (*recital.MODES,"flash"):raise ValueError("unsupported recital controller")
        w=attach(recital.Recital(params.get("seed",0),mode,challenge,params.get("score")))
    elif scene in ("go2","g1") and challenge in hall.TASKS:
        w=attach(hall.Hall(scene,params.get("seed",0),policy,challenge,params.get("grid")))
    elif scene=="g1" and challenge in relay.TASKS:
        w=attach(relay.Relay(params.get("seed",0),policy,challenge))
    elif scene=="g1" and challenge in cart.TASKS:
        w=attach(cart.Delivery(params.get("seed",0),policy,challenge))
    elif scene=="arm" and isinstance(challenge,str) and challenge.startswith("gate-"):
        if not STROKES.is_file() or policy not in STROKE_MODES:raise ValueError("unknown stroke policy")
        w=attach(StrokeTrial(params.get("seed",0),challenge[5:],policy))
    else:
        w=attach(create(scene,params.get("seed",0),mode,challenge,phrase=params.get("phrase")))
    if policy in ("flash","rua","coach"):
        w.use_prediction=bool(w.monitor and scene in ("home","piano") and not isinstance(w,recital.Recital)
                              and (not cup_coach or prediction=="control"))
        w.log("Flash 离线方案" if config["source"]=="flash" else "本地预案",config["probe"],"system")
    if policy=="rua":
        w.cup_selector="rua"
        w.log("Fast-RUA · 离线复核","匹配两个旧视图与预测序列，检查候选顺序一致性","system")
    if policy=="coach":
        w.answers=[]
        w.log("决策练习","在关键帧暂停，自选下一项技能。练习数据不计入评测。","system")
    details=w.details()
    if cup_coach:
        details["prediction"]=prediction if w.monitor is not None else "off"
    if house:details.update(bookmarks=kitchen_marks(w))
    details.update(policy=policy,proposal=None if details.get("geometry") and not house else config,bodies=[w.m.body(i).name for i in range(w.m.nbody)])
    return Timeline(w),details


class Connection:
    def __init__(self,ws):
        self.ws=ws
        self.speed=1.
        self.paused=True
        self.sent=0
        self.serial=0
        self.timeline=None
        self.info=None
        self.transient=None
        self.auto_at=-1.
        self.next_tick=0.
        self.steps=0
        self.review_jobs={}
        self.reviewed={}

    async def cancel_review(self):
        jobs=list(self.review_jobs.values())
        self.review_jobs={}
        for task in jobs:task.cancel()
        if jobs:await asyncio.gather(*jobs,return_exceptions=True)
        self.reviewed={}

    async def compute(self,action,q,stimulus):
        """Return side information, never write to the live world."""
        try:
            if action=="preview":
                result=dict(status="ok",options=await asyncio.to_thread(try_options,stimulus))
            else:
                if q["id"]=="fingers":
                    result=await advisor.run(stimulus,fingers=True)
                    if result.get("status")=="ok":
                        pick,source=finger_policy.decide(stimulus,"flash",{"with":result})
                        result.update(recommendation=pick,reason=finger_task.reason_text(source))
                else:result=await advisor.run(stimulus)
        except asyncio.CancelledError:raise
        except Exception:
            LOG.exception("Practice side branch failed")
            result=dict(status="failed")
        # A seek or an answer invalidates the previous request, even at equal times.
        if self.review_jobs.get(action) is not asyncio.current_task():return
        if not self.paused or question(self.timeline.world)!=q:return
        self.reviewed[action]=result
        with contextlib.suppress(WebSocketDisconnect,RuntimeError,OSError):
            await self.ws.send_text(wire(dict(type="practice",action=action,frame=q["frame"],
                                               question=q["id"],report=result)))

    async def practice(self,req,q):
        op=req.get("op")
        if (not self.paused or not q or type(req.get("frame")) is not int
                or req["frame"]!=q["frame"] or q["id"]!=req.get("question")):
            await self.ws.send_text(wire(dict(type="warning",text="这个决定已经过期，请使用当前画面")))
            return
        tl=self.timeline
        if (q["id"]=="cup" and not q.get("advice") and
                (op=="inquire" or op=="answer" and req.get("value") in ("rule","model","cache"))):
            await self.ws.send_text(wire(dict(type="warning",text="本轮无预测建议。请选择沿用或复测。")))
            return
        if op in ("preview","inquire"):
            if op=="inquire" and q["id"] not in ("cup","fingers"):raise ValueError("no live model for this question")
            if op in self.reviewed and self.reviewed[op].get("status")=="ok":
                await self.ws.send_text(wire(dict(type="practice",action=op,frame=q["frame"],
                                                   question=q["id"],report=self.reviewed[op])))
                return
            if op in self.review_jobs and not self.review_jobs[op].done():return
            stimulus=Snapshot(tl.world) if op=="preview" else tl.world.reading if q["id"]=="fingers" else evidence(tl.world)
            self.review_jobs[op]=asyncio.create_task(self.compute(op,q,stimulus))
            return
        value=req.get("value")
        item=dict(id=q["id"],frame=q["frame"],choice=value)
        if q["id"]=="fingers" and value in ("live-choice","recommended"):
            if value=="live-choice":
                candidate=self.reviewed.get("inquire",{})
                if (candidate.get("status")!="ok" or
                    candidate.get("digest")!=finger_policy.fingerprint(tl.world.reading)):
                    raise ValueError("stale G1 suggestion")
            else:candidate=q
            item.update(choice=candidate["recommendation"],source=value)
        elif value in ("model","cache"):
            if q["id"]!="cup":raise ValueError("expected cup")
            record=self.reviewed.get("inquire") if value=="model" else q.get("advice")
            if (not record or not q.get("advice") or record.get("digest")!=q["advice"]["digest"] or
                    value=="model" and record.get("status")!="ok" or value=="cache" and not record["matched"]):
                raise ValueError("no valid advice")
            tool=record["tool"]
            item.update(choice="rule" if tool=="fallback" else tool,source=value,advice=record)
        if not isinstance(item["choice"],str) or item["choice"] not in q["choices"]:
            raise ValueError("invalid choice")
        await self.cancel_review()
        tl.control("_answer",item)
        self.paused=False
        self.next_tick=time.monotonic()
        await self.publish("status")

    async def receive(self):
        data=json.loads(await self.ws.receive_text())
        if not isinstance(data,dict):raise ValueError("object expected")
        return data

    async def publish(self,kind="frame",**extra):
        tl=self.timeline
        if kind=="ready":self.info=extra["info"]
        state=tl.world.packet(log_since=self.sent)
        if hasattr(tl.world,"answers"):
            state["question"]=question(tl.world)
            state["answers"]=tl.world.answers
            # An observer can inspect the trace after the human commits. No score or
            # alarm is sent before the decision, including after resume and rewind.
            if (self.info or {}).get("prediction")=="monitor" and not any(
                    a["id"]=="cup" for a in tl.world.answers):
                state.pop("forecast",None)
            if state["question"]:self.paused=True
        self.sent=tl.world.serial
        self.serial+=1
        msg=dict(type=kind,id=self.serial,state=state,paused=self.paused,speed=self.speed,
                 rev=tl.revisions,oldest=tl.earliest,**extra)
        await self.ws.send_text(wire(msg))

    def advance_chunk(self,goal):
        tl=self.timeline
        records=[]
        while len(records)<24 and tl.world.frame<goal and not tl.world.terminal:
            if getattr(tl.world,"mode",None)=="manual" or question(tl.world):break
            tl.advance()
            state=tl.world.packet(log_since=self.sent)
            self.sent=tl.world.serial
            records.append(state)
            self.steps+=1
        return records

    async def forward_kitchen(self,goal):
        # Roll the same integration and log all observations, including the intervening ones.
        tl=self.timeline
        w=tl.world
        guide=tl.timelines[-1].world if isinstance(tl,Paired) else w
        if not isinstance(guide,kitchen.Kitchen) or type(goal) is not int or goal not in dict(kitchen_marks(guide)):
            raise ValueError("unexpected kitchen bookmark")
        self.paused=True
        if not isinstance(tl,Paired) and w.keys:tl.control("keys",[])
        while w.frame<goal and not w.terminal:
            records=await asyncio.to_thread(self.advance_chunk,goal)
            if not records:break
            await self.ws.send_text(wire(dict(type="burst",records=records,oldest=tl.earliest)))
        await self.publish("landing")

    async def action(self,req):
        action=req.get("op")
        val=req.get("value")
        tl=self.timeline
        w=tl.world
        if not isinstance(action,str):raise ValueError("missing command")
        if action in ("bookmark","backup") and isinstance(tl,Timeline):
            if w.terminal:
                if action=="bookmark":
                    await self.ws.send_text(wire(dict(type="warning",text="本局已结束，请导出轨迹或回退重试")))
                return
            auto=action=="backup"
            if auto:
                now=time.monotonic()
                if now-self.auto_at<.28:return
                self.auto_at=now
            else:
                self.paused=True
                if w.keys:tl.control("keys",[])
            item=saves.store.save(w,self.info,automatic=auto,previous=self.transient)
            if auto:
                self.transient=item["token"]
                await self.ws.send_text(wire(dict(type="backup",save=item)))
            else:
                await self.publish("status",save=item)
            return
        if action=="kitchen_skip":
            if question(w):
                await self.publish("landing")
                return
            await self.forward_kitchen(val)
            return
        if action=="select" and isinstance(tl,Paired):
            self.paused=True
            self.timeline,info=await asyncio.to_thread(tl.select,req.get("side"),req.get("frame"))
            # Transfer the chosen live timeline over the existing socket. No snapshots
            # are required for this handoff, and no token is put in a URL.
            self.sent=0
            self.speed=1.
            await self.ws.send_text(wire(dict(type="selected",frame=self.timeline.world.frame)))
            consent=await asyncio.wait_for(self.receive(),timeout=20)
            if consent!={"op":"join"}:raise ValueError("invalid handoff")
            await self.publish("ready",info=info)
            return
        if action=="ping":
            await self.ws.send_text(wire({"type":"pong"}))
            return
        q=question(w)
        if action in ("preview","inquire","answer"):
            await self.practice(req,q)
            return
        if q and action=="keys" and val==[]:
            tl.control("keys",[])
            return
        if q and (action in ACTIONS or action in ("play","step")):
            if action!="keys":await self.ws.send_text(wire(dict(type="warning",text="先选择一个操作，或回到更早的时刻")))
            return
        if action=="play":
            if not w.terminal:
                self.paused=False
                self.next_tick=time.monotonic()
        elif action=="pause":
            self.paused=True
            if w.keys:tl.control("keys",[])
        elif action=="speed":
            if type(val) not in (float,int) or val not in SPEEDS:raise ValueError("bad speed")
            self.speed=float(val)
        elif action=="step":
            self.paused=True
            await asyncio.to_thread(tl.advance)
        elif action=="rewind":
            if type(val) is not int:raise ValueError("expected frame")
            if not tl.earliest<=val<w.frame:
                await self.ws.send_text(wire({"type":"warning","text":"请选择可回到的历史帧"}))
                return
            self.paused=True
            await self.cancel_review()
            await asyncio.to_thread(tl.rewind,val)
            self.sent=0
            await self.publish("branch")
            return
        elif action=="position" and isinstance(w,recital.Recital):
            if w.mode!="manual":raise ValueError("first switch to free playing")
            tl.control("position",val)
        elif action in ("switch","release","delay") and (isinstance(w,relay.Relay)
               or isinstance(w,Paired) and isinstance(w.timelines[0].world,relay.Relay)):
            tl.control(action)
        elif action in hall.EDIT and isinstance(w,hall.Hall):
            if type(val) is not int or not 0<=val<hall.N:raise ValueError("unknown tile")
            tl.control(action,val)
        elif action in ACTIONS:
            tl.control(action,control_value(action,val))
            if action=="keys" and not self.paused:return
        else:raise ValueError("bad command")
        await self.publish("status")

    async def run(self):
        params=await asyncio.wait_for(self.receive(),timeout=18)
        if self.ws.url.path=="/pair":
            self.timeline=await asyncio.to_thread(Paired,params,new_trial)
            info=self.timeline.details()
        elif "resume" in params:
            restored=saves.store.resume(params.get("resume"),params.get("scene"))
            if restored is None:
                await self.ws.send_text(wire(dict(type="expired")))
                await self.ws.close(code=1000)
                return
            self.timeline,info=restored
        else:
            self.timeline,info=await asyncio.to_thread(new_trial,params)
        await self.publish("ready",info=info,resumed="resume" in params and isinstance(self.timeline,Timeline))
        while True:
            t=time.monotonic()
            if self.paused:
                req=await asyncio.wait_for(self.receive(),timeout=1800)
                await self.action(req)
                continue
            wait=self.next_tick-t
            if wait>0:
                try:
                    req=await asyncio.wait_for(self.receive(),timeout=wait)
                except asyncio.TimeoutError:pass
                else:
                    await self.action(req)
                    continue
            await asyncio.to_thread(self.timeline.advance)
            if self.timeline.world.terminal:self.paused=True
            await self.publish()
            self.steps+=1
            self.next_tick+=DT/self.speed
            if self.next_tick<time.monotonic()-.15:self.next_tick=time.monotonic()+.002


def local_ws(ws):
    origin=ws.headers.get("origin")
    if not origin:return True
    url=urlsplit(origin)
    return url.scheme in ("https","http") and url.netloc==ws.headers.get("host") and url.hostname in ("localhost","127.0.0.1","::1")


@app.websocket("/pair")
@app.websocket("/live")
async def live(ws:WebSocket):
    if not local_ws(ws) or len(running)>=12:
        await ws.close(code=1008)
        return
    running.add(ws)
    try:
        await ws.accept()
        session=Connection(ws)
        try:await session.run()
        finally:await session.cancel_review()
    except (WebSocketDisconnect,asyncio.CancelledError,asyncio.TimeoutError):pass
    except (ValueError,TypeError,KeyError,IndexError) as exc:
        LOG.warning("Invalid session: %s",type(exc).__name__)
        try:await ws.close(code=1008,reason="configuration rejected")
        except Exception:pass
    except Exception:
        LOG.exception("Simulator error")
        try:await ws.close(code=1011,reason="simulation error")
        except Exception:pass
    finally:running.discard(ws)


def has_handroom():
    return BRANCH_PY.is_file() and (FORK/"index.json").exists() and (ROOT.parent/"config/libero/config.yaml").exists()


def hand_command(command,frames=(80,85),tracks=("direct","hold","long","retry")):
    if not isinstance(command,dict):raise ValueError("expected object")
    op=command.get("op")
    if op=="reset" and command.get("frame") in frames and type(command["frame"]) is int:
        return dict(op="reset",frame=command["frame"])
    if op in ("vla","release") and set(command)=={"op"}:return dict(op=op)
    if op=="undo":return dict(op="undo")
    if op=="tape" and command.get("track") in tracks:
        return dict(op="tape",track=command["track"])
    if op=="move":
        keys=command.get("keys",[])
        grip=command.get("grip")
        speed=command.get("speed",1)
        if (type(speed) is not int or speed not in (1,2,3)
            or type(grip) is not int or grip not in (-1,1)
            or not isinstance(keys,list) or len(keys)>8 or
            not all(isinstance(k,str) and k in set("wasdqezx") for k in keys)):
            raise ValueError("invalid manual input")
        return dict(op=op,keys=keys,grip=grip,speed=speed)
    raise ValueError("invalid branch command")


@app.websocket("/libero")
async def handroom(ws:WebSocket):
    """One isolated CPU-only simulator per live LIBERO window, no executable input."""
    if not local_ws(ws) or len(branch_rooms)>=3 or not has_handroom():
        await ws.close(code=1008)
        return
    child=None
    branch_rooms.add(ws)
    try:
        await ws.accept()
        raw=json.loads(await asyncio.wait_for(ws.receive_text(),timeout=18))
        if not isinstance(raw,dict):raise ValueError("session expected")
        seed,start=raw.get("seed"),raw.get("frame",85)
        if type(seed) is not int or type(start) is not int:raise ValueError("invalid checkpoint")
        case=raw.get("study")
        request=dict(seed=seed,frame=start)
        if case is not None:
            record=dev_assets.lookup(case)
            frames=tuple(x["frame"] for x in record["anchors"])
            tracks=tuple(record["paths"])
            if start not in frames or seed!=record["seed"]:raise ValueError("wrong study checkpoint")
            request["study"]=case
            def parser(c):return hand_command(c,frames,tracks)
        else:
            rows=json.loads((FORK/"index.json").read_text())
            if start not in (80,85) or seed not in [x["seed"] for x in rows]:raise ValueError("unavailable seed")
            parser=hand_command
        # Deliberately avoid passing the user's environment or credentials to the legacy stack.
        env={k:os.environ[k] for k in ("LANG","LC_ALL","PATH","HOME","USER","LD_LIBRARY_PATH") if k in os.environ}
        env.update(EMBODIED_DATA=str(ROOT.parent),TMPDIR=str(ROOT.parent/"tmp"),
                   XDG_CACHE_HOME=str(ROOT.parent/"cache"),XDG_CONFIG_HOME=str(ROOT.parent/"config"),
                   PYTHONNOUSERSITE="1",MKL_NUM_THREADS="1",OMP_NUM_THREADS="1",CUDA_VISIBLE_DEVICES="")
        env["STUDIO_DEV_PREVIEW"]="1" if dev_assets.DEV_PREVIEW else "0"
        child=await asyncio.create_subprocess_exec(str(BRANCH_PY),"-B","-u","-m","playground.handroom",
             cwd=HERE.parent,env=env,stdin=asyncio.subprocess.PIPE,
             stdout=asyncio.subprocess.PIPE,limit=1024*640)

        async def transact(command):
            child.stdin.write((wire(command)+"\n").encode("utf-8"))
            await child.stdin.drain()
            line=await asyncio.wait_for(child.stdout.readline(),timeout=80)
            if not line:raise RuntimeError("legacy simulator ended")
            if not line.startswith(b"{"):raise RuntimeError("unexpected protocol message")
            return json.loads(line)

        await vla.play(ws,transact,seed,request,parser)
    except (asyncio.CancelledError,WebSocketDisconnect):pass
    except (ValueError,KeyError,TypeError,asyncio.TimeoutError):
        with contextlib.suppress(Exception):await ws.close(code=1008,reason="invalid input or idle")
    except Exception:
        LOG.exception("Live fork worker")
        with contextlib.suppress(Exception):await ws.close(code=1011,reason="worker offline")
    finally:
        if child and child.returncode is None:
            with contextlib.suppress(Exception):child.stdin.close()
            try:await asyncio.wait_for(child.wait(),timeout=2.5)
            except asyncio.TimeoutError:
                with contextlib.suppress(ProcessLookupError):child.terminate()
                try:await asyncio.wait_for(child.wait(),timeout=2.)
                except asyncio.TimeoutError:
                    with contextlib.suppress(ProcessLookupError):child.kill()
                    await child.wait()
        branch_rooms.discard(ws)
