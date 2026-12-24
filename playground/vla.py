"""Opt-in, short-lived pi0.5-JEPA in a separate, memory-bounded JAX process.

The websocket can only ask for the next policy step. Images, task, proprioception
and the actual action are exchanged on private transports with the two workers.
"""
from __future__ import annotations

import asyncio
import base64
from collections import deque
import contextlib
import fcntl
from hashlib import sha256
import logging
import os
import shutil
import socket
import time

import numpy as np

from paths import DATA, CODE
from .advisor import finish, PYTHON

NAME = "pi05-jepa"
LIMIT = 8192
HEADROOM = 20480
IDLE = 25
STRIDE = 5
LOG = logging.getLogger("uvicorn.error")


def available():
    return (os.environ.get("STUDIO_VLA","1")=="1" and PYTHON.is_file() and bool(shutil.which("nvidia-smi"))
            and (DATA/"models"/NAME/".verified").is_file()
            and (DATA/"models/paligemma_tokenizer.model").is_file()
            and (DATA/"deps/openpi-jepawam/src/openpi").is_dir())


def select(cards):
    eligible=[c for c in cards if c["free"]>=HEADROOM and c["free"]<=c["total"]]
    if not eligible:return None
    best=min(eligible,key=lambda c:(c["busy"]//10,-c["free"],c["index"]))
    return dict(best,limit=LIMIT)


def environment(card):
    from inference.client import env_for
    # Only pass system variables and known cache locations into the worker.
    full=env_for(card)
    allowed=("HOME","USER","LANG","LC_ALL","PATH","LD_LIBRARY_PATH","CUDA_HOME","CUDA_VISIBLE_DEVICES",
             "EMBODIED_DATA","PYTHONDONTWRITEBYTECODE","PYTHONPATH","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS",
             "OMP_NUM_THREADS","CUDA_CACHE_PATH","XDG_CONFIG_HOME","TMPDIR","HF_HOME","TORCH_HOME",
             "OPENPI_DATA_HOME","PYTHONNOUSERSITE","XDG_CACHE_HOME","TRITON_CACHE_DIR","TORCHINDUCTOR_CACHE_DIR",
             "JAX_COMPILATION_CACHE_DIR","JAX_PLATFORMS","XLA_PYTHON_CLIENT_MEM_FRACTION","TOKENIZERS_PARALLELISM",
             "TRANSFORMERS_OFFLINE","HF_HUB_OFFLINE")
    env={k:full[k] for k in allowed if k in full}
    env.update(XLA_PYTHON_CLIENT_PREALLOCATE="true",HF_HUB_DISABLE_TELEMETRY="1")
    return env


def inputs(context, seed, step, first):
    from libero_lab.control import sampling_key
    if context.get("type")!="policy_input" or context.get("f")!=step or context.get("done"):
        raise ValueError("stale observation")
    arrays={}
    for k in ("front","wrist"):
        raw=base64.b64decode(context[k],validate=True)
        arrays[k]=np.frombuffer(raw,dtype=np.uint8).reshape(256,256,3)
    state=np.asarray(context["state"],dtype=np.float32)
    if state.shape!=(8,) or not np.isfinite(state).all():raise ValueError("invalid proprioception")
    arrays["state"]=state
    # This is the sampling stream of the archived task. We accept handbacks at
    # any tick, including one which is off the archived five-step lattice.
    task=context.get("task",5)
    if type(task) is not int or task not in (3,5,8):raise ValueError("unsupported task")
    key=sampling_key(f"libero_spatial_t{task}/{seed}/42", step, 4 if first else 0)
    sig=sha256(b"".join(a.tobytes() for a in arrays.values())).hexdigest()
    return dict(prompt=context["prompt"],key=key,readout=True),arrays,sig


def unpack(block):
    a=np.asarray(block)
    if a.shape!=(10,7) or not np.isfinite(a).all():raise ValueError("bad policy action block")
    return np.clip(a[:STRIDE],-1.,1.).tolist()


def exchange(sock, request, arrays, timeout):
    from inference.wire import send, receive
    deadline=time.monotonic()+timeout
    if request is not None:send(sock,request,arrays,deadline=deadline)
    meta,result=receive(sock,deadline=deadline)
    if meta.get("status")!=("ready" if request is None else "ok"):
        raise RuntimeError("model worker rejected a request")
    return meta,result


class RollingPolicy:
    def __init__(self,seed):
        self.seed=seed
        self.proc=None
        self.sock=None
        self.lock=None
        self.queue=deque()
        self.reset_stats()

    def reset_stats(self):
        self.calls=0
        self.card=None
        self.peak=0
        self.details=None
        self.started=None

    @property
    def active(self):return self.proc is not None

    async def launch(self):
        if not available():return "unavailable"
        self.started=time.monotonic()
        self.lock=(DATA/"playground/logs/inquiry.lock").open("a")
        try:fcntl.flock(self.lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return "busy"
        from inference.client import verify, inventory
        await asyncio.to_thread(verify,NAME)
        self.card=select(await asyncio.to_thread(inventory))
        if self.card is None:return "busy"
        self.sock, peer=socket.socketpair()
        with peer:
            self.proc=await asyncio.create_subprocess_exec(
                str(PYTHON),"-B","-u","-m","inference.service",str(peer.fileno()),NAME,str(LIMIT),
                pass_fds=(peer.fileno(),),env=environment(self.card),cwd=CODE,stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.DEVNULL,stderr=None)
        meta,_=await asyncio.to_thread(exchange,self.sock,None,None,120)
        self.load_s=meta["load_s"]
        return "ok"

    async def sample(self,context,step):
        if self.queue:raise ValueError("pending actions")
        if self.proc is None:
            status=await self.launch()
            if status!="ok":return status
        query,arrays,digest=inputs(context,self.seed,step,self.calls==0)
        meta,result=await asyncio.to_thread(exchange,self.sock,query,arrays,100 if not self.calls else 25)
        actions=unpack(result["actions"])
        self.peak=max(self.peak,meta["peak_mib"])
        self.calls+=1
        self.details=dict(model=NAME,key=query["key"],digest=digest,sampled=step,calls=self.calls,
                    infer_ms=meta["infer_ms"],peak_mib=self.peak,gpu=self.card["index"],load_s=self.load_s,
                    elapsed_s=round(time.monotonic()-self.started,2))
        self.queue.extend(actions)
        return "ok"

    def take(self,step):
        if not self.queue or step!=self.details["sampled"]+STRIDE-len(self.queue):
            raise RuntimeError("stale action queue")
        command=dict(op="_apply",action=self.queue.popleft())
        return command,dict(self.details,left=len(self.queue))

    async def close(self):
        self.queue.clear()
        if self.sock is not None:
            with contextlib.suppress(OSError):self.sock.shutdown(socket.SHUT_RDWR)
            self.sock.close()
            self.sock=None
        if self.proc is not None:
            await finish(self.proc)
            LOG.info("Released interactive pi05-JEPA after %d calls, %d MiB JAX peak",self.calls,self.peak)
            self.proc=None
        if self.lock is not None:
            self.lock.close()
            self.lock=None
        self.reset_stats()

async def play(ws, cpu, seed, first, parse):
    """Coordinate two independent workers with exactly one outstanding WS read.

    A stop received while sampling wins over the model result. The observation
    request to the CPU worker finishes first so the pipe cannot be left half read.
    The browser never sees the private observation or submits action arrays.
    """
    model=RollingPolicy(seed)
    incoming=prediction=None

    async def status(state):
        await ws.send_json(dict(type="vla_state",status=state,f=frame["f"]))

    async def read():
        import json
        return parse(json.loads(await ws.receive_text()))

    try:
        frame=await cpu(first)
        await ws.send_json(frame)
        while True:
            if incoming is None:incoming=asyncio.create_task(read())
            if model.active:
                ready,_=await asyncio.wait([incoming],timeout=IDLE)
                if not ready:
                    await model.close()
                    await status("idle")
                    continue
            command=await asyncio.wait_for(incoming,timeout=1200)
            incoming=None
            op=command["op"]
            if op!="vla":
                if model.active:await model.close()
                if op=="release":
                    await status("stopped")
                    continue
                frame=await cpu(command)
            else:
                if frame["done"]:
                    await status("done")
                    continue
                if not model.queue:
                    if not model.active:await status("loading")
                    context=await cpu(dict(op="_observe"))
                    prediction=asyncio.create_task(model.sample(context,frame["f"]))
                    incoming=asyncio.create_task(read())
                    ready,_=await asyncio.wait([prediction,incoming],return_when=asyncio.FIRST_COMPLETED)
                    if incoming in ready:
                        prediction.cancel()
                        await asyncio.gather(prediction,return_exceptions=True)
                        prediction=None
                        await model.close()
                        # Process the stop/manual command on the next iteration.
                        if incoming.result()["op"]=="vla":raise ValueError("overlapping policy requests")
                        continue
                    try:
                        result=prediction.result()
                    except (TimeoutError,asyncio.TimeoutError):
                        result="timeout"
                    except Exception as exc:
                        LOG.warning("Interactive VLA stopped (%s)",type(exc).__name__)
                        result="failed"
                    prediction=None
                    if result!="ok":
                        await model.close()
                        await status(result)
                        continue
                command,info=model.take(frame["f"])
                frame=await cpu(command)
                frame["vla"]=info
                if frame["done"]:await model.close()
            await ws.send_json(frame)
    finally:
        tasks=[t for t in (incoming,prediction) if t is not None]
        for task in tasks:task.cancel()
        if tasks:await asyncio.gather(*tasks,return_exceptions=True)
        await model.close()
