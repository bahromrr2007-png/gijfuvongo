import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import api, bots, config as C
from .hardening import SecurityMiddleware
from .db import init_db

logging.basicConfig(level=logging.INFO)
WEB = Path(__file__).resolve().parent.parent / "web"


@asynccontextmanager
async def lifespan(app: FastAPI):
    if C.DEV_MODE:
        logging.getLogger("security").warning("DEV_MODE yoqilgan: faqat lokal (loopback) so'rovlar uchun. Productionda 0 qiling.")
    if not C.ADMIN_IDS:
        logging.getLogger("security").warning("ADMIN_IDS bo'sh: admin panelga hech kim kira olmaydi.")
    await init_db()
    bots.start_bots()
    api.start_payment_watcher()
    yield
    await api.stop_payment_watcher()
    await bots.stop_bots()


app = FastAPI(title="G'ijduvon Go", version="1.0", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(SecurityMiddleware)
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
