"""Prepare real-time evaluation trajectories and a synthetic piano track for private previews.

Run from the studio Python environment. Geometry and poses are the same as /live.
"""
from __future__ import annotations
import argparse
from hashlib import sha256
import json
import math
import wave

import numpy as np

from .common import ROOT, ASSETS, DT
from .server import new_trial, wire

OUT=ROOT/"film"
SETUPS={
    "relay":("relay-slip",0,"source"),"upright":("kitchen-right",0,"clearance"),
    "fingers":("kitchen-watch",0,"flash"),"fixcup":("kitchen-restore",0,"flash"),
    "arm":("jam",0,"flash"),"go2":("normal",0,"flash"),"g1":("normal",0,"flash"),
    "home":("routine",0,"flash"),"piano":("normal",0,"flash"),
    "stance":("offset",0,"flash"),"transfer":("far",7004,"source"),
    "store":("hall",0,"auto"),"search":("search",0,"auto"),"pallet":("cart-drag",0,"auto"),
    "supper":("kitchen-full",0,"flash"),"octaves":("spectrum",0,"flash"),"encore":("crossfade",0,"flash")
}
HZ=48000


def piano_audio(frames,destination):
    # Only threshold crossings in the simulated keyboard can start or stop a voice.
    held={}
    notes=[]
    for s in frames:
        for note,on in s["events"]:
            if on:held[note]=s["t"]
            elif note in held:notes.append((note,held.pop(note),s["t"]))
    for note,start in held.items():notes.append((note,start,frames[-1]["t"]))
    audio=np.zeros((int(HZ*(len(frames)*DT+1.08))+2,2),np.float64)
    for note,start,stop in notes:
        length=stop-start
        f0=440.*2.**((note-69)/12.)
        x=np.arange(int((min(length,4.)+1.)*HZ))/HZ
        timbre=np.zeros_like(x)
        for i,level,decay in [(1,1.,2.5),(1.0019,.284,2.),(2.001,.42,1.2),(3.01,.16,.79),
                              (4.016,.108,.575),(5.04,.041,.46),(6.049,.042,.49),(8.09,.032,.27)]:
            timbre+=level*np.sin(2*math.pi*i*f0*x)*np.exp(-x/decay)
        attack=(1.-np.exp(-x/.003))*(.46+.54*np.exp(-x/.13))
        release=np.exp(-np.maximum(x-length,0.)/.14)
        tone=attack*release*timbre
        pan=.42 if note<60 else .585
        left=round(start*HZ)
        audio[left:left+len(tone),0]+=tone*(1-pan)
        audio[left:left+len(tone),1]+=tone*pan
    for delay,gain in [(.043,.058),(.079,.037),(.168,.10),(.339,.057)]:
        i=int(delay*HZ)
        audio[i:]+=audio[:-i,::-1]*gain
    audio=np.tanh(.87*audio)
    audio=audio/max(1.e-5,np.max(np.abs(audio)))*.79
    with wave.open(str(destination),"wb") as out:
        out.setnchannels(2);out.setsampwidth(2);out.setframerate(HZ)
        out.writeframes(np.int16(audio*32767).tobytes())
    return len(notes)


def capture(name):
    ch,seed,mode=SETUPS[name]
    k={"fingers":"g1","fixcup":"g1","upright":"g1","relay":"g1","stance":"g1","transfer":"g1","store":"go2","search":"g1","supper":"g1","pallet":"g1",
       "octaves":"piano","encore":"piano"}.get(name,name)
    timeline,info=new_trial(dict(scene=k,seed=seed,mode=mode,challenge=ch))
    frames=[]
    w=timeline.world
    seen=0
    while True:
        pose=w.packet(log_since=seen)
        seen=w.serial
        frames.append(pose)
        if w.terminal:break
        timeline.advance()
    assert w.terminal=="success",name
    if k=="piano":
        assert piano_audio(frames,OUT/(name+".wav"))==w.actual
    config=dict(scene=k,seed=seed,mode=mode,challenge=ch)
    filename=OUT/(name+".json")
    pack=(json.loads((ASSETS/info["geometry"]/"index.json").read_text()) if info.get("geometry") else
          json.loads((ASSETS/"packs/index.json").read_text())[k])
    filename.write_text(wire(dict(info=info,config=config,sha=pack["sha"],frames=frames)))
    changes=[]
    for s in frames:
        if not changes or changes[-1][-1]!=s["label"]:changes.append([s["f"],s["label"]])
    print(name,len(frames),sha256(filename.read_bytes()).hexdigest()[:10],changes)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("names",nargs="*")
    args=parser.parse_args()
    OUT.mkdir(exist_ok=True,parents=True)
    for k in args.names or SETUPS:capture(k)

if __name__=="__main__":main()
