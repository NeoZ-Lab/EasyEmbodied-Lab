"""Regression tests for the fork ledger, masked drills and passive detector."""
import dataclasses
from pathlib import Path

import pytest

from libero_lab import budget
from paths.legacy import matches_source
from playground import dev_assets as files, decisions, grasp_assess as replay, grasp_policy as policy, late_policy, late_report
from playground.dev_report import digest,read


@pytest.fixture(scope="module")
def study():
    if not files.PUBLIC.is_file():pytest.skip("development media not installed")
    cases=read(files.PUBLIC)["cases"]
    table,ids=replay.gather(files.DEV,cases)
    folds=policy.crossfit(table)
    return cases,table,ids,folds


def test_outcomes_from_target_task_cannot_change_decisions(study):
    cases,table,_,folds=study
    for task in (3,5,8):
        changed={key:(dataclasses.replace(r,outcomes={name:1-v for name,v in r.outcomes.items()})
                    if r.task==task else r) for key,r in table.items()}
        rerun=policy.crossfit(changed)
        for r in cases:
            if r["task"]==task:
                key=r["key"]
                assert rerun[key]==folds[key]
                assert all(set(v["sources"])=={3,5,8}-{task} for v in folds[key].values())


def test_observation_masks(study):
    cases,table,_,folds=study
    row=next(r for r in cases if r["available"])
    sample=table[row["key"]]
    reverse=dataclasses.replace(sample.after,margins=(.2,.3,.4,.5))
    assert reverse.features("state")==sample.after.features("state")
    assert reverse.features("jepa")==sample.after.features("jepa")
    assert reverse.features("fusion")!=sample.after.features("fusion")
    assert sample.before.features("fusion")==sample.before.features("jepa")
    before_only=policy.crossfit({k:dataclasses.replace(r,after=None) if r.task==sample.task else r for k,r in table.items()})
    for name,item in folds[row["key"]].items():
        candidate=before_only[row["key"]][name]
        assert candidate["gate"]==item["gate"] and candidate["take"]==item["take"]
        assert candidate["post"] is None and item["post"] in sample.after.legal()


def test_all_call_budgets_are_replayable(study):
    cases,table,ids,folds=study
    asset=read(files.DEV/"policies.json")
    sources=list(map(Path,(replay.__file__,policy.__file__,budget.__file__)))
    assert set(asset["source"])=={p.name for p in sources}
    assert all(matches_source(p,asset["source"][p.name]) for p in sources)
    assert asset["evidence"]==digest(files.PUBLIC) and asset["folds"]==folds
    assert asset["aliases"]==replay.group_report(cases,table,ids,folds)
    total=len(cases)
    base=sum(r["paths"]["C"]["success"] for r in cases)
    assert total==asset["n"]
    for method in replay.METHODS:
        assert sum(asset["shuffles"][method].values())==128
        for key,result in asset["methods"][method].items():
            rate=None if key=="free" else int(key.rstrip("+"))
            all_reads=key.endswith("+")
            recalculated=replay.simulate(cases,folds,method,rate,all_reads)
            assert recalculated=={k:v for k,v in result.items() if k!="interval"}
            assert result["gain"]-result["harm"]==result["delta"]==result["ok"]-base
            if rate is not None:
                assert result["calls"]+all_reads*result["reads"]<=total*rate//100
                assert result["interventions"]<=total*rate//100
                if rate==0:assert all(x["plan"]=="C" for x in result["picks"])
            for r,decision in zip(cases,result["picks"]):
                assert r["key"]==decision["key"]
                assert r["paths"][decision["plan"]]["success"]==decision["win"]
                assert 0<=decision["tools"]<=40


