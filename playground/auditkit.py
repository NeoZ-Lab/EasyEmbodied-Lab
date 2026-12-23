"""Assemble the offline results workbook from published, anonymized decision tables."""
import csv
import io
import json
import re
from pathlib import Path
import tempfile
import zipfile

from .common import ASSETS, ROOT, HERE
from .grasp_assess import draw_bootstrap
from .proof import check as verify

OUT=ROOT/"export"
PAGE=OUT/"Embodied-analysis.html"
KIT=OUT/"Embodied-evidence.zip"
TEMPLATE=HERE/"proof"
MODULES=("development/index","development/policies","development/late","finger-study")


def subset(value,fields):
    return {k:value[k] for k in fields.split()}


def compact(obj):
    return json.dumps(obj,separators=(",",":"),ensure_ascii=False,allow_nan=False)


def table(records,header):
    result=io.StringIO()
    out=csv.writer(result,lineterminator="\n")
    if header:out.writerow(header)
    out.writerows(records)
    return result.getvalue().encode()


def load():
    blobs={k:(ASSETS/(k+".json")).read_bytes() for k in MODULES}
    digests={k:verify.sha(b) for k,b in blobs.items()}
    data,policy,late,fingers=[json.loads(v) for v in blobs.values()]
    verify.verify(policy["evidence"]==digests["development/index"] and not data["preview"] and
                  not late["preview"] and len(data["cases"])==72,"need complete matching runs")
    return data,policy,late,fingers,digests


def collect():
    data,policy,late,fingers,digests=load()
    extra={x["source"]:x for x in late["cases"]}
    alarms={x["source"]:x for x in late["ledger"]}
    decisions=[]
    branches=[]
    def add(c,kind,tracks,at):
        for name,item in tracks.items():
            if kind=="late" and name=="C":continue
            branches.append([c["key"],kind,name,"sim_steps",at["frame"],at["digest"],item["steps"],
                             int(item["success"]),item["trace"]])
    for r in data["cases"]:
        key=r["key"]
        c=subset(r,"key task seed condition duration onset initial first second probe alarm aa prefix selected guard")
        c["anchors"]={a["kind"]:subset(a,"frame digest tracks") for a in r["anchors"]}
        c.update(legal=list(r["paths"]),votes=r["choices"],paths={k:v["path"] for k,v in r["selections"].items()},
                 probe_residual=r.get("e5"),delayed_votes={},late=alarms[key]["check"],late_paths=alarms[key]["tracks"],
                 folds={k:subset(v,"sources take post") for k,v in policy["folds"][key].items() if k in
                        ("state","jepa","fusion","fusion2")})
        add(c,"early",r["paths"],c["anchors"]["first"])
        if key in extra:
            l=extra[key]
            verify.verify(l["paths"]["C"]["trace"]==r["paths"]["C"]["trace"] and r["initial"]==l["initial"],
                          "delayed base diverged")
            c["anchors"]["late"]=subset(l["anchors"][0],"frame digest tracks")
            c["delayed_votes"]=l["choices"]
            add(c,"late",l["paths"],c["anchors"]["late"])
        decisions.append(c)
    cluster=draw_bootstrap(data["cases"])
    grips=[]
    for r in fingers["rows"]:
        g=subset(r,"index physical case initial common frame code anchor picked ranked reason")
        g.update(subset(r["evidence"],"gap offset ratio"))
        g["trials"]={k:subset(t,"ok frames fallen final") for k,t in r["trials"].items()}
        grips.append(g)
    totals={}
    paired=[]
    for name in verify.OPTIONS:
        totals[name]={}
        for level in verify.LEVELS:
            r=policy["methods"][name][level]
            totals[name][level]=subset(r,"ok gain harm harm_clean delta interventions requested calls reads steps")
            if level=="free":totals[name][level]["interval"]=r["interval"]
            for a in r["picks"]:
                paired.append([name,level,a["key"],a["plan"],int(a["wanted"]),int(a["accepted"]),
                               a["calls"],a["extra"],a["tools"],a["win"],a["delta"]])
    def outcomes(dataset):
        return {k:[x["ok"],x["wins"],x["losses"]] for k,x in dataset["counts"]["modes"].items()}
    grip={k:subset(r,"n ok falls delay_s") for k,r in fingers["counts"]["methods"].items()}
    man=dict(schema=1,scope="LIBERO Spatial development only + controlled G1 finger task",input=digests,
             episodes=len(decisions),seed=policy["settings"]["seed"],bootstrap=len(cluster),
             grip=grip,menu=outcomes(data),delayed=outcomes(late),shuffles=policy["shuffles"],totals=totals)
    return decisions,branches,grips,paired,cluster,man


def payload():
    decisions,branches,grips,paired,cluster,man=collect()
    def lines(items):
        return ("\n".join(compact(x) for x in items)+"\n").encode()
    files={
       "check.py":(TEMPLATE/"check.py").read_bytes(),
       "README.md":(TEMPLATE/"README.md").read_bytes(),
       "decisions.jsonl":lines(decisions),"fingers.jsonl":lines(grips),
       "branches.csv":table(branches,"key stage branch clock start prefix steps ok trace".split()),
       "paired.csv":table(paired,"mode level key plan wanted accepted calls extra tools win delta".split()),
       "resample.csv":table(cluster,None)}
    ui=compact(dict(cases=decisions,branches=branches,grips=grips,totals=man["totals"])).replace("<","\\u003c")
    page=(TEMPLATE/"readout.html").read_text()
    verify.verify(page.count("{{ROWS}}")==page.count("{{LANGUAGE}}")==1,"missing workbook slot")
    # The standalone viewer translates display text only. Inputs, policy IDs,
    # hashes, command-line verification and CSV exports share the same data.
    language="\n".join((HERE/"static"/name).read_text() for name in ("i18n.js","proofEn.js"))
    verify.verify("</script" not in language.lower(),"unexpected closing script tag")
    files["analysis.html"]=page.replace("{{LANGUAGE}}",language).replace("{{ROWS}}",ui).encode()
    man["sha256"]={k:verify.sha(v) for k,v in files.items()}
    files["manifest.json"]=compact(man).encode()
    for name,item in files.items():
        if re.search(rb"/home/|/data-store/|Bearer\s+|(?<![a-z])sk-[A-Za-z0-9_-]{19,}",item):
            raise ValueError("private data in "+name)
    return files


def build():
    OUT.mkdir(exist_ok=True,parents=True)
    files=payload()
    with tempfile.TemporaryDirectory(prefix="evidence-",dir=OUT) as tmp:
        temp=Path(tmp)
        for k,blob in files.items():(temp/k).write_bytes(blob)
        verify.check(temp,quiet=True)
        packed=temp/KIT.name
        with zipfile.ZipFile(packed,"w") as z:
            for name,item in sorted(files.items()):
                entry=zipfile.ZipInfo(name,date_time=(2026,12,22,0,0,0))
                entry.external_attr=0o600<<16
                z.writestr(entry,item,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
        with zipfile.ZipFile(packed) as z:
            verify.verify(z.testzip() is None and set(z.namelist())==set(files),"zip verification")
        packed.replace(KIT)
        (temp/"analysis.html").replace(PAGE)
        for target in (PAGE,KIT):
            digest=verify.sha(target.read_bytes())
            checksum=temp/"hash"
            checksum.write_text(digest+"  "+target.name+"\n")
            checksum.replace(target.with_suffix(target.suffix+".sha256"))
            print(target.name,target.stat().st_size,digest)


if __name__=="__main__":
    build()
