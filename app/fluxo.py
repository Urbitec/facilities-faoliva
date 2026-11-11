"""Regras do fluxo do chamado.

Etapas possíveis, nesta ordem (cada categoria liga as que precisa):
    Aguardando SST → Aguardando Gestor → Aguardando Gerência → Aguardando Manutenção → Em execução → Concluído

- Gerência entra se a categoria OU a subcategoria (Aquisição / Nova instalação) pedir.
- Manutenção (Geriel) só aceita ou recusa. Recusou → Em execução com o SST, que contrata terceiro por fora.
- Qualquer etapa de aprovação pode reprovar (com motivo) → Cancelado.
"""
from sqlalchemy.orm import Session

from .models import (AG_GERENCIA, AG_GESTOR, AG_MANUTENCAO, AG_SST, CANCELADO, CONCLUIDO, EM_EXECUCAO,
                     Chamado, Config, Usuario)

ETAPAS_APROVACAO = (AG_SST, AG_GESTOR, AG_GERENCIA)

NOME_ETAPA = {
    AG_SST: "SST",
    AG_GESTOR: "Gestor",
    AG_GERENCIA: "Gerência",
    AG_MANUTENCAO: "Manutenção",
    EM_EXECUCAO: "Execução",
    CONCLUIDO: "Concluído",
    CANCELADO: "Cancelado",
}


def etapas(cat, sub) -> list[str]:
    seq = []
    if cat.aprov_sst:
        seq.append(AG_SST)
    if cat.aprov_gestor:
        seq.append(AG_GESTOR)
    if cat.aprov_gerencia or (sub is not None and sub.aprov_gerencia):
        seq.append(AG_GERENCIA)
    if cat.aprov_manutencao:
        seq.append(AG_MANUTENCAO)
    seq.append(EM_EXECUCAO)
    return seq


def proximo_status(ch: Chamado) -> str:
    seq = etapas(ch.categoria, ch.subcategoria)
    if ch.status not in seq:
        raise ValueError(f"Status {ch.status!r} não faz parte do fluxo desta categoria")
    i = seq.index(ch.status)
    return seq[i + 1] if i + 1 < len(seq) else CONCLUIDO


def equipe_executora(ch: Chamado) -> str:
    return "SST" if ch.execucao_terceiro else ch.categoria.equipe_execucao


def pode_agir(u: Usuario, ch: Chamado) -> bool:
    """Quem é responsável pela etapa atual."""
    if ch.status in (CONCLUIDO, CANCELADO):
        return False
    if u.admin:
        return True
    email = u.email.lower()
    if ch.status == AG_SST:
        return u.tem_equipe("SST")
    if ch.status == AG_GESTOR:
        return email == (ch.gestor_email or "").lower()
    if ch.status == AG_GERENCIA:
        return email == (ch.gerente_email or "").lower()
    if ch.status == AG_MANUTENCAO:
        return u.tem_equipe("Manutencao")
    if ch.status == EM_EXECUCAO:
        return u.tem_equipe(equipe_executora(ch))
    return False


def acoes(u: Usuario, ch: Chamado) -> list[str]:
    lista = []
    if pode_agir(u, ch):
        if ch.status in ETAPAS_APROVACAO:
            lista += ["aprovar", "reprovar"]
        elif ch.status == AG_MANUTENCAO:
            lista += ["aceitar", "recusar"]
        elif ch.status == EM_EXECUCAO:
            lista.append("concluir")
    eh_solicitante = u.email.lower() == ch.solicitante_email.lower()
    if eh_solicitante and ch.status in ETAPAS_APROVACAO + (AG_MANUTENCAO,):
        lista.append("cancelar")
    if eh_solicitante and ch.status == CONCLUIDO and ch.avaliacao_nota is None:
        lista.append("avaliar")
    return lista


def pode_ver_painel(u: Usuario) -> bool:
    return u.admin or bool(u.lista_equipes)


def pode_administrar(u: Usuario) -> bool:
    return u.admin or u.tem_equipe("SST")


def pode_ver(u: Usuario, ch: Chamado) -> bool:
    email = u.email.lower()
    return (
        pode_ver_painel(u)
        or email == ch.solicitante_email.lower()
        or email in ((ch.gestor_email or "").lower(), (ch.gerente_email or "").lower())
        or pode_agir(u, ch)
    )


# ------------------------------------------------------------------ e-mails

def split_emails(texto: str | None) -> list[str]:
    out = []
    for e in (texto or "").replace(";", ",").split(","):
        e = e.strip().lower()
        if e and "@" in e and e not in out:
            out.append(e)
    return out


def config(db: Session, chave: str, padrao: str = "") -> str:
    c = db.get(Config, chave)
    return c.valor if c and c.valor is not None else padrao


def _emails_equipe(db: Session, equipe: str) -> list[str]:
    return [u.email.lower() for u in db.query(Usuario).filter(Usuario.ativo.is_(True)).all()
            if u.tem_equipe(equipe)]


def emails_responsaveis(db: Session, ch: Chamado) -> list[str]:
    """Para quem vai o aviso da etapa atual (caixas oficiais por categoria)."""
    cat = ch.categoria
    if ch.status == AG_SST:
        return split_emails(cat.email_aprovacao) or _emails_equipe(db, "SST")
    if ch.status == AG_GESTOR:
        return split_emails(ch.gestor_email)
    if ch.status == AG_GERENCIA:
        return split_emails(ch.gerente_email)
    if ch.status == AG_MANUTENCAO:
        return split_emails(cat.email_executor) or _emails_equipe(db, "Manutencao")
    if ch.status == EM_EXECUCAO:
        if ch.execucao_terceiro:
            return split_emails(config(db, "EMAIL_SST")) or _emails_equipe(db, "SST")
        return split_emails(cat.email_executor) or _emails_equipe(db, cat.equipe_execucao)
    return []


def emails_copia(db: Session, ch: Chamado, para: list[str]) -> list[str]:
    todos = split_emails(config(db, "EMAIL_COPIA")) + split_emails(ch.categoria.copia_email)
    out = []
    for e in todos:
        if e not in para and e not in out:
            out.append(e)
    return out
