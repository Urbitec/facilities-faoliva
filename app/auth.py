"""Sessão por cookie assinado (itsdangerous). Sem senha guardada no sistema: quem valida é o AD."""
from fastapi import Depends, HTTPException, Request, Response
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db
from .models import Usuario

COOKIE = "chamados_sess"


def _ser() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(get_settings().SECRET_KEY, salt="chamados-sessao")


def abrir_sessao(resp: Response, usuario: Usuario) -> None:
    s = get_settings()
    token = _ser().dumps({"uid": usuario.id})
    resp.set_cookie(COOKIE, token, max_age=s.SESSION_HORAS * 3600, httponly=True,
                    secure=s.COOKIE_SECURE, samesite="lax", path="/")


def fechar_sessao(resp: Response) -> None:
    resp.delete_cookie(COOKIE, path="/")


def usuario_atual(request: Request, db: Session = Depends(get_db)) -> Usuario:
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, "Faça login.")
    try:
        dados = _ser().loads(token, max_age=get_settings().SESSION_HORAS * 3600)
    except (BadSignature, SignatureExpired):
        raise HTTPException(401, "Sessão expirada. Faça login de novo.")
    u = db.get(Usuario, dados.get("uid"))
    if not u or not u.ativo:
        raise HTTPException(401, "Usuário inativo.")
    return u
