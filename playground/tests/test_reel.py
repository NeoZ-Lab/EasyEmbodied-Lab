"""Generic viewer shell. Frame compression and insertion occur in the browser."""
import base64
import gzip
import json
import pytest
from fastapi.testclient import TestClient
from playground.server import app
from playground.portable import MARKER,SCENES
from playground.common import ASSETS


@pytest.fixture(scope="module")
def client():
    with TestClient(app,base_url="http://127.0.0.1:7861") as c:yield c


@pytest.mark.parametrize("mesh",SCENES)
def test_single_model_shell(client,mesh):
    meta=client.get("/api/index").json()
    info=meta["packs"].get(mesh) or meta["halls"].get(mesh) or meta[mesh]
    r=client.get("/api/reel/"+mesh,params={"sha":info["sha"]})
    assert r.status_code==200 and r.headers["content-type"].startswith("text/plain")
    body=r.text
    assert body.count(MARKER)==1 and "connect-src 'none'" in body
    bundle=json.loads(body.split('id="assets">',1)[1].split("</script>",1)[0])
    assert bundle["mine"]==MARKER and [k for k in bundle if k.endswith("/pack")]==[mesh+"/pack"]
    info=json.loads(body.split('id="settings">',1)[1].split("</script>",1)[0])
    assert info["mine"]["scene"]==SCENES[mesh]
    path=ASSETS/("packs" if mesh in meta["packs"] else mesh)/(mesh+".bin.gz")
    assert gzip.decompress(base64.b64decode(bundle[mesh+"/pack"]))==gzip.decompress(path.read_bytes())
    assert "sessionStorage" not in body and "embodied.checkpoints" not in body


def test_reject_unknown_or_stale_mesh(client):
    assert client.get("/api/reel/unknown?sha=x").status_code==404
    assert client.get("/api/reel/g1?sha=stale").status_code==409
