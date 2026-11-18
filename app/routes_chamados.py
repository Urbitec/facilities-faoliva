import secrets
import uuid
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import or_
from sqlalchemy.orm import Session

from . import fluxo, notificacao
from .auth import usuario_atual
from .config import get_settings
from .db import get_db
from .models import (AG_GERENCIA, AG_GESTOR, CANCELADO, CONCLUIDO, EM_EXECUCAO, QUANTIDADES,
                     STATUS_ABERTOS, Categoria, Chamado, Historico, Subcategoria, Usuario)

router = APIRouter(prefix="/api")


def agora() -> datetime:
    return datetime.now(ZoneInfo(get_settings().FUSO)).replace(tzinfo=None, microsecond=0)


def _fmt(dt):
    return dt.strftime("%d/%m/%Y %H:%M") if dt else None


def _nomes(db: Session, emails) -> dict:
    emails = {e.lower() for e in emails if e}
    if not emails:
        return {}
    return {u.email: (u.nome or u.email) for u in db.query(Usuario).filter(Usuario.email.in_(emails)).all()}


def resumo(ch: Chamado, nomes: dict) -> dict:
    return {
        "id": ch.id,
        "protocolo": ch.protocolo,
        "abertura": _fmt(ch.data_abertura),
        "solicitante": nomes.get(ch.solicitante_email, ch.solicitante_email),
        "categoria": ch.categoria.nome,
        "subcategoria": ch.subcategoria.nome if ch.subcategoria else "",
        "local": ch.local,
        "status": ch.status,
        "terceiro": ch.execucao_terceiro,
        "quantidade": ch.quantidade,
    }


def _carregar(db: Session, cid: str) -> Chamado:
    ch = db.get(Chamado, cid)
    if not ch:
        raise HTTPException(404, "Chamado não encontrado.")
    return ch


# ------------------------------------------------------------------ formulário

@router.get("/categorias")
def categorias(u: Usuario = Depends(usuario_atual), db: Session = Depends(get_db)):
    out = []
    for c in db.query(Categoria).filter(Categoria.ativa.is_(True)).order_by(Categoria.ordem).all():
        subs = [s for s in c.subcategorias if s.ativa]
        out.append({
            "id": c.id, "nome": c.nome, "descricao": c.descricao, "exemplos": c.exemplos,
            "precisa_sst": c.aprov_sst,
            "precisa_gestor": c.aprov_gestor,
            "precisa_gerencia": c.aprov_gerencia,
            "precisa_manutencao": c.aprov_manutencao,
            "equipe_execucao": c.equipe_execucao,
            "subcategorias": [{"id": s.id, "nome": s.nome, "precisa_gerencia": s.aprov_gerencia} for s in subs],
        })
    return {"categorias": out, "quantidades": list(QUANTIDADES),
            "tem_gestor": bool(u.gestor_email), "tem_gerente": bool(u.gerente_email)}


# ------------------------------------------------------------------ listas

@router.get("/chamados")
def listar(escopo: str = "meus", status: str = "", categoria: int | None = None, q: str = "",
           u: Usuario = Depends(usuario_atual), db: Session = Depends(get_db)):
    query = db.query(Chamado)
    if escopo == "meus":
        query = query.filter(Chamado.solicitante_email == u.email)
    elif escopo == "pendencias":
        query = query.filter(Chamado.status.in_(STATUS_ABERTOS))
    elif escopo in ("painel", "todos"):
        if not fluxo.pode_ver_painel(u):
            raise HTTPException(403, "Sem acesso ao painel.")
        if escopo == "painel":
            query = query.filter(Chamado.status.in_(STATUS_ABERTOS))
    else:
        raise HTTPException(400, "Escopo inválido.")

    if status:
        query = query.filter(Chamado.status == status)
    if categoria:
        query = query.filter(Chamado.categoria_id == categoria)
    if q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(or_(Chamado.protocolo.like(like), Chamado.local.like(like),
                                 Chamado.descricao.like(like), Chamado.solicitante_email.like(like)))

    chamados = query.order_by(Chamado.data_abertura.desc()).limit(500).all()
    if escopo == "pendencias":
        chamados = [c for c in chamados if fluxo.pode_agir(u, c)]
    nomes = _nomes(db, [c.solicitante_email for c in chamados])
    return [resumo(c, nomes) for c in chamados]


# ------------------------------------------------------------------ detalhe

