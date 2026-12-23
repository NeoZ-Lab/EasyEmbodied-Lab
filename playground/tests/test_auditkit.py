"""Validate re-distribution without either inference interpreter or original recordings."""
import io
import subprocess
import sys
from zipfile import ZipFile
from fastapi.testclient import TestClient
import pytest

from playground import auditkit
from playground.proof import check
from playground.server import app

BASE="http://127.0.0.1:7861"


def test_separate_python_and_current_page(tmp_path):
    with TestClient(app,base_url=BASE,headers={"Origin":BASE}) as client:
        if not client.get("/api/index").json()["audit"]:
            pytest.skip("standalone archive not assembled")
        page=client.get("/evidence")
        reply=client.get("/download/evidence")
        assert page.status_code==reply.status_code==200 and reply.headers["content-type"]=="application/zip"
        assert reply.content==auditkit.KIT.read_bytes()
        with ZipFile(io.BytesIO(reply.content)) as z:
            assert page.content==z.read("analysis.html")
            assert set(z.namelist())=={"analysis.html","check.py","README.md","manifest.json","paired.csv",
                                       "decisions.jsonl","fingers.jsonl","branches.csv","resample.csv"}
            z.extractall(tmp_path)
    run=subprocess.run([sys.executable,"-I","-S","check.py","--policy","guard","--per100","10","--shuffle","87"],
                       cwd=tmp_path,check=True,capture_output=True,text=True)
    assert "4096 grouped samples" in run.stdout
    with (tmp_path/"paired.csv").open("ab") as fp:
        fp.write(b"0")
    with pytest.raises(ValueError,match="changed file paired.csv"):check.load(tmp_path)


def test_allocation_is_invariant_to_outcome_and_not_order():
    blobs=auditkit.payload()
    assert len(blobs["paired.csv"].splitlines())==10297
    if auditkit.PAGE.is_file():
        assert blobs["analysis.html"]==auditkit.PAGE.read_bytes()
    # The order of eligible offers matters, unlike successes and failures.
    import json
    cases=[json.loads(x) for x in blobs["decisions.jsonl"].splitlines()]
    for c in cases:
        c["offers"]={"P3":check.offer(c,"P3")}
        assert "end" not in c and "success" not in c and "trials" not in c
    plans=check.replay(cases,"P3",10)
    assert sum(a[2] for a in plans)==6
    assert plans!=list(reversed(check.replay(cases[::-1],"P3",10)))
    assert sum(a[2] for a in check.replay(cases,"P3",10,True))==1
    assert all(a[0]=="C" for a in check.replay(cases,"P3",0))
