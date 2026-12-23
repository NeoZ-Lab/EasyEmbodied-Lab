"""Render actual /live poses and three LIBERO camera tracks for a local screening.

Requires a running studio, optional Playwright (Chromium) and ffmpeg. Only the
five LIVE scenes use the new WebGL renderer. LIBERO shows the source frames.
"""
from __future__ import annotations
import argparse
import base64
import json
import os
import subprocess as sp
import time
from paths import DATA

ROOT=DATA/"playground"
FILM=ROOT/"film"
OUT=ROOT/"showcase"
STILLS={
    "fingers":[211,445,546,575,704,840,1011],"fixcup":[339,643,926,974,1067,1116,1255],
    "upright":[36,275,490,671,903,947,1009,1111,1212,1280,1336,1365,1396,1415,1475,1510,1666,1736,1900],
    "relay":[26,54,104,128,155,191,235,297,354,366,400],
    "pallet":[7,61,116,160,216],"store":[32,99,228,307,481],
    "search":[50,191,400,550,637,755,840],"supper":[19,136,234,327,439,532,630,730,994,1139,1378],
    "octaves":[4,76,132,215,286,359],"encore":[43,173,286,349,438],
    "fork":[0,105,278],"arm":[5,94,277,379],"go2":[41,80,163,218,304],
    "g1":[52,203,335,376],"home":[92,186,258,364,545,685],
    "piano":[3,91,199,293,471,539],"stance":[26,102,159],"transfer":[101,216,280,363],
}
POSTERS={"fingers":546,"fixcup":949,"upright":1396,"relay":105,"store":307,"search":190,"pallet":109,"supper":713,"octaves":132,"encore":349,"transfer":337,"stance":155}
FPS=25
HEADER="""<!DOCTYPE html><html><head><style>*{margin:0} #screen,canvas{display:block;width:100vw;height:100vh;overflow:hidden;}</style><script type=importmap>{"imports":{"three":"/vendor/build/three.module.js"}}</script></head><body><div id=screen></div></body></html>"""


def run(*args):
    sp.run(["ffmpeg","-nostdin","-hide_banner","-loglevel","error","-y",*map(str,args)],check=True)


def extract():
    for track in ("direct","hold","long"):
        folder=FILM/track
        folder.mkdir(exist_ok=True)
        run("-threads",2,"-i",ROOT/"demos/fork/37"/(track+".mp4"),"-start_number",0,
            "-threads",2,"-q:v",1,folder/"%04d.jpg")


def split(page,i):
    t=min(11,i/FPS)
    images=[]
    for k,lim in (("direct",220),("hold",220),("long",161)):
        index=min(lim,int(t*20+1.e-9))
        images.append(base64.b64encode((FILM/k/("%04d.jpg"%index)).read_bytes()).decode())
    return base64.b64decode(page.evaluate("data=>window.reel.split(data)",dict(time=t,images=images)))


def init(page,port):
    page.goto(f"http://127.0.0.1:{port}/api/health",wait_until="commit")
    page.set_content(HEADER)
    page.evaluate("""async()=>{const {Reel}=await import("/static/director.js");window.reel=new Reel()}""")


def poster(page,name):
    # Render a clean frame before the video captions and timer are painted.
    track=json.loads((FILM/(name+".json")).read_text())
    page.evaluate("data=>reel.load(data)",dict(name=name,**track))
    image=page.evaluate("""i=>{
        reel.paint(i);
        const canvas=document.createElement("canvas");
        canvas.width=768;
        canvas.height=432;
        const c=canvas.getContext("2d");
        c.imageSmoothingQuality="high";
        c.drawImage(reel.v.renderer.domElement,0,0,canvas.width,canvas.height);
        return canvas.toDataURL('image/webp',.93).split(",")[1];
    }""",POSTERS[name])
    image=base64.b64decode(image)
    if image[8:12]!=b"WEBP" or len(image)<3000:raise RuntimeError(name+" invalid image")
    (ROOT/"assets"/"thumbs"/(name+".webp")).write_bytes(image)
    print(name,len(image),"bytes")


