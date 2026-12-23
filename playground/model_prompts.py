"""Reconstruct the exact text behind the archived pre-action Fast-RUA ballots.

Optional maintainer tool. Uses only the local processor, never loads a network
or starts inference. Include the resulting compact dictionary in the CPU pack.
"""
import gzip
from hashlib import sha256
import json
import os

from paths import DATA

FOLDER=DATA/"playground/showcase/models"
OUTPUT=DATA/"playground/policies/paired-prompts.json"


def build():
    from transformers import AutoProcessor
    from . import finger_infer,cup_infer
    processor=AutoProcessor.from_pretrained(DATA/"models/rua",local_files_only=True,trust_remote_code=False)
    words={}
    count=0
    manifest=json.loads((FOLDER/"index.json").read_text())
    for key,meta in manifest["cases"].items():
        raw=(FOLDER/(key+".bin.gz")).read_bytes()
        if sha256(raw).hexdigest()!=meta["sha"]:raise ValueError("case mismatch")
        item=json.loads(gzip.decompress(raw))
        data=item["evidence"]
        for tag in ("without","with"):
            for i,order in enumerate(("normal","reverse")):
                if item["hand"]:
                    prompt,actions=finger_infer.request(processor,data,tag=="without",order)
                    digest=finger_infer.fingerprint([prompt,data["views"]])
                else:
                    prompt,actions=cup_infer.text_for(processor,data,"jepa" if tag=="with" else "blind",bool(i))
                    digest=sha256(prompt.encode()).hexdigest()
                ballot=item["ballots"][tag][i]
                if ballot["prompt"]!=digest or list(actions)!=ballot["order"]:
                    raise ValueError(f"prompt mismatch in {key}/{tag}/{order}")
                words[digest]=prompt
                count+=1
    if count!=432:raise ValueError("incomplete prompt set")
    tmp=OUTPUT.with_name("."+OUTPUT.name+"."+str(os.getpid()))
    tmp.write_text(json.dumps(dict(schema=1,entries=words),ensure_ascii=False,separators=(",",":")))
    tmp.replace(OUTPUT)
    print(count,"validated prompts,",len(words),"distinct hashes",OUTPUT)


if __name__=="__main__":
    build()
