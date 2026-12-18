import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import api, bots
from .db import init_db

logging.basicConfig(level=logging.INFO)
WEB = Path(__file__).resolve().parent.parent / "web"


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    bots.start_bots()
    yield
    await bots.stop_bots()


app = FastAPI(title="G'ijduvon Go", version="1.0", lifespan=lifespan)
app.include_router(api.router)
app.mount("/static", StaticFiles(directory=WEB), name="static")


@app.get("/healthz")
async def health():
    return {"ok": True}


@app.get("/")
async def root():
    return RedirectResponse("/app/user")


@app.get("/app/{name}")
async def page(name: str):
    if name not in ("user", "partner", "admin", "courier"):
        raise HTTPException(404)
    return FileResponse(WEB / f"{name}.html", headers={"Cache-Control": "no-cache"})