def export(page,name,stills=False):
    print("Rendering",name,flush=True)
    start=time.monotonic()
    if name=="fork":
        extract()
        n=276
        page.evaluate("()=>reel.load({name:'fork'})")
        draw=lambda i:split(page,i)
    else:
        track=json.loads((FILM/(name+".json")).read_text())
        n=len(track["frames"])
        page.evaluate("data=>reel.load(data)",dict(name=name,**track))
        draw=lambda i:base64.b64decode(page.evaluate("i=>reel.paint(i)",i))
    if stills:
        for i in STILLS[name]:
            (FILM/f"{name}-{i:03d}.jpg").write_bytes(draw(min(i,n-1)))
        return
    args=["ffmpeg","-v","error","-y","-f","image2pipe","-framerate",str(FPS),"-threads","2","-vcodec","mjpeg","-i","pipe:0"]
    if name in ("piano","octaves","encore"):args+=["-i",str(FILM/(name+".wav"))]
    else:args+=["-f","lavfi","-i","anullsrc=r=48000:cl=stereo"]
    tmp=FILM/(name+".tmp.mp4")
    args+=["-t",str((n+FPS)/FPS),"-pix_fmt","yuv420p","-c:v","libx264","-threads","3","-preset","veryfast","-crf","17","-c:a","aac","-b:a","160k","-movflags","+faststart",str(tmp)]
    with sp.Popen(args,stdin=sp.PIPE) as enc:
        for i in range(n):
            jpg=draw(i)
            enc.stdin.write(jpg)
            if i%100==99:print(f"{name} {i+1}/{n} {time.monotonic()-start:.1f}s",flush=True)
        for _ in range(FPS):enc.stdin.write(jpg)
        enc.stdin.close()
        if enc.wait():raise RuntimeError(f"encoder failed for {name}")
    tmp.replace(OUT/(name+".mp4"))
    print("Done",name,round(time.monotonic()-start,2),flush=True)


def join(name,segments):
    inputs=[]
    chain=[]
    for j,(k,start,end) in enumerate(segments):
        inputs.extend(("-threads","2","-i",OUT/(k+".mp4")))
        cut=f"start={start}:end={end}"
        chain.extend([f"[{j}:v]trim={cut},setpts=PTS-STARTPTS[v{j}]",f"[{j}:a]atrim={cut},asetpts=PTS-STARTPTS[a{j}]"])
    chain.append("".join(f"[v{j}][a{j}]" for j in range(len(segments)))+f"concat=n={len(segments)}:v=1:a=1[outv][outa]")
    tmp=FILM/(name+".tmp.mp4")
    run(*inputs,"-filter_complex_threads",2,"-filter_complex",";".join(chain),"-map","[outv]","-map","[outa]",
        "-r",25,"-c:v","libx264","-crf",18,"-pix_fmt","yuv420p","-threads",4,"-c:a","aac","-b:a","160k","-movflags","+faststart",tmp)
    tmp.replace(OUT/(name+".mp4"))


def main():
    a=argparse.ArgumentParser()
    a.add_argument("--port",type=int,default=int(os.environ.get("STUDIO_PORT","7861")))
    a.add_argument("--stills",action="store_true")
    a.add_argument("--posters",action="store_true")
    a.add_argument("--join",action="store_true")
    a.add_argument("--extended",action="store_true")
    a.add_argument("names",nargs="*")
    args=a.parse_args()
    FILM.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    if args.extended:
        join("extended",[
            ("store",1.92,9.64),("store",17.08,20.48),("search",7.32,10.84),("search",27.08,34.96),
            ("pallet",1.76,9.04),("supper",2.32,6.52),("supper",12.6,17.44),("supper",20.4,27.12),
            ("supper",28.08,32.48),("supper",38.68,42.52),("supper",45.84,50.52),("supper",53.56,58.4),
            ("encore",0.,22.4)])
        return
    if args.join:
        join("highlights",[
            ("fork",3.36,11.96),("arm",2.68,7.6),("arm",13.32,17.64),
            ("go2",1.76,9.76),("g1",11.72,17.28),("stance",3.28,8.32),
            ("home",6.24,11.88),("home",13.48,15.96),("home",20.2,22.92),("home",24.28,28.36),
            ("piano",0,4.96),("piano",7.52,12.96),("piano",19.16,23.12)])
        return
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        with pw.chromium.launch(args=["--enable-unsafe-swiftshader","--use-angle=swiftshader","--disable-dev-shm-usage"]) as browser:
            page=browser.new_page(viewport={"width":1280,"height":720},device_scale_factor=1,locale="zh-CN")
            page.on("pageerror",lambda e:print(e))
            init(page,args.port)
            if args.posters:
                for name in args.names or POSTERS.keys():poster(page,name)
            else:
                for name in args.names or STILLS.keys():export(page,name,args.stills)

if __name__=="__main__":main()
