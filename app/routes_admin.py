"""Telas de administração (Admin ou equipe SST)."""
import csv
import io

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import or_
from sqlalchemy.orm import Session

from . import ad, fluxo
from .auth import usuario_atual
from .db import get_db
from .models import EQUIPES, Categoria, Chamado, Config, Notificacao, Subcategoria, Usuario
from .routes_chamados import reenviar

router = APIRouter(prefix="/api/admin")


def gestor(u: Usuario = Depends(usuario_atual)) -> Usuario:
    if not fluxo.pode_administrar(u):
        raise HTTPException(403, "Acesso só para Admin/SST.")
    return u


def _equipes(lista) -> str:
    validas = {e.lower(): e for e in EQUIPES}
    out = []
    for e in lista or []:
        e = validas.get(str(e).strip().lower())
        if e and e not in out:
            out.append(e)
    return ",".join(out)


def _email(v: str | None) -> str | None:
    v = (v or "").strip().lower()
    return v or None


# ------------------------------------------------------------------ usuários

def _u(u: Usuario) -> dict:
    return {"id": u.id, "email": u.email, "nome": u.nome, "setor": u.setor, "login": u.login,
            "gestor_email": u.gestor_email, "gerente_email": u.gerente_email, "equipes": u.lista_equipes,
            "admin": u.admin, "ativo": u.ativo, "manter": u.manter,
            "ultimo_login": u.ultimo_login.strftime("%d/%m/%Y %H:%M") if u.ultimo_login else None}


@router.get("/usuarios")
def usuarios(q: str = "", inativos: bool = False, sem_gestor: bool = False,
             _: Usuario = Depends(gestor), db: Session = Depends(get_db)):
    query = db.query(Usuario)
    if not inativos:
        query = query.filter(Usuario.ativo.is_(True))
    if sem_gestor:
        query = query.filter(or_(Usuario.gestor_email.is_(None), Usuario.gestor_email == ""))
    if q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(or_(Usuario.nome.like(like), Usuario.email.like(like), Usuario.setor.like(like)))
    return [_u(u) for u in query.order_by(Usuario.nome).limit(1000).all()]


class UsuarioIn(BaseModel):
    email: str | None = None
    nome: str | None = None
    setor: str | None = None
    gestor_email: str | None = None
    gerente_email: str | None = None
    equipes: list[str] | None = None
    admin: bool | None = None
    ativo: bool | None = None
    manter: bool | None = None


@router.patch("/usuarios/{uid}")
def editar_usuario(uid: int, d: UsuarioIn, eu: Usuario = Depends(gestor), db: Session = Depends(get_db)):
    u = db.get(Usuario, uid)
    if not u:
        raise HTTPException(404, "Usuário não encontrado.")
    campos = d.model_dump(exclude_unset=True)
    if "gestor_email" in campos:
        u.gestor_email = _email(d.gestor_email)
    if "gerente_email" in campos:
        u.gerente_email = _email(d.gerente_email)
    if "equipes" in campos:
        u.equipes = _equipes(d.equipes)
    if "nome" in campos and d.nome:
        u.nome = d.nome.strip()
    if "setor" in campos:
        u.setor = (d.setor or "").strip()
    if "ativo" in campos:
        u.ativo = bool(d.ativo)
    if "manter" in campos:
        u.manter = bool(d.manter)
    if "admin" in campos:
        if not eu.admin:
            raise HTTPException(403, "Só um Admin pode mudar quem é Admin.")
        u.admin = bool(d.admin)
    db.commit()
    return _u(u)


@router.post("/usuarios")
def novo_usuario(d: UsuarioIn, _: Usuario = Depends(gestor), db: Session = Depends(get_db)):
    """Cadastro manual (ex.: terceiro sem conta no AD). Fica marcado como 'manter'."""
    email = _email(d.email)
    if not email or "@" not in email:
        raise HTTPException(400, "Informe um e-mail válido.")
    if db.query(Usuario).filter(Usuario.email == email).first():
        raise HTTPException(400, "Já existe um usuário com esse e-mail.")
    u = Usuario(email=email, nome=(d.nome or email).strip(), setor=(d.setor or "").strip(),
                gestor_email=_email(d.gestor_email), gerente_email=_email(d.gerente_email),
                equipes=_equipes(d.equipes), ativo=True, manter=True)
    db.add(u)
    db.commit()
    return _u(u)


