"""Fast read-only integrity check. No inference, downloads, or remote requests."""
from __future__ import annotations
import argparse
import gzip
import hashlib
import json
import os
import sys
from pathlib import Path
from urllib.request import build_opener, ProxyHandler

from paths.legacy import matches_source

from .common import ASSETS, DEPS, POLICIES, ROOT, HERE
from .evaluate import audit_files, compare, digest


def read(p):return json.loads(p.read_text())


def require(flag,description):
    if not flag:raise RuntimeError(description)


def assets(*, zh=False):
    from .server import load, packs, cart_pack, hall_packs, kitchen_pack, relay_pack
    from .plans import registry, frozen
    from .practice import LESSONS
    from .paired import SETS
    from .predict import model
    load()
    for name,entry in packs.items():
        path=ASSETS/"packs"/(name+".bin.gz")
        sha=hashlib.sha256(gzip.decompress(path.read_bytes())).hexdigest()
        require(sha.startswith(entry["sha"]),f"stale scene {name}, run ./studio bake")
        require(model(name) is not None,f"predictor missing for {name}")
        require((ASSETS/f"thumbs/{name}.webp").is_file(),f"thumbnail missing for {name}")
    addon={"relay":relay_pack,"cart":cart_pack,"kitchen":kitchen_pack,**hall_packs}
    require(set(addon)=={"relay","cart","kitchen","hall-go2","hall-g1"} and all(addon.values()),"navigation or delivery geometry missing")
    for name,entry in addon.items():
        code=hashlib.sha256(gzip.decompress((ASSETS/name/(name+".bin.gz")).read_bytes())).hexdigest()
        require(code.startswith(entry["sha"]),f"stale scene {name}")
    for path in ["build/three.core.js","build/three.module.js","examples/jsm/controls/OrbitControls.js",
                 "examples/jsm/geometries/RoundedBoxGeometry.js","examples/jsm/utils/BufferGeometryUtils.js"]:
        require((ROOT/"vendor/three"/path).is_file(),"missing JS "+path)
    data=registry()
    valid=sum(v["valid"] for v in data["runs"])
    require(all(frozen(k)["source"]=="flash" for k in [*packs,"fork"]),"Flash choices missing or inconsistent")
    extra=("fingers","fixcup","upright")
    require(all((ASSETS/f"thumbs/{k}.webp").is_file() for k in extra),"G1 exercise thumbnails missing")
    if zh:
        return f"{len(packs)} 个基础场景，{len(addon)} 个扩展物理场景，{len(LESSONS)+len(extra)} 组练习，{len(SETS)} 组同屏对照，{valid} 条有效 Flash 记录"
    return f"{len(packs)} base scenes, {len(addon)} additional physics scenes, {len(LESSONS)+len(extra)} practice sets, {len(SETS)} comparisons, {valid} valid Flash records"


def evidence(*, zh=False):
    reports=read(ASSETS/"review.json")
    for file,key in [("runs.json","review.json"),("transfer-pairs.json","transfer.json"),("stroke-pairs.json","strokes.json")]:
        require(digest(ASSETS/file)==read(ASSETS/key)["records_sha"],"report mismatch "+key)
    require(audit_files()==reports["sha"],"controller or predictor differs from the release report")
    require(compare(read(ASSETS/"runs.json"))==reports["summary"],"stored summary differs from runs")
    insights=read(ASSETS/"cup-choices.json")
    require(digest(POLICIES/"cup-advice-v1.json")==insights["source"],"stale cup decision index")
    require(digest(HERE/"cup_infer.py")==insights["controller"],"stale cup inference source")
    for stem,sha in read(ASSETS/"transfer.json")["hashes"].items():
        require(digest(HERE/(stem+".py"))==sha,"transfer sources differ from report")
    from .stroke_study import code
    strokes=read(ASSETS/"strokes.json")
    require(strokes["code"]==code(),"stroke sources differ from report")
    pairs=read(ASSETS/"transfer.json")["pairs"]
    if zh:
        return f"{reports['count']} 个常规评测回合，{pairs} 个导航分叉点，{strokes['n']} 个行程决策点，{insights['n']} 个杯位决策"
    return f"{reports['count']} evaluation episodes, {pairs} navigation forks, {strokes['n']} travel decisions, {insights['n']} cup decisions"


