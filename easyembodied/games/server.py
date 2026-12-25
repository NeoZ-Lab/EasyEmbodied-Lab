"""Loopback arena, shared by the full Studio and the standalone games launcher."""
from __future__ import annotations

import asyncio

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .courses import COURSES, MAX_LANES, SERIES
from .players import Field, Gateway, catalog
from .report import WEB
from .skills import BOTS, menu


def install(app, gateway=None, timeout=45.):
    from playground.race.match import Match

    models = catalog(gateway) if gateway else []
    allowed = {*BOTS, "human", *models}

    @app.get("/games/config")
    async def config():
        return dict(bots=BOTS, models=models, max_lanes=MAX_LANES, timeout=timeout,
                    series={k: list(courses) for k,courses in SERIES.items()},
                    courses=[c.public() for c in COURSES.values()])

    @app.websocket("/games/race")
    async def race(ws: WebSocket):
        # A page on another origin must not be able to spend the local user's API quota.
        host = ws.headers.get("host")
        if ws.headers.get("origin") not in (f"http://{host}", f"https://{host}"):
            await ws.close(code=1008)
            return
        await ws.accept()
        try:
            request = await ws.receive_json()
            names = request["names"]
            course = COURSES[request["course"]]
            if (not isinstance(names, list) or not 2 <= len(names) <= MAX_LANES or
                    len(set(names)) != len(names) or not set(names) <= allowed or
                    request["robot"] not in course.robots or type(request["seed"]) is not int):
                raise ValueError("invalid field")
            match = await asyncio.to_thread(Match, course, names, request["seed"], robot=request["robot"])
            await ws.send_json(dict(type="start", race=match.packet()))
            with Field(names, gateway, timeout) as field:
                while not match.done:
                    views = match.views()
                    manual = None
                    if "human" in names and names.index("human") in views:
                        lane = names.index("human")
                        choices = [s.label() for s in menu(views[lane])]
                        await ws.send_json(dict(type="turn", tick=match.tick, view=views[lane],
                                                choices=choices, lane=lane))
                        manual = (await ws.receive_json())["pick"]
                        if type(manual) is not int or not 0 <= manual < len(choices):
                            raise ValueError("invalid choice")
                    votes = await asyncio.to_thread(field.choose, views, lambda *_: manual)
                    f, e, d = len(match.frames), len(match.events), len(match.decisions)
                    line = len(match.line)
                    await asyncio.to_thread(match.advance, views, votes)
                    await ws.send_json(dict(type="round", frames=match.frames[f:], events=match.events[e:],
                                            decisions=match.decisions[d:], results=match.result(), line=match.line[line:],
                                            tick=match.tick, done=match.done))
            await ws.close()
        except WebSocketDisconnect:
            return
        except (KeyError, ValueError, TypeError, OSError) as exc:
            await ws.send_json(dict(type="error", reason="assets" if isinstance(exc, OSError) else "setup"))
            await ws.close(code=1008)

    app.mount("/games", StaticFiles(directory=WEB, html=True), name="games")


def application(online=False, timeout=45.):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "[::1]"])
    install(app, Gateway(timeout) if online else None, timeout)

    @app.get("/")
    async def home():
        return RedirectResponse("/games/")

    return app
