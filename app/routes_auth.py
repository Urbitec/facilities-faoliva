from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from . import ad, fluxo
from .auth import abrir_sessao, fechar_sessao, usuario_atual
from .config import get_settings
from .db import get_db
from .models import STATUS_ABERTOS, Chamado, Usuario

router = APIRouter(prefix="/api")


class LoginIn(BaseModel):
    usuario: str
    senha: str = ""


@router.post("/login")
def login(dados: LoginIn, resp: Response, db: Session = Depends(get_db)):
    s = get_settings()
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
            raise HTTPException(401, str(exc))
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
