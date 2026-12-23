"""Build three truncated observation clips for a local choose-before-reveal exercise."""
import json
import subprocess
from pathlib import Path

from .dev_vote import digest,write

STAGES=("first","second","probe")


def cut(source,dest,begin,end):
    tmp=dest.with_suffix(".part.mp4")
    n=end-begin+1
    # All official tapes have frame 0 with the initial observation, at 20 Hz.
    args=["ffmpeg","-hide_banner","-loglevel","error","-nostdin","-y","-threads","1",
          "-ss",f"{begin/20:.4f}","-i",str(source),"-an","-frames:v",str(n),
          "-vcodec","libx264","-threads","1","-preset","veryfast","-crf","14","-pix_fmt","yuv420p",
          "-g","10","-movflags","+faststart",str(tmp)]
    subprocess.run(args,timeout=18,check=True)
    probe=subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0",
              "-show_entries","stream=nb_frames,width,height,avg_frame_rate","-of","json",str(tmp)],timeout=10)
    info=json.loads(probe)["streams"][0]
    assert (int(info["nb_frames"]),info["avg_frame_rate"],info["width"],info["height"])==(n,"20/1",512,256)
    tmp.replace(dest)


def build(folder,record,rows):
    if not record.get("available"):return {}
    source=folder/"hold.mp4"
    note=folder/"cues.json"
    origin=digest(source)
    key=digest(__file__)
    prev=json.loads(note.read_text()) if note.is_file() else {}
    cues={}
    first=record["first"]
    second=record["second"]
    at=(first-30,first,second)
    for stage,start in zip(STAGES,at):
        target=folder/("cue-"+stage+".mp4")
        t=record[stage]
        start=max(0,start)
        header=dict(start=start,frame=t,traces=[dict(t=i,gap=rows[i]["gap"],z=round(1000.*rows[i]["state"][2],2))
                    for i in range(start,t+1)])
        data=prev.get("cues",{}).get(stage,{})
        if (prev.get("source")!=origin or prev.get("script")!=key or not target.exists()
            or data.get("start")!=start or data.get("frame")!=t or digest(target)!=data.get("sha")):
            cut(source,target,start,t)
        cues[stage]=dict(**header,sha=digest(target))
    write(note,dict(source=origin,script=key,cues=cues))
    return cues