def collaboration(*, zh=False):
    from . import relay_study, finger_report
    team=read(ASSETS/"relay-study.json")
    require(team["source"]==relay_study.stamp() and team["counts"]==relay_study.summary(team["rows"])
            and team["threshold"]==relay_study.checkpoint()["source"]["threshold"],"relay experiment mismatch")
    finger=finger_report.verify()
    if zh:
        return f"{len(team['rows'])} 局双机过闸，{len(finger['rows'])} 次 G1 夹取判断，{finger['calls']} 次本地推理"
    return f"{len(team['rows'])} two-robot crossings, {len(finger['rows'])} G1 grasp decisions, {finger['calls']} local inferences"


def workbook(*, zh=False):
    from zipfile import ZipFile
    from .auditkit import KIT, PAGE, load as inputs
    if not KIT.exists() and not PAGE.exists():
        return "可运行 ./studio evidence 生成" if zh else "Run ./studio evidence to create the workbook"
    for name in (KIT,PAGE):
        require(digest(name)==name.with_suffix(name.suffix+".sha256").read_text().split()[0],"workbook hash mismatch")
    with ZipFile(KIT) as z:
        manifest=json.loads(z.read("manifest.json"))
        require(manifest["input"]==inputs()[-1],"inputs changed, run ./studio evidence")
        require(z.read("analysis.html")==PAGE.read_bytes(),"stale offline worksheet")
        for name,sha in manifest["sha256"].items():
            require(hashlib.sha256(z.read(name)).hexdigest()==sha,"evidence member changed "+name)
        require(z.read("check.py")== (HERE/"proof/check.py").read_bytes(),"checker version changed")
    if zh:
        return "72 局抓取，143 种预算配置，60 次 G1 夹杯判断"
    return "72 grasp episodes, 143 budget configurations, 60 G1 cup decisions"


def concert(*, zh=False):
    from . import recital_study
    played=read(ASSETS/"recital-study.json")
    require(played["source"]==recital_study.stamp() and played["counts"]==recital_study.summarize(played["rows"]),
            "extended piano study is stale")
    notes=next(r["onsets"] for r in played["rows"] if r["task"]=="spectrum" and r["mode"]=="flash")
    require(sorted(n for f,n in notes)==list(range(40,89)),"different spectrum")
    if zh:
        return f"{len(played['rows'])} 次演奏，{len(notes)} 个连续音高"
    return f"{len(played['rows'])} performances, {len(notes)} consecutive pitches"


def navigation(*, zh=False):
    from . import hall_study,cart_study,kitchen_study,restore_study
    fix=read(restore_study.DEST)
    require(fix["source"]==restore_study.stamp() and fix["counts"]==restore_study.summarize(fix["rows"])
            and {r["seed"] for r in fix["rows"]}==set(restore_study.SEEDS),"exit inspection results differ")
    from . import righting_study
    turn=read(righting_study.DEST)
    require(turn["source"]==righting_study.stamp() and turn["counts"]==righting_study.summary(turn["rows"],fix["rows"]),
            "righting results differ")
    kitchen=read(ASSETS/"kitchen-study.json")
    require(kitchen["source"]==kitchen_study.stamp() and kitchen["counts"]==kitchen_study.summarize(kitchen["rows"]),"kitchen results differ")
    cart=read(ASSETS/"cart-study.json")
    hall=read(ASSETS/"hall-study.json")
    require(cart["source"]==cart_study.stamp() and cart["counts"]==cart_study.summary(cart["rows"]),"cart results differ")
    require(hall["source"]==hall_study.stamp() and hall["counts"]==hall_study.summarize(hall["rows"]),"warehouse results differ")
    if zh:
        return f"{len(cart['rows'])} 次人形推车，{len(hall['rows'])} 次室内导航，{len(kitchen['rows'])} 次人形家务，{len(fix['rows'])} 条离场分支，{len(turn['rows'])} 条扶杯分支"
    return f"{len(cart['rows'])} cart runs, {len(hall['rows'])} indoor routes, {len(kitchen['rows'])} household runs, {len(fix['rows'])} exit branches, {len(turn['rows'])} cup recovery branches"


