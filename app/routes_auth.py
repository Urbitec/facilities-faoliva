import threading
import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from . import ad, fluxo
from .auth import abrir_sessao, fechar_sessao, usuario_atual
from .config import get_settings
from .db import get_db
from .models import STATUS_ABERTOS, Chamado, Usuario

router = APIRouter(prefix="/api")


# ---- limite de tentativas de login (protege as contas do AD de força bruta e de bloqueio) ----
JANELA_SEG = 15 * 60
MAX_FALHAS_USUARIO = 4      # abaixo do bloqueio do AD: ninguém consegue travar a conta de um colega por aqui
MAX_FALHAS_IP = 20
_falhas: dict[str, deque] = defaultdict(deque)
_trava = threading.Lock()


def _recentes(chave: str, agora: float) -> deque:
    fila = _falhas[chave]
    while fila and agora - fila[0] > JANELA_SEG:
        fila.popleft()
    if not fila:
        _falhas.pop(chave, None)
    return fila


def _bloqueado(chaves: list[tuple[str, int]]) -> bool:
    agora = time.time()
    with _trava:
        return any(len(_recentes(k, agora)) >= limite for k, limite in chaves)


def _registrar_falha(chaves: list[str]) -> None:
    agora = time.time()
    with _trava:
        for k in chaves:
            _falhas[k].append(agora)


def _limpar_falhas(chave: str) -> None:
    with _trava:
        _falhas.pop(chave, None)


class LoginIn(BaseModel):
    usuario: str
    senha: str = ""


@router.post("/login")
def login(dados: LoginIn, request: Request, resp: Response, db: Session = Depends(get_db)):
    s = get_settings()
    ip = request.client.host if request.client else "?"
    k_user, k_ip = "u:" + ad._limpar_login(dados.usuario).lower(), "ip:" + ip
    if _bloqueado([(k_user, MAX_FALHAS_USUARIO), (k_ip, MAX_FALHAS_IP)]):
        raise HTTPException(429, "Muitas tentativas de login. Aguarde 15 minutos e tente de novo.")
    if s.AUTH_MODE == "dev":
        # Só para teste local: entra com o e-mail, sem senha.
        email = dados.usuario.strip().lower()
        u = db.query(Usuario).filter(Usuario.email == email).first()
        if not u:
            u = ad.gravar_login(db, ad.PessoaAD(login=email.split("@")[0], email=email,
                                                nome=email.split("@")[0], setor=""))
    else:
        try:
            pessoa = ad.autenticar(dados.usuario, dados.senha)
        except ad.ErroLogin as exc:
            if exc.conta_tentativa:
                _registrar_falha([k_user, k_ip])
            raise HTTPException(401, str(exc))
        _limpar_falhas(k_user)
        u = ad.gravar_login(db, pessoa)
    if not u.ativo:
        raise HTTPException(403, "Usuário inativo.")
    abrir_sessao(resp, u)
    return {"ok": True}


@router.post("/logout")
def logout(resp: Response):
    fechar_sessao(resp)
    return {"ok": True}


@router.get("/me")
def me(u: Usuario = Depends(usuario_atual), db: Session = Depends(get_db)):
    abertos = db.query(Chamado).filter(Chamado.status.in_(STATUS_ABERTOS)).all()
    pend = sum(1 for c in abertos if fluxo.pode_agir(u, c))
    return {
        "email": u.email,
        "nome": u.nome,
        "setor": u.setor,
        "equipes": u.lista_equipes,
        "admin": u.admin,
        "gestor_email": u.gestor_email,
        "gerente_email": u.gerente_email,
        "pode_painel": fluxo.pode_ver_painel(u),
        "pode_admin": fluxo.pode_administrar(u),
        "pendencias": pend,
    }
