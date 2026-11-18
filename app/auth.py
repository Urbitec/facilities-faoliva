"""Sessão por cookie assinado (itsdangerous). Sem senha guardada no sistema: quem valida é o AD.

A sessão cai depois de SESSION_INATIVO_MIN minutos sem uso (renova a cada requisição)
e, de qualquer jeito, SESSION_HORAS depois do login."""
import time

from fastapi import Depends, HTTPException, Request, Response
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db
from .models import Usuario

COOKIE = "chamados_sess"


def _ser() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(get_settings().SECRET_KEY, salt="chamados-sessao")


def _inativo_seg() -> int:
    return int(getattr(get_settings(), "SESSION_INATIVO_MIN", 30)) * 60


def _gravar(resp: Response, uid: int, ini: int) -> None:
    s = get_settings()
    restante = s.SESSION_HORAS * 3600 - (int(time.time()) - ini)
    token = _ser().dumps({"uid": uid, "ini": ini})
    resp.set_cookie(COOKIE, token, max_age=max(60, min(_inativo_seg(), restante)), httponly=True,
                    secure=s.COOKIE_SECURE, samesite="lax", path="/")


def abrir_sessao(resp: Response, usuario: Usuario) -> None:
    _gravar(resp, usuario.id, int(time.time()))


def fechar_sessao(resp: Response) -> None:
    resp.delete_cookie(COOKIE, path="/")


def usuario_atual(request: Request, db: Session = Depends(get_db), response: Response = None) -> Usuario:
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, "Faça login.")
    try:
        dados = _ser().loads(token, max_age=_inativo_seg())
    except SignatureExpired:
        raise HTTPException(401, "Sessão encerrada por inatividade. Faça login de novo.")
    except BadSignature:
        raise HTTPException(401, "Faça login.")
    ini = int(dados.get("ini") or time.time())
    if time.time() - ini > get_settings().SESSION_HORAS * 3600:
        raise HTTPException(401, "Sessão expirada. Faça login de novo.")
    u = db.get(Usuario, dados.get("uid"))
    if not u or not u.ativo:
        raise HTTPException(401, "Usuário inativo.")
    if response is not None:
        _gravar(response, u.id, ini)      # usou o sistema: conta os 30 min de novo
    return u