def branches(*, zh=False):
    from . import decisions,dev_report,grasp_policy,grasp_assess,late_report
    from libero_lab import budget
    root=ASSETS/"development"
    raw=read(root/"index.json")
    stats=raw["counts"]
    require(not raw["preview"] and stats==dev_report.aggregate(raw["cases"]),"development table out of date")
    require(matches_source(dev_report.__file__,raw["report"]) and raw["clips"]==digest(Path(decisions.__file__)),
            "grasp scripts or drill format changed")
    require(matches_source(HERE/"development.py",raw["source"]),"grasp experiment source changed")
    policies=read(root/"policies.json")
    require(policies["evidence"]==digest(root/"index.json"),"ledger mismatch")
    for m in (grasp_policy,grasp_assess,budget):
        p=Path(m.__file__)
        require(matches_source(p,policies["source"][p.name]),"stale ledger "+p.name)
    deferred=[]
    if (root/"late.json").is_file():
        late=read(root/"late.json")
        require(not late["preview"] and late["base"]==policies["evidence"] and
                matches_source(late_report.__file__,late["report"]),"stale late decisions")
        require(late["counts"]==late_report.summarize(late["ledger"]),"late table mismatch")
        deferred=late["cases"]
    for row in raw["cases"]+deferred:
        d=root/row["key"]
        for k,v in row["paths"].items():
            require(digest(d/(k+".json"))==v["compact"] and digest(d/(k+".mp4"))==v["video"],
                    "development file mismatch "+row["key"]+"/"+k)
        for stage,cue in row.get("cues",{}).items():
            require(digest(d/("cue-"+stage+".mp4"))==cue["sha"],"prompt mismatch "+row["key"]+"/"+stage)
    if zh:
        return f"{stats['n']} 个开发回合，{stats['compared']} 道可选题，{len(deferred)} 次晚复查，{len(policies['methods'])} 组预算回放"
    return f"{stats['n']} development episodes, {stats['compared']} interactive choices, {len(deferred)} delayed checks, {len(policies['methods'])} budget replays"


def model_comparison(*, zh=False):
    from .model_demo import FOLDER,FEATURED,WEIGHTS,matched,EXTRA,PROMPTS
    path=FOLDER/"index.json"
    if not path.is_file():
        return "未安装可选模型演示，仍可使用原任务库" if zh else "Optional examples absent, regular tasks available"
    meta=read(path)
    records=meta["cases"]
    require(len(records)==108 and tuple(meta["featured"])==FEATURED,"model cases")
    require(digest(EXTRA)==meta["rua"]["sources"]["finger"] and PROMPTS.is_file(),"missing vote records")
    for key,weight in WEIGHTS.items():
        require(digest(weight)==meta["models"][key],"stale predictor "+key)
        require(digest(FOLDER/"predictors"/(key+".bin.gz"))==meta["weights"][key]["sha"],"browser predictor "+key)
    for key,c in records.items():
        require(digest(FOLDER/(key+".bin.gz"))==c["sha"],"model recording "+key)
    for kind,group in meta["paired"].items():
        rows=[v for key,v in records.items() if key.startswith(kind+"-")]
        for name,v in group.items():require(v==matched(rows,name),"paired model counts "+name)
    expected=(FOLDER/"EasyEmbodied-Lab.sha256").read_text().split()[0]
    require(digest(FOLDER/"EasyEmbodied-Lab.html")==expected,"invalid offline model file")
    count=sum(len(row["paths"]) for row in records.values())
    if zh:
        return f"{len(records)} 个决定，{count} 条物理分支，{len(FEATURED)} 个离线样例"
    return f"{len(records)} decisions, {count} physics branches, {len(FEATURED)} offline examples"