def test_only_the_elapsed_interval_is_shown(study):
    assert digest(decisions.__file__)==read(files.PUBLIC)["clips"]
    for r in study[0]:
        if not r["available"]:
            assert not r.get("cues")
            continue
        shown=r["cues"]
        for stage in decisions.STAGES:
            card=shown[stage]
            assert set(card)=={"start","frame","traces","sha"}
            assert card["frame"]==r[stage]
            assert card["sha"]==digest(files.DEV/r["key"]/("cue-"+stage+".mp4"))
            assert [s["t"] for s in card["traces"]]==list(range(card["start"],r[stage]+1))
            assert all(set(s)=={"t","gap","z"} for s in card["traces"])


def stream(last=35,before=10.,delta=10.,close=True,end=77.,opening=10):
    for i in range(last+1):
        gap=before if i<5 else before+delta if i<25 else end
        cmd=-1. if i>35-opening or (not close and i==1) else 1.
        yield late_policy.Gripper(i,gap,cmd)


def test_passive_detector_timing_and_boundaries():
    detect=late_policy.detect
    assert detect(stream())==dict(loss=5,at=35,trigger=True,opened=True,gap=77.,reason="still_open")
    assert detect(stream(last=34))["reason"]=="ended"
    assert detect(stream(before=15.))["reason"]=="no_loss"
    assert detect(stream(delta=9.99))["reason"]=="no_loss"
    assert detect(stream(close=False))["reason"]=="no_loss"
    assert not detect(stream(end=67.))["trigger"]
    assert not detect(stream(opening=9))["trigger"]
    assert detect(stream(last=99))==detect(stream())
    with pytest.raises(ValueError):detect([late_policy.Gripper(1,0.,0.)])


def test_abstentions_included_and_reversed_menu_consensus():
    assert all(s["path"]=="C" for s in late_report.select({"C":{}},{}).values())
    pool={t:{} for t in ("C",*late_policy.TOOLS)}
    votes=dict(normal=dict(choice="inspect"),reverse=dict(choice="retry_grasp"))
    out=late_report.select(pool,votes)
    assert out["normal"]["path"]=="inspect" and out["reverse"]["path"]=="back"
    assert out["consensus"]==dict(path="C",fallback=True)
    votes["normal"]["choice"]="retry_grasp"
    assert late_report.select(pool,votes)["consensus"]==dict(path="back",fallback=False)


def test_published_delayed_triggers_media_and_same_prefix(study):
    if not files.LATE.is_file():pytest.skip("no delayed experiment installed")
    data=read(files.LATE)
    assert data["base"]==digest(files.PUBLIC) and matches_source(late_report.__file__,data["report"])
    assert data["plan"]==late_policy.PROTOCOL and data["counts"]==late_report.summarize(data["ledger"])
    assert not data["preview"] and data["counts"]["n"]==72
    assert len(data["cases"])==data["counts"]["compared"]==data["counts"]["votes"]//2
    for orig,row in zip(study[0],data["ledger"],strict=True):
        assert row["source"]==orig["key"]
        assert row["outcomes"]["C"]==orig["paths"]["C"]["success"]
        trace=read(files.DEV/row["source"]/"C.json")["rows"]
        check=late_policy.measure(trace)
        assert check==row["check"]
        if not check["trigger"]:
            assert row["key"] is None and set(row["tracks"].values())=={"C"}
            continue
        record=files.lookup(row["key"])
        assert record["source"]==row["source"]
        assert record["paths"]["C"]==orig["paths"]["C"]
        assert record["selections"]==late_report.select(record["paths"],record["choices"])
        at=check["at"]
        for name,meta in record["paths"].items():
            folder=files.DEV/row["key"]
            assert digest(folder/(name+".mp4"))==meta["video"] and digest(folder/(name+".json"))==meta["compact"]
            path=read(folder/(name+".json"))["rows"]
            assert path[:at+1]==trace[:at+1] and path[-1]["success"]==meta["success"]
        for k,track in row["tracks"].items():
            assert record["paths"][track]["success"]==row["outcomes"][k]
    for key in ["l00","l71/","../l01",0,"l01.json"]:
        with pytest.raises(ValueError):files.lookup(key)
