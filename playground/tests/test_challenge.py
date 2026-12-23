"""Validate the distributed, offline choice file without private generation caches."""
import base64
import gzip
import hashlib
import json

from fastapi.testclient import TestClient

from playground.challenge import CASES, OUTPUT, fork, generate
from playground.server import app


def extract(doc,key):
    return json.loads(doc.split('id="'+key+'">',1)[1].split("</script>",1)[0])


def load(assets,key):
    return json.loads(gzip.decompress(base64.b64decode(assets[key],validate=True)))


def test_choice_file_is_local_and_served_verbatim():
    raw=OUTPUT.read_bytes()
    assert hashlib.sha256(raw).hexdigest()==(OUTPUT.parent/"challenge.sha256").read_text().split()[0]
    assert b"connect-src 'none'" in raw
    assert b"{{DATA}}" not in raw
    with TestClient(app,base_url="http://127.0.0.1:7861") as client:
        assert client.get("/api/index").json()["challenge"]
        r=client.get("/download/challenge")
        assert "attachment" in r.headers["content-disposition"] and r.content==raw
        r=client.get("/download/challenge",headers={"Range":"bytes=44-439"})
        assert r.status_code==206 and r.content==raw[44:440]
        assert client.get("/download/challenge.sha256").status_code==404


def test_choice_paths_are_contiguous_and_score_the_terminal_frame():
    page=OUTPUT.read_text()
    menu=extract(page,"settings")
    assets=extract(page,"assets")
    assert list(menu)==[r[0] for r in CASES] and len(menu)==10
    assert {item["scene"] for item in menu.values()}=={"arm","go2","g1","fork","piano","home"}
    n=0
    for key in menu:
        payload=load(assets,key)
        pivot=payload["q"]["frame"]
        paths=payload["paths"]
        assert any(p["ok"] for p in paths.values())
        n+=len(paths)
        if key=="handoff":
            assert payload==fork()
            for k in paths:assert b"ftyp" in base64.b64decode(assets[k+"/video"])[:40]
            continue
        assert (payload["info"].get("geometry") or payload["info"]["id"])+"/pack" in assets
        prefix=payload["history"]
        assert [s["f"] for s in prefix]==list(range(max(0,pivot-100),pivot+1))
        assert not any(s["result"] for s in prefix)
        for path in paths.values():
            tail=path["tail"]
            assert [s["f"] for s in tail]==list(range(pivot+1,path["end"]+1))
            assert tail[-1]["result"] and not any(s["result"] for s in tail[:-1])
            assert (tail[-1]["result"]=="success")==path["ok"]
    assert n==27


def test_reintegrated_choice_matches_stored_trajectory():
    stored=load(extract(OUTPUT.read_text(),"assets"),"switch")
    current=generate(next(c for c in CASES if c[0]=="switch"))
    assert stored["state"]==current["state"]
    assert stored["history"][-1]["pose"]==current["history"][-1]["pose"]
    for k,branch in current["paths"].items():
        expected=stored["paths"][k]
        assert [s["pose"] for s in branch["tail"]]==[s["pose"] for s in expected["tail"]]
        assert expected["ok"]==branch["ok"]