@router.get("/chamados/{cid}")
def detalhe(cid: str, u: Usuario = Depends(usuario_atual), db: Session = Depends(get_db)):
    ch = _carregar(db, cid)
    if not fluxo.pode_ver(u, ch):
        raise HTTPException(403, "Você não tem acesso a este chamado.")
    hist = ch.historico
    nomes = _nomes(db, [ch.solicitante_email, ch.gestor_email, ch.gerente_email, ch.concluido_por,
                        ch.cancelado_por] + [h.usuario_email for h in hist])

    seq = fluxo.etapas(ch.categoria, ch.subcategoria)
    if ch.status == CANCELADO:
        linha = [{"nome": fluxo.NOME_ETAPA[s], "estado": "pendente"} for s in seq]
    else:
        pos = len(seq) if ch.status == CONCLUIDO else seq.index(ch.status) if ch.status in seq else 0
        linha = [{"nome": fluxo.NOME_ETAPA[s], "estado": "feito" if i < pos else "atual" if i == pos else "pendente"}
                 for i, s in enumerate(seq)]

    d = resumo(ch, nomes)
    d.update({
        "descricao": ch.descricao,
        "foto": f"/api/chamados/{ch.id}/foto" if ch.foto else None,
        "solicitante_email": ch.solicitante_email,
        "gestor": nomes.get(ch.gestor_email, ch.gestor_email) if ch.gestor_email else None,
        "gerente": nomes.get(ch.gerente_email, ch.gerente_email) if ch.gerente_email else None,
        "equipe_execucao": fluxo.equipe_executora(ch),
        "obs_execucao": ch.obs_execucao,
        "concluido_por": nomes.get(ch.concluido_por, ch.concluido_por) if ch.concluido_por else None,
        "cancelado_por": nomes.get(ch.cancelado_por, ch.cancelado_por) if ch.cancelado_por else None,
        "motivo": ch.motivo_cancelamento,
        "fechamento": _fmt(ch.data_fechamento),
        "avaliacao_nota": ch.avaliacao_nota,
        "avaliacao_comentario": ch.avaliacao_comentario,
        "etapas": linha,
        "acoes": fluxo.acoes(u, ch),
        "historico": [{"data": _fmt(h.data), "usuario": nomes.get(h.usuario_email, h.usuario_email),
                       "etapa": h.etapa, "acao": h.acao, "observacao": h.observacao} for h in hist],
    })
    return d


@router.get("/chamados/{cid}/foto")
def foto(cid: str, u: Usuario = Depends(usuario_atual), db: Session = Depends(get_db)):
    ch = _carregar(db, cid)
    if not fluxo.pode_ver(u, ch) or not ch.foto:
        raise HTTPException(404, "Sem foto.")
    caminho = Path(get_settings().UPLOAD_DIR) / ch.foto
    if not caminho.exists():
        raise HTTPException(404, "Arquivo da foto não encontrado.")
    return FileResponse(caminho)


# ------------------------------------------------------------------ abertura

