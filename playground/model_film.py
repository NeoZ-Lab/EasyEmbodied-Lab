"""Optional bilingual walkthrough renderer for the four public model cases.

Uses a running studio, local Chromium, Playwright and ffmpeg. No camera pose
or timing changes the simulated action. Embedded frames are the measured
branches, shown at the labeled multipliers with pauses at the decision.
"""
import argparse
import base64
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import time

from paths import DATA

OUT=DATA/"playground/showcase/models"
QA=DATA/"playground/qa/model-film"
FPS=25
HTML="""<!doctype html><html><head><style>*{margin:0}#stage{width:510px;height:367px}</style>
<script type="importmap">{"imports":{"three":"/vendor/build/three.module.js"}}</script>
</head><body><main id="app"><div id="stage"></div></main></body></html>"""


def cuts(origin,end,hand):
    """Uncut, one control step per frame at 1x. Subsequent skips are exact ticks."""
    yield origin-32,0,0,30
    for tick in range(origin-31,origin+1):yield tick,0,1,1
    yield origin,1,0,72
    yield origin,2,0,81
    yield origin,3,0,34
    for tick in range(origin+1,origin+106):yield tick,3,1,1
    step=8 if hand else 4
    for tick in range(origin+105+step,end,step):yield tick,3,step,1
    yield end,4,0,92


def render(page,port,stills):
    page.goto(f"http://127.0.0.1:{port}/api/health",wait_until="commit")
    page.set_content(HTML)
    page.evaluate("""async()=>{
       const {ModelFilm}=await import("/static/modelFilm.js");
       window.clip=new ModelFilm();
       window.meta=await (await fetch("/api/index")).json();
       window.cfg=await (await fetch("/showcase/models/index.json")).json();
    }""")
    manifest=page.evaluate("cfg.featured.slice(0,4).map(k=>cfg.cases[k])")
    assert [i["id"] for i in manifest]==["shift-1","g1-6","g1-3","shift-447"]
    timeline=[]
    for item in manifest:
        ends=[item["paths"][item["methods"][name]["action"]]["end"] for name in (item["compare"],"mixed")]
        timeline.append(list(cuts(item["frame"],max(ends),item["hand"])))
    total=sum(j[3] for seq in timeline for j in seq)
    target=OUT/"EasyEmbodied-Lab.mp4"
    temp=QA/f".video-{os.getpid()}.mp4"
    encoder=None
    frame=0
    stamps=[]
    try:
        if not stills:
            encoder=subprocess.Popen(["ffmpeg","-nostdin","-hide_banner","-loglevel","error","-y",
                "-threads","2","-framerate",str(FPS),"-f","image2pipe","-vcodec","mjpeg","-i","pipe:0","-an",
                "-metadata","title=EasyEmbodied Lab | JEPA x Fast-RUA","-metadata","artist=ZZH",
                "-metadata","comment=Simulation only. Fast-RUA and V4.1 Flash decisions were recorded.",
                "-pix_fmt","yuv420p","-c:v","libx264","-threads","4","-preset","medium","-crf","16",
                "-movflags","+faststart",str(temp)],stdin=subprocess.PIPE)
        start=time.monotonic()
        for index,seq in enumerate(timeline):
            case=page.evaluate("i=>clip.open(i,cfg,meta)",index)
            stamps.append(dict(case=case["id"],start=frame/FPS,decision=(frame+62)/FPS))
            print(stamps[-1],flush=True)
            for tick,phase,speed,repeat in seq:
                progress=(frame+repeat)/total
                selected=(tick-case["origin"] in (-32,0,32,63,101) or phase==4)
                if not stills or selected:
                    jpeg=base64.b64decode(page.evaluate("row=>clip.paint(...row)",[tick,phase,speed,progress]))
                    if selected:(QA/f"{index}-{tick}-{phase}.jpg").write_bytes(jpeg)
                    if encoder:encoder.stdin.write(jpeg*repeat)
                frame+=repeat
            print(frame,"/",total,"frames",round(time.monotonic()-start,2),"s",flush=True)
        if not encoder:return
        encoder.stdin.close()
        if encoder.wait():raise RuntimeError("ffmpeg export failed")
        details=json.loads(subprocess.check_output(["ffprobe","-v","error","-of","json","-show_streams",str(temp)]))
        video=details["streams"][0]
        if int(video["nb_frames"])!=total or video["width"]!=1600 or video["height"]!=900:
            raise ValueError("unexpected movie timeline")
        digest=sha256(temp.read_bytes()).hexdigest()
        temp.replace(target)
        target.with_suffix(".mp4.json").write_text(json.dumps(dict(sha=digest,frames=total,fps=FPS,
            author="ZZH",chapters=stamps),ensure_ascii=False,indent=2))
        print(target,total/FPS,"seconds",digest)
    finally:
        if encoder and encoder.poll() is None:
            encoder.terminate()
            encoder.wait()
        temp.unlink(missing_ok=True)


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--port",type=int,default=int(os.environ.get("STUDIO_PORT","7861")))
    ap.add_argument("--stills",action="store_true")
    args=ap.parse_args()
    from playwright.sync_api import sync_playwright
    QA.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as manager:
        with manager.chromium.launch(args=["--enable-unsafe-swiftshader","--use-angle=swiftshader","--disable-dev-shm-usage"]) as browser:
            page=browser.new_page(viewport={"width":1024,"height":740},device_scale_factor=1.25,locale="zh-CN")
            page.on("pageerror",lambda e:print("renderer error",e,flush=True))
            render(page,args.port,args.stills)


if __name__=="__main__":main()