def media(*, zh=False):
    from .server import FORK
    entries=read(FORK/"index.json")
    for row in entries:
        for mark in row["variants"]:
            base=FORK/str(row["seed"])
            require((base/(mark+".mp4")).is_file() and (base/(mark+".json")).is_file(),f"missing track {row['seed']} / {mark}")
    files=[]
    for stem in ("highlights","arm","home","go2","g1","piano","fork","stance","transfer",
                 "extended","pallet","store","search","supper","octaves","encore","relay","upright","fingers","fixcup"):
        if stem not in ("highlights","extended"):
            require((ASSETS/f"thumbs/{stem}.webp").read_bytes()[8:12]==b"WEBP",f"missing poster {stem}")
        name=ROOT/f"showcase/{stem}.mp4"
        with name.open("rb") as f:require(b"ftyp" in f.read(50),"invalid MP4 "+stem)
        files.append(stem)
    folder=ROOT/"offline"
    for edition in ("replay","challenge"):
        expected=(folder/f"{edition}.sha256").read_text().split()[0]
        require(digest(folder/f"Embodied-{edition}.html")==expected,"invalid portable HTML "+edition)
    if zh:
        return f"{len(entries)} 个抓取初态，{len(files)} 段视频，离线回放与十关试玩"
    return f"{len(entries)} grasp starts, {len(files)} task films, offline replays and ten challenges"


def live():
    from .paired import SETS
    from .service_check import health
    port=int(os.environ.get("STUDIO_PORT","7861"))
    health(port)
    http=build_opener(ProxyHandler({}))
    root="http://127.0.0.1:"+str(port)
    with http.open(root+"/api/index",timeout=4) as r:index=json.load(r)
    require(not (set(SETS)-set(index.get("pair",{}))) and index.get("practice"),"stale service, run ./studio restart")
    require(index.get("challenge") and index.get("saves") and index.get("reel") and index.get("restore_study") and index.get("upright_study"),
            "missing Studio features or exit studies")
    require(index.get("relay_study") and index.get("finger_study") and index.get("relay") and
            index.get("recital_study") and index.get("kitchen_study") and index.get("development") and index.get("hall_study") and index.get("cart_study") and
            bool(index.get("late"))==(ASSETS/"development/late.json").is_file(),"stale features, run ./studio restart")
    return root+"/"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="also require the running Studio service")
    parser.add_argument("--lang", choices=("en", "zh"), default=os.environ.get("EMBODIED_LANG", "en"),
                        help="language for summaries, English by default")
    args = parser.parse_args()
    from .server import has_handroom
    from .advisor import available
    from .vla import available as can_replan

    zh = args.lang == "zh"

    def tr(en, cn):
        return cn if zh else en

    print(f"Python {sys.version.split()[0]}    {ROOT}")
    jobs = [
        ("Physics and models", "物理与模型", assets),
        ("Evidence", "实验记录", evidence),
        ("Mobility", "移动任务", navigation),
        ("Coordination and grasping", "双机与夹持", collaboration),
        ("Piano", "移手演奏", concert),
        ("Grasp forks", "抓取分叉", branches),
        ("Workbook", "复核包", workbook),
        ("Replays", "回放文件", media),
        ("Model comparison", "模型联动", model_comparison),
    ]
    if args.live:
        jobs.append(("Local Studio", "本机服务", live))
    fail = False
    for en, cn, fn in jobs:
        try:
            result = fn() if fn is live else fn(zh=zh)
            print("[OK]", tr(en, cn), "·", result)
        except Exception as error:
            print(tr("[Error]", "[错误]"), tr(en, cn), "·", type(error).__name__, str(error)[:220])
            fail = True

    manual = has_handroom()
    flag = tr("[Optional]", "[可选]")
    print(flag, tr("LIBERO manual control", "LIBERO 手控"),
          tr("available", "可用") if manual else
          tr("requires the separate MuJoCo 3.2.3 runtime", "需要独立的 MuJoCo 3.2.3 环境"))
    print(flag, tr("Live Fast-RUA", "Fast-RUA 现场询问"),
          tr("available if GPU memory permits", "可请求，具体看当时空闲显存") if available() else
          tr("disabled, recorded decisions available", "未启用，离线决策仍可用"))
    print(flag, tr("Live π₀.₅-JEPA replanning", "π₀.₅-JEPA 即时重规划"),
          tr("available", "可请求") if manual and can_replan() else
          tr("disabled, recorded examples available", "未启用，实录仍可用"))
    if fail:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
