"""Small broker for explicit on-demand camera decisions at a paused tick."""
from __future__ import annotations
import asyncio
import contextlib
import json
import logging
import os
import shutil
import time
from pathlib import Path

from paths import DATA, CODE
from .cup_policy import ACTIONS, key

PYTHON=DATA/"inference-venv/bin/python"
LOG=logging.getLogger("uvicorn.error")


def available():
    return (os.environ.get("STUDIO_RUA","1")=="1" and PYTHON.is_file()
            and (DATA/"models/rua/model.safetensors").is_file()
            and bool(shutil.which("nvidia-smi")))


def choose_device(report):
    devices=[]
    for line in report.strip().splitlines():
        try:
            idx,free,busy=[int(v.strip()) for v in line.split(",")]
        except ValueError:continue
        if idx>=0 and free>=20480:devices.append((busy//10,-free,idx))
    return min(devices)[-1] if devices else None


async def finish(child):
    if child.returncode is not None:return
    with contextlib.suppress(ProcessLookupError):child.terminate()
    try:await asyncio.wait_for(child.wait(),timeout=2.5)
    except asyncio.TimeoutError:
        with contextlib.suppress(ProcessLookupError):child.kill()
        await child.wait()


async def device():
    proc=await asyncio.create_subprocess_exec("nvidia-smi",
             "--query-gpu=index,memory.free,utilization.gpu","--format=csv,noheader,nounits",
             stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL)
    try:
        out,_=await asyncio.wait_for(proc.communicate(),timeout=6)
        return choose_device(out.decode()) if proc.returncode==0 else None
    finally:await finish(proc)


def data_env(gpu):
    env={k:os.environ[k] for k in ("LANG","LC_ALL","HOME","USER","PATH","LD_LIBRARY_PATH") if k in os.environ}
    env.update(EMBODIED_DATA=str(DATA),TMPDIR=str(DATA/"tmp"),XDG_CACHE_HOME=str(DATA/"cache"),
               XDG_CONFIG_HOME=str(DATA/"config"),TORCH_HOME=str(DATA/"cache/torch"),
               HF_HOME=str(DATA/"cache/hf"),CUDA_CACHE_PATH=str(DATA/"cache/cuda"),
               TRITON_CACHE_DIR=str(DATA/"cache/triton"),TORCHINDUCTOR_CACHE_DIR=str(DATA/"cache/inductor"),
               HF_HUB_OFFLINE="1",HF_HUB_DISABLE_TELEMETRY="1",HF_HUB_DISABLE_PROGRESS_BARS="1",
               TOKENIZERS_PARALLELISM="false",TRANSFORMERS_VERBOSITY="error",PYTHONNOUSERSITE="1",
               OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",OMP_NUM_THREADS="1",
               CUDA_VISIBLE_DEVICES=str(int(gpu)))
    return env


async def run(evidence,*,fingers=False):
    # Multi-user host: at most one live inquiry across both server processes.
    import fcntl
    if not available():return dict(status="unavailable")
    started=time.monotonic()
    with (DATA/"playground/logs/inquiry.lock").open("a") as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return dict(status="busy")
        try:
            gpu=await device()
            if gpu is None:return dict(status="busy")
            worker=["playground.finger_infer","--live"] if fingers else ["playground.rua_worker"]
            proc=await asyncio.create_subprocess_exec(str(PYTHON),"-B","-u","-m",*worker,
                cwd=CODE,env=data_env(gpu),stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,limit=65536)
            try:
                raw=json.dumps(evidence,separators=(",",":"),allow_nan=False).encode()
                out,_=await asyncio.wait_for(proc.communicate(raw),timeout=105)
                if proc.returncode!=0 or not out:return dict(status="failed")
                result=json.loads(out.decode().strip().splitlines()[-1])
            finally:await finish(proc)
        except asyncio.TimeoutError:return dict(status="timeout")
        except Exception as exc:
            LOG.warning("Local inquiry stopped (%s)",type(exc).__name__)
            return dict(status="failed")
        if result.get("status")!="ok":
            LOG.info("Local inquiry %s %s",result.get("status"),result.get("cause",""))
            return dict(status=result.get("status","failed"))
        a,b=result.get("normal"),result.get("reverse")
        if fingers:
            from .finger_policy import CHOICES as choices,fingerprint
        else:choices,fingerprint=ACTIONS,key
        if (a not in choices or b not in choices or result.get("tool")!=(a if a==b else "fallback")
                or len(result.get("runs",[]))!=2 or result.get("digest")!=fingerprint(evidence)):
            return dict(status="invalid")
        result["ms"]=round(1000*(time.monotonic()-started))
        LOG.info("Completed Fast-RUA inquiry: %.1f s, %s MiB, %s",result["ms"]/1000,result["peak_mib"],result["tool"])
        return result
