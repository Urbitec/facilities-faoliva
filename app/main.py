"""Chamados Facilities | FA Oliva — API + frontend (HTML único)."""
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from . import seed
from .db import Base, SessionLocal, engine
from .routes_admin import router as admin_router
from .routes_auth import router as auth_router
from .routes_chamados import router as chamados_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

FRONTEND = Path(__file__).resolve().parent.parent / "frontend" / "index.html"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(engine)
    db = SessionLocal()
    try:
        seed.popular(db)
    finally:
        db.close()
    yield


app = FastAPI(title="Chamados Facilities | FA Oliva", lifespan=lifespan, docs_url="/api/docs", redoc_url=None)
app.include_router(auth_router)
app.include_router(chamados_router)
app.include_router(admin_router)


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/", response_class=HTMLResponse)
def index():
    # Lido a cada acesso: trocar o index.html não exige reiniciar o serviço.
    return HTMLResponse(FRONTEND.read_text(encoding="utf-8"),
                        headers={"Cache-Control": "no-cache, no-store, must-revalidate"})
