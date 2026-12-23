"""No CUDA or legacy installation required. Test cancellation and transport isolation."""
import asyncio
import base64
import json
import numpy as np
import pytest
from starlette.websockets import WebSocketDisconnect
from playground.server import hand_command
from playground import vla


def test_browser_cannot_inject_observations_and_policy_commands():
    for op in ("_observe","_apply"):
        with pytest.raises(ValueError):hand_command(dict(op=op,action=[1.]*7))
    for op in ("vla","release"):
        assert hand_command(dict(op=op))==dict(op=op)
        with pytest.raises(ValueError):hand_command(dict(op=op,action=[],prompt="anything"))
    cards=[dict(free=17000,total=81920,busy=0,index=3),dict(free=24000,total=81920,busy=60,index=5)]
    assert vla.select(cards[:1]) is None
    assert vla.select(cards)["index"]==5 and vla.select(cards)["limit"]==8192


def test_policy_inputs_and_control_horizon():
    image=base64.b64encode(bytes(256*256*3)).decode()
    obs=dict(type="policy_input",front=image,wrist=image,state=[.1]*8,prompt="task",f=91,truth=True,route="x")
    q,arrays,sig=vla.inputs(obs,37,91,True)
    assert set(arrays)=={"front","wrist","state"}
    assert arrays["front"].shape==(256,256,3) and arrays["state"].shape==(8,)
    assert set(q)=={"prompt","key","readout"} and len(sig)==64
    assert q["key"] != vla.inputs(obs,37,91,False)[0]["key"]
    assert sig == vla.inputs({**obs,"truth":False,"route":"y"},37,91,True)[2]
    with pytest.raises(ValueError):vla.inputs(obs,37,92,True)
    with pytest.raises(ValueError):vla.inputs({**obs,"done":True},37,91,True)
    with pytest.raises(ValueError):vla.unpack(np.zeros((11,7)))
    with pytest.raises(ValueError):vla.unpack(np.full((10,7),np.nan))
    m=vla.RollingPolicy(37)
    m.details=dict(sampled=91)
    m.queue.extend(vla.unpack(np.full((10,7),2.)))
    with pytest.raises(RuntimeError):m.take(92)
    for offset in range(5):
        command,info=m.take(91+offset)
        assert command=={"op":"_apply","action":[1.]*7} and info["left"]==4-offset
    with pytest.raises(RuntimeError):m.take(96)


class Channel:
    def __init__(self):
        self.send,self.out=asyncio.Queue(),asyncio.Queue()
    async def send_json(self,d):await self.out.put(d)
    async def receive_text(self):
        op=await self.send.get()
        if op is None:raise WebSocketDisconnect()
        return json.dumps(dict(op=op))
    async def next(self):
        return await asyncio.wait_for(self.out.get(),timeout=1.)


@pytest.mark.parametrize("event",["release","undo",None,"busy","ok"])
def test_stale_or_cancelled_actions_are_never_applied(monkeypatch,event):
    async def check():
        applied=[]
        closed=asyncio.Event()
        request=asyncio.Event()
        send=Channel()
        class Stub(vla.RollingPolicy):
            @property
            def active(self):return self.calls>0
            async def sample(self,ctx,step):
                assert ctx=={"private":1} and step==90
                self.calls+=1
                request.set()
                if event=="busy":return event
                if event=="ok":
                    self.details=dict(sampled=90)
                    self.queue.extend([[0.]*7]*5)
                    return "ok"
                await asyncio.sleep(9)
                raise RuntimeError("stuck")
            async def close(self):
                await super().close()
                closed.set()
        async def cpu(command):
            if command.get("op")=="_observe":return dict(private=1)
            if command.get("op")=="_apply":applied.append(command)
            return dict(f=90+len(applied),done=False)
        monkeypatch.setattr(vla,"RollingPolicy",Stub)
        job=asyncio.create_task(vla.play(send,cpu,37,{},hand_command))
        assert (await send.next())["f"]==90
        await send.send.put("vla")
        assert (await send.next())["status"]=="loading"
        await asyncio.wait_for(request.wait(),timeout=1.)
        if event=="busy":
            assert (await send.next())["status"]=="busy"
        elif event=="ok":
            first=await send.next()
            assert first["vla"]["left"]==4 and first["f"]==91
            await send.send.put("vla")
            assert (await send.next())["f"]==92
            await send.send.put("release")
            assert (await send.next())["status"]=="stopped"
        elif event is not None:
            await send.send.put(event)
            assert (await send.next())["f"]==90
        await send.send.put(None)
        with pytest.raises(WebSocketDisconnect):await asyncio.wait_for(job,timeout=2.)
        assert closed.is_set() and len(applied)==(2 if event=="ok" else 0)
    asyncio.run(check())