@router.post("/sync-ad")
def sync_ad(_: Usuario = Depends(gestor), db: Session = Depends(get_db)):
    try:
        return ad.sincronizar(db, ad.listar_ad())
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, str(exc))


def _bool(v) -> bool | None:
    s = str(v or "").strip().upper()
    if s in ("TRUE", "VERDADEIRO", "SIM", "1", "Y", "YES"):
        return True
    if s in ("FALSE", "FALSO", "NAO", "NÃO", "0", "N", "NO"):
        return False
    return None


@router.post("/importar-usuarios")
async def importar_usuarios(arquivo: UploadFile = File(...), eu: Usuario = Depends(gestor),
                            db: Session = Depends(get_db)):
    """Importa o CSV da aba Usuarios do AppSheet (Arquivo > Fazer download > CSV).
    Colunas usadas: Email, Nome, Setor, Gestor_Email, Gerente_Email, Equipes, Admin, Ativo."""
    bruto = await arquivo.read()
    texto = bruto.decode("utf-8-sig", errors="replace")
    if not texto.strip():
        raise HTTPException(400, "Arquivo vazio.")
    primeira = texto.splitlines()[0]
    sep = ";" if primeira.count(";") > primeira.count(",") else ","
    leitor = csv.DictReader(io.StringIO(texto), delimiter=sep)
    novos = atualizados = 0
    for linha in leitor:
        linha = {(k or "").strip(): (v or "").strip() for k, v in linha.items()}
        email = _email(linha.get("Email"))
        if not email or "@" not in email:
            continue
        u = db.query(Usuario).filter(Usuario.email == email).first()
        if not u:
            u = Usuario(email=email, nome=linha.get("Nome") or email, setor=linha.get("Setor", ""))
            db.add(u)
            novos += 1
        else:
            atualizados += 1
        if linha.get("Nome"):
            u.nome = linha["Nome"]
        if linha.get("Setor"):
            u.setor = linha["Setor"]
        if linha.get("Gestor_Email"):
            u.gestor_email = _email(linha["Gestor_Email"])
        if linha.get("Gerente_Email"):
            u.gerente_email = _email(linha["Gerente_Email"])
        if linha.get("Equipes"):
            u.equipes = _equipes(linha["Equipes"].replace(";", ",").split(","))
        if eu.admin and _bool(linha.get("Admin")) is not None:   # só Admin define quem é Admin
            u.admin = _bool(linha.get("Admin"))
        if _bool(linha.get("Ativo")) is not None:
            u.ativo = _bool(linha.get("Ativo"))
    db.commit()
    return {"novos": novos, "atualizados": atualizados}


# ------------------------------------------------------------------ categorias

def _c(c: Categoria) -> dict:
    return {
        "id": c.id, "nome": c.nome, "descricao": c.descricao, "exemplos": c.exemplos, "aprov_sst": c.aprov_sst,
        "aprov_gestor": c.aprov_gestor, "aprov_gerencia": c.aprov_gerencia,
        "aprov_manutencao": c.aprov_manutencao, "equipe_execucao": c.equipe_execucao,
        "copia_email": c.copia_email, "email_aprovacao": c.email_aprovacao,
        "email_executor": c.email_executor, "ordem": c.ordem, "ativa": c.ativa,
        "subcategorias": [{"id": s.id, "nome": s.nome, "aprov_gerencia": s.aprov_gerencia,
                           "ordem": s.ordem, "ativa": s.ativa} for s in c.subcategorias],
    }


@router.get("/categorias")
def listar_categorias(_: Usuario = Depends(gestor), db: Session = Depends(get_db)):
    return {"categorias": [_c(c) for c in db.query(Categoria).order_by(Categoria.ordem).all()],
            "equipes": list(EQUIPES)}


class CategoriaIn(BaseModel):
    nome: str | None = None
    descricao: str | None = None
    exemplos: str | None = None
    aprov_sst: bool | None = None
    aprov_gestor: bool | None = None
    aprov_gerencia: bool | None = None
    aprov_manutencao: bool | None = None
    equipe_execucao: str | None = None
    copia_email: str | None = None
    email_aprovacao: str | None = None
    email_executor: str | None = None
    ordem: int | None = None
    ativa: bool | None = None