def _tipo_imagem(dados: bytes) -> str | None:
    if dados[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if dados[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if dados[:6] in (b"GIF87a", b"GIF89a"):
        return ".gif"
    if dados[:4] == b"RIFF" and dados[8:12] == b"WEBP":
        return ".webp"
    return None


def _protocolo(db: Session, quando: datetime) -> str:
    base = "CH-" + quando.strftime("%y%m%d-%H%M%S")
    prot, n = base, 2
    while db.query(Chamado.id).filter(Chamado.protocolo == prot).first():
        prot, n = f"{base}-{n}", n + 1
    return prot


@router.post("/chamados")
async def abrir(background: BackgroundTasks,
                categoria_id: int = Form(...), subcategoria_id: str = Form(""),
                local: str = Form(...), descricao: str = Form(...), quantidade: str = Form("N/A"),
                foto: UploadFile | None = File(None),
                u: Usuario = Depends(usuario_atual), db: Session = Depends(get_db)):
    s = get_settings()
    cat = db.get(Categoria, categoria_id)
    if not cat or not cat.ativa:
        raise HTTPException(400, "Categoria inválida.")
    subs_ativas = [x for x in cat.subcategorias if x.ativa]
    sub = None
    if subs_ativas:
        sub = db.get(Subcategoria, subcategoria_id) if subcategoria_id else None
        if not sub or sub.categoria_id != cat.id or not sub.ativa:
            raise HTTPException(400, "Escolha o tipo (subcategoria).")
    local, descricao = local.strip(), descricao.strip()
    if not local or not descricao:
        raise HTTPException(400, "Preencha local e descrição.")
    if quantidade not in QUANTIDADES:
        quantidade = "N/A"

    # Gestor e gerente lidos do cadastro AGORA (no servidor) e gravados no chamado.
    seq = fluxo.etapas(cat, sub)
    if AG_GESTOR in seq and not u.gestor_email:
        raise HTTPException(400, "Seu cadastro está sem gestor definido. Procure o TI para regularizar.")
    if AG_GERENCIA in seq and not u.gerente_email:
        raise HTTPException(400, "Seu cadastro está sem gerente definido. Procure o TI para regularizar.")

    nome_foto = None
    if foto is not None and foto.filename:
        limite = s.FOTO_MAX_MB * 1024 * 1024
        conteudo = await foto.read(limite + 1)
        if len(conteudo) > limite:
            raise HTTPException(400, f"Foto maior que {s.FOTO_MAX_MB} MB.")
        ext = _tipo_imagem(conteudo)     # pelo conteúdo do arquivo, não pelo que o navegador diz
        if not ext:
            raise HTTPException(400, "A foto precisa ser uma imagem (JPG, PNG, WEBP ou GIF).")
        nome_foto = uuid.uuid4().hex + ext
        pasta = Path(s.UPLOAD_DIR)
        pasta.mkdir(parents=True, exist_ok=True)
        (pasta / nome_foto).write_bytes(conteudo)

    quando = agora()
    ch = Chamado(
        id=secrets.token_hex(4), protocolo=_protocolo(db, quando), data_abertura=quando,
        solicitante_email=u.email, gestor_email=u.gestor_email, gerente_email=u.gerente_email,
        categoria_id=cat.id, subcategoria_id=sub.id if sub else None, local=local[:300],
        descricao=descricao, quantidade=quantidade, foto=nome_foto, status=seq[0],
    )
    ch.categoria, ch.subcategoria = cat, sub
    db.add(ch)
    db.add(Historico(chamado_id=ch.id, data=quando, usuario_email=u.email, etapa="Abertura",
                     acao="Aberto", observacao=f"Status inicial: {seq[0]}"))
    db.commit()
    notificacao.disparar(db, ch, ["ABERTO", "RESPONSAVEL"], background)
    return {"id": ch.id, "protocolo": ch.protocolo, "status": ch.status}


# ------------------------------------------------------------------ ações

class AcaoIn(BaseModel):
    acao: str
    observacao: str = ""
    nota: int | None = None


@router.post("/chamados/{cid}/acao")
def executar(cid: str, dados: AcaoIn, background: BackgroundTasks,
             u: Usuario = Depends(usuario_atual), db: Session = Depends(get_db)):
    ch = _carregar(db, cid)
    acao = dados.acao.strip().lower()
    if acao not in fluxo.acoes(u, ch):
        raise HTTPException(403, "Esta ação não está disponível para você nesta etapa.")

    obs = (dados.observacao or "").strip()
    quando = agora()
    etapa = fluxo.NOME_ETAPA.get(ch.status, ch.status)
    emails: list[str] = []
    cc_extra: list[str] = []

    def hist(acao_txt, texto=None):
        db.add(Historico(chamado_id=ch.id, data=quando, usuario_email=u.email, etapa=etapa,
                         acao=acao_txt, observacao=texto or None))

    if acao == "aprovar":
        hist("Aprovado", obs)
        ch.status = fluxo.proximo_status(ch)
        emails = ["RESPONSAVEL"]
    elif acao == "reprovar":
        if not obs:
            raise HTTPException(400, "Informe o motivo da reprovação.")
        hist("Reprovado", obs)
        ch.status, ch.cancelado_por, ch.motivo_cancelamento, ch.data_fechamento = CANCELADO, u.email, obs, quando
        emails = ["CANCELADO"]
    elif acao == "aceitar":
        hist("Aceito", obs or "Execução pela equipe de Manutenção")
        ch.status = fluxo.proximo_status(ch)
        emails = ["RESPONSAVEL"]
    elif acao == "recusar":
        hist("Recusado", "Recusado pela Manutenção - enviado ao SST para contratação de terceiro"
             + (f". Motivo: {obs}" if obs else ""))
        ch.execucao_terceiro, ch.status = True, EM_EXECUCAO
        emails = ["RESPONSAVEL"]
    elif acao == "concluir":
        hist("Concluído", obs)
        ch.status, ch.obs_execucao, ch.concluido_por, ch.data_fechamento = CONCLUIDO, obs or None, u.email, quando
        emails = ["CONCLUIDO"]
    elif acao == "cancelar":
        cc_extra = fluxo.emails_responsaveis(db, ch)     # quem estava com o chamado fica sabendo
        hist("Cancelado pelo solicitante", obs)
        ch.status, ch.cancelado_por, ch.data_fechamento = CANCELADO, u.email, quando
        ch.motivo_cancelamento = "Cancelado pelo solicitante" + (f": {obs}" if obs else "")
        emails = ["CANCELADO"]
    elif acao == "avaliar":
        if not dados.nota or not 1 <= dados.nota <= 5:
            raise HTTPException(400, "Dê uma nota de 1 a 5.")
        etapa = "Avaliação"
        hist("Avaliado", f"Nota {dados.nota}" + (f" - {obs}" if obs else ""))
        ch.avaliacao_nota, ch.avaliacao_comentario = dados.nota, obs or None

    db.commit()
    if emails:
        notificacao.disparar(db, ch, emails, background, cc_extra)
    return {"ok": True, "status": ch.status}


# Mantido para o Admin reenviar um aviso que falhou
def reenviar(db: Session, ch: Chamado, background: BackgroundTasks) -> list[str]:
    if ch.status == CONCLUIDO:
        tipos = ["CONCLUIDO"]
    elif ch.status == CANCELADO:
        tipos = ["CANCELADO"]
    else:
        tipos = ["RESPONSAVEL"]
    notificacao.disparar(db, ch, tipos, background)
    return tipos
