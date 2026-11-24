"""Chamados Facilities | F A Oliva — API + frontend (HTML único)."""
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse

from . import seed
from .config import get_settings
from .db import Base, SessionLocal, engine
from .routes_admin import router as admin_router
from .routes_auth import router as auth_router
from .routes_chamados import router as chamados_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

FRONTEND = Path(__file__).resolve().parent.parent / "frontend" / "index.html"


def conferir_config() -> None:
    """Não sobe em produção com configuração insegura (melhor parar do que rodar aberto)."""
    s = get_settings()
    if s.AUTH_MODE == "dev":
        if not s.DATABASE_URL.startswith("sqlite"):
            raise RuntimeError("AUTH_MODE=dev (login sem senha) só é permitido com banco SQLite de teste. "
                               "Em produção use AUTH_MODE=ldap no .env.")
        return
    if s.AUTH_MODE != "ldap":
        raise RuntimeError(f"AUTH_MODE inválido: {s.AUTH_MODE!r}. Use ldap.")
    if len(s.SECRET_KEY or "") < 32 or s.SECRET_KEY == "troque-esta-chave":
        raise RuntimeError("SECRET_KEY vazia ou fraca no .env. Gere uma com: "
                           "python3 -c \"import secrets; print(secrets.token_urlsafe(48))\"")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    conferir_config()
    Base.metadata.create_all(engine)
    db = SessionLocal()
    try:
        seed.popular(db)
        if get_settings().AUTH_MODE == "dev":
            seed.popular_demo(db)
    finally:
        db.close()
    yield


_dev = get_settings().AUTH_MODE == "dev"
app = FastAPI(title="Chamados Facilities | F A Oliva", lifespan=lifespan, redoc_url=None,
              docs_url="/api/docs" if _dev else None, openapi_url="/openapi.json" if _dev else None)


@app.middleware("http")
async def cabecalhos_seguranca(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "same-origin")
    if request.url.path.startswith("/api/"):
        resp.headers.setdefault("Cache-Control", "no-store")
    return resp

app.include_router(auth_router)
app.include_router(chamados_router)
app.include_router(admin_router)


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/modo")
def modo():
    """No modo de teste a tela de login mostra os usuários de exemplo."""
    if get_settings().AUTH_MODE != "dev":
        return {"dev": False}
    return {"dev": True, "usuarios": [{"email": u[0], "nome": u[1]} for u in seed.USUARIOS_DEMO]}


@app.get("/", response_class=HTMLResponse)
def index():
    # Lido a cada acesso: trocar o index.html não exige reiniciar o serviço.
    return HTMLResponse(FRONTEND.read_text(encoding="utf-8"),
                        headers={"Cache-Control": "no-cache, no-store, must-revalidate"})
