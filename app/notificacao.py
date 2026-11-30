"""Envio dos e-mails pelo Apps Script (publicado como web app).

O sistema monta todos os dados do chamado e manda em JSON; o script só desenha
o e-mail no padrão F A Oliva e envia pelo Gmail. Cada envio fica registrado na
tabela `notificacoes` (Admin → E-mails) para conferir falhas e reenviar.
"""
import base64
import io
import logging
from pathlib import Path

import httpx
from sqlalchemy.orm import Session

from . import fluxo
from .config import get_settings
from .db import SessionLocal
from .models import Chamado, Notificacao, Usuario

log = logging.getLogger("chamados.email")

TIPOS_COM_COPIA = ("RESPONSAVEL", "CONCLUIDO", "CANCELADO")

FOTO_EMAIL_LADO = 1024          # px do maior lado da foto no e-mail
FOTO_EMAIL_MAX_BYTES = 2 * 1024 * 1024   # sem Pillow: só manda o original se for até 2 MB


def _fmt(dt) -> str:
    return dt.strftime("%d/%m/%Y %H:%M") if dt else ""


def _nome(db: Session, email: str | None) -> str:
    if not email:
        return ""
    u = db.query(Usuario).filter(Usuario.email == email.lower()).first()
    return u.nome if u and u.nome else email


def foto_email(ch: Chamado) -> dict | None:
    """Foto do chamado reduzida e em base64 para ir embutida no e-mail. None se não houver/der erro."""
    if not ch.foto:
        return None
    caminho = Path(get_settings().UPLOAD_DIR) / ch.foto
    if not caminho.is_file():
        return None
    try:
        from PIL import Image, ImageOps   # reduz e converte para JPEG (WEBP/HEIC não abrem bem no Gmail)
        with Image.open(caminho) as img:
            img = ImageOps.exif_transpose(img).convert("RGB")   # corrige foto de celular "deitada"
            img.thumbnail((FOTO_EMAIL_LADO, FOTO_EMAIL_LADO))
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=75, optimize=True)
        dados, mime = buf.getvalue(), "image/jpeg"
    except ImportError:
        ext = caminho.suffix.lower()
        mime = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".gif": "image/gif"}.get(ext)
        if not mime or caminho.stat().st_size > FOTO_EMAIL_MAX_BYTES:
            return None
        dados = caminho.read_bytes()
    except Exception as exc:  # noqa: BLE001
        log.warning("Não foi possível preparar a foto do chamado %s para o e-mail: %s", ch.protocolo, exc)
        return None
    ext = ".jpg" if mime == "image/jpeg" else "." + mime.split("/")[1]
    return {"nome": "fotoChamado" + ext, "mime": mime, "b64": base64.b64encode(dados).decode()}


def montar(db: Session, ch: Chamado, tipo: str, cc_extra: list[str] | None = None,
           foto: dict | None = None) -> dict | None:
    """Monta o envio. Devolve None se não houver destinatário."""
    s = get_settings()
    if tipo == "RESPONSAVEL":
        para = fluxo.emails_responsaveis(db, ch)
    else:
        para = fluxo.split_emails(ch.solicitante_email)
    if not para:
        return None
    cc = fluxo.emails_copia(db, ch, para) if tipo in TIPOS_COM_COPIA else []
    for e in cc_extra or []:                 # ex.: quem estava com o chamado quando o solicitante cancelou
        if e not in para and e not in cc:
            cc.append(e)

    sol = db.query(Usuario).filter(Usuario.email == ch.solicitante_email.lower()).first()
    base = s.BASE_URL.rstrip("/")
    return {
        "token": s.EMAIL_WEBAPP_TOKEN,
        "tipo": tipo,
        "para": para,
        "cc": cc,
        "linkChamado": f"{base}/#/chamado/{ch.id}",
        "linkAvaliar": f"{base}/#/chamado/{ch.id}/avaliar" if tipo == "CONCLUIDO" else "",
        "foto": foto,
        "chamado": {
            "id": ch.id,
            "protocolo": ch.protocolo,
            "abertura": _fmt(ch.data_abertura),
            "solicitanteNome": (sol.nome if sol and sol.nome else ch.solicitante_email),
            "solicitanteSetor": sol.setor if sol else "",
            "categoria": ch.categoria.nome,
            "subcategoria": ch.subcategoria.nome if ch.subcategoria else "",
            "local": ch.local,
            "descricao": ch.descricao,
            "quantidade": "" if ch.quantidade in (None, "", "N/A") else ch.quantidade,
            "status": ch.status,
            "terceiro": bool(ch.execucao_terceiro),
            "obsExecucao": ch.obs_execucao or "",
            "concluidoPor": _nome(db, ch.concluido_por),
            "canceladoPor": _nome(db, ch.cancelado_por),
            "canceladoPeloSolicitante": bool(ch.cancelado_por)
                                        and ch.cancelado_por.lower() == ch.solicitante_email.lower(),
            "motivo": ch.motivo_cancelamento or "",
            "fechamento": _fmt(ch.data_fechamento),
        },
    }


def enviar(payload: dict) -> None:
    """Roda em segundo plano (BackgroundTasks). Nunca levanta exceção."""
    s = get_settings()
    reg = Notificacao(chamado_id=payload["chamado"]["id"], tipo=payload["tipo"],
                      para=", ".join(payload["para"]), cc=", ".join(payload["cc"]))
    try:
        if not s.EMAIL_WEBAPP_URL:
            raise RuntimeError("EMAIL_WEBAPP_URL não configurado no .env")
        # O web app do Apps Script responde 302 → googleusercontent; follow_redirects resolve.
        r = httpx.post(s.EMAIL_WEBAPP_URL, json=payload, timeout=30, follow_redirects=True)
        r.raise_for_status()
        try:
            resp = r.json()
        except ValueError:
            raise RuntimeError(f"Resposta inesperada do Apps Script: {r.text[:300]}")
        if not resp.get("ok"):
            raise RuntimeError(resp.get("erro") or "Apps Script devolveu ok=false")
        reg.ok = True
    except Exception as exc:  # noqa: BLE001
        reg.ok = False
        reg.erro = str(exc)[:2000]
        log.warning("Falha no e-mail %s do chamado %s: %s", payload["tipo"], payload["chamado"]["protocolo"], exc)
    db = SessionLocal()
    try:
        db.add(reg)
        db.commit()
    finally:
        db.close()


def disparar(db: Session, ch: Chamado, tipos: list[str], background, cc_extra: list[str] | None = None) -> None:
    foto = foto_email(ch) if tipos else None    # prepara uma vez só para todos os e-mails do disparo
    for tipo in tipos:
        payload = montar(db, ch, tipo, cc_extra, foto)
        if payload:
            background.add_task(enviar, payload)