def _aplicar_categoria(c: Categoria, d: CategoriaIn):
    for k, v in d.model_dump(exclude_unset=True).items():
        if k == "equipe_execucao" and v not in EQUIPES:
            raise HTTPException(400, f"Equipe inválida. Use: {', '.join(EQUIPES)}")
        if k in ("copia_email", "email_aprovacao", "email_executor"):
            v = ", ".join(fluxo.split_emails(v))
        if k == "nome":
            v = (v or "").strip()
            if not v:
                raise HTTPException(400, "Nome obrigatório.")
        setattr(c, k, v)


@router.put("/categorias/{cid}")
def editar_categoria(cid: int, d: CategoriaIn, _: Usuario = Depends(gestor), db: Session = Depends(get_db)):
    c = db.get(Categoria, cid)
    if not c:
        raise HTTPException(404, "Categoria não encontrada.")
    _aplicar_categoria(c, d)
    db.commit()
    return _c(c)


@router.post("/categorias")
def nova_categoria(d: CategoriaIn, _: Usuario = Depends(gestor), db: Session = Depends(get_db)):
    c = Categoria(nome="", equipe_execucao="SST")
    _aplicar_categoria(c, d)
    if not c.nome:
        raise HTTPException(400, "Nome obrigatório.")
    db.add(c)
    db.commit()
    return _c(c)


class SubIn(BaseModel):
    id: str | None = None
    categoria_id: int | None = None
    nome: str | None = None
    aprov_gerencia: bool | None = None
    ordem: int | None = None
    ativa: bool | None = None


@router.put("/subcategorias/{sid}")
def editar_sub(sid: str, d: SubIn, _: Usuario = Depends(gestor), db: Session = Depends(get_db)):
    s = db.get(Subcategoria, sid)
    if not s:
        raise HTTPException(404, "Subcategoria não encontrada.")
    for k, v in d.model_dump(exclude_unset=True, exclude={"id", "categoria_id"}).items():
        setattr(s, k, v)
    db.commit()
    return {"ok": True}


@router.post("/subcategorias")
def nova_sub(d: SubIn, _: Usuario = Depends(gestor), db: Session = Depends(get_db)):
    sid = (d.id or "").strip().upper()
    if not sid or not d.categoria_id or not (d.nome or "").strip():
        raise HTTPException(400, "Informe ID, categoria e nome.")
    if db.get(Subcategoria, sid):
        raise HTTPException(400, "Esse ID já existe. IDs não são reaproveitados.")
    if not db.get(Categoria, d.categoria_id):
        raise HTTPException(400, "Categoria inválida.")
    db.add(Subcategoria(id=sid, categoria_id=d.categoria_id, nome=d.nome.strip(),
                        aprov_gerencia=bool(d.aprov_gerencia), ordem=d.ordem or 99, ativa=True))
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ config e e-mails

@router.get("/config")
def ler_config(_: Usuario = Depends(gestor), db: Session = Depends(get_db)):
    return {c.chave: c.valor for c in db.query(Config).all()}


@router.put("/config")
def salvar_config(d: dict[str, str], _: Usuario = Depends(gestor), db: Session = Depends(get_db)):
    for chave, valor in d.items():
        c = db.get(Config, chave)
        if not c:
            raise HTTPException(400, f"Chave desconhecida: {chave}")
        c.valor = ", ".join(fluxo.split_emails(valor)) if chave.startswith("EMAIL_") else valor
    db.commit()
    return {c.chave: c.valor for c in db.query(Config).all()}


@router.get("/notificacoes")
def notificacoes(falhas: bool = False, _: Usuario = Depends(gestor), db: Session = Depends(get_db)):
    q = db.query(Notificacao)
    if falhas:
        q = q.filter(Notificacao.ok.is_(False))
    regs = q.order_by(Notificacao.id.desc()).limit(200).all()
    prot = {c.id: c.protocolo for c in db.query(Chamado).filter(Chamado.id.in_({r.chamado_id for r in regs})).all()}
    return [{"id": r.id, "chamado_id": r.chamado_id, "protocolo": prot.get(r.chamado_id, r.chamado_id),
             "tipo": r.tipo, "para": r.para, "cc": r.cc, "ok": r.ok, "erro": r.erro,
             "data": r.data.strftime("%d/%m/%Y %H:%M")} for r in regs]


@router.post("/chamados/{cid}/reenviar")
def reenviar_aviso(cid: str, background: BackgroundTasks, _: Usuario = Depends(gestor),
                   db: Session = Depends(get_db)):
    ch = db.get(Chamado, cid)
    if not ch:
        raise HTTPException(404, "Chamado não encontrado.")
    return {"tipos": reenviar(db, ch, background)}
