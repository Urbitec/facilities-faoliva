from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

EQUIPES = ("SST", "TI", "Suprimentos", "Manutencao")

# Status do chamado (ordem do fluxo)
AG_SST = "Aguardando SST"
AG_GESTOR = "Aguardando Gestor"
AG_GERENCIA = "Aguardando Gerência"
AG_MANUTENCAO = "Aguardando Manutenção"
EM_EXECUCAO = "Em execução"
CONCLUIDO = "Concluído"
CANCELADO = "Cancelado"
STATUS_ABERTOS = (AG_SST, AG_GESTOR, AG_GERENCIA, AG_MANUTENCAO, EM_EXECUCAO)
STATUS_TODOS = STATUS_ABERTOS + (CONCLUIDO, CANCELADO)

QUANTIDADES = ("N/A",) + tuple(str(i) for i in range(1, 11))


class Usuario(Base):
    __tablename__ = "usuarios"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(190), unique=True, index=True)
    login: Mapped[str | None] = mapped_column(String(100), index=True)
    nome: Mapped[str] = mapped_column(String(200), default="")
    setor: Mapped[str] = mapped_column(String(200), default="")
    gestor_email: Mapped[str | None] = mapped_column(String(190))
    gerente_email: Mapped[str | None] = mapped_column(String(190))
    equipes: Mapped[str] = mapped_column(String(200), default="")   # "SST,TI"
    admin: Mapped[bool] = mapped_column(Boolean, default=False)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)
    manter: Mapped[bool] = mapped_column(Boolean, default=False)    # não inativar no sync do AD (terceiros)
    criado_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    ultimo_login: Mapped[datetime | None] = mapped_column(DateTime)

    @property
    def lista_equipes(self) -> list[str]:
        return [e.strip() for e in (self.equipes or "").split(",") if e.strip()]

    def tem_equipe(self, equipe: str) -> bool:
        return equipe.lower() in [e.lower() for e in self.lista_equipes]


class Categoria(Base):
    __tablename__ = "categorias"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nome: Mapped[str] = mapped_column(String(120), unique=True)
    descricao: Mapped[str] = mapped_column(String(300), default="")   # frase do card do catálogo
    exemplos: Mapped[str] = mapped_column(String(300), default="")
    aprov_sst: Mapped[bool] = mapped_column(Boolean, default=False)
    aprov_gestor: Mapped[bool] = mapped_column(Boolean, default=False)
    aprov_gerencia: Mapped[bool] = mapped_column(Boolean, default=False)
    aprov_manutencao: Mapped[bool] = mapped_column(Boolean, default=False)  # Geriel aceita/recusa
    equipe_execucao: Mapped[str] = mapped_column(String(40), default="SST")
    copia_email: Mapped[str] = mapped_column(String(500), default="")      # cópia em todos os avisos
    email_aprovacao: Mapped[str] = mapped_column(String(500), default="")  # aviso da etapa SST
    email_executor: Mapped[str] = mapped_column(String(500), default="")   # aviso de execução/manutenção
    ordem: Mapped[int] = mapped_column(Integer, default=0)
    ativa: Mapped[bool] = mapped_column(Boolean, default=True)

    subcategorias: Mapped[list["Subcategoria"]] = relationship(
        back_populates="categoria", order_by="Subcategoria.ordem")


class Subcategoria(Base):
    __tablename__ = "subcategorias"

    id: Mapped[str] = mapped_column(String(10), primary_key=True)          # SE01, MP05...
    categoria_id: Mapped[int] = mapped_column(ForeignKey("categorias.id"))
    nome: Mapped[str] = mapped_column(String(120))
    aprov_gerencia: Mapped[bool] = mapped_column(Boolean, default=False)   # Aquisição / Nova instalação
    ordem: Mapped[int] = mapped_column(Integer, default=0)
    ativa: Mapped[bool] = mapped_column(Boolean, default=True)

    categoria: Mapped[Categoria] = relationship(back_populates="subcategorias")


class Chamado(Base):
    __tablename__ = "chamados"

    id: Mapped[str] = mapped_column(String(12), primary_key=True)
    protocolo: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    data_abertura: Mapped[datetime] = mapped_column(DateTime, index=True)
    solicitante_email: Mapped[str] = mapped_column(String(190), index=True)
    gestor_email: Mapped[str | None] = mapped_column(String(190), index=True)
    gerente_email: Mapped[str | None] = mapped_column(String(190), index=True)
    categoria_id: Mapped[int] = mapped_column(ForeignKey("categorias.id"))
    subcategoria_id: Mapped[str | None] = mapped_column(ForeignKey("subcategorias.id"))
    local: Mapped[str] = mapped_column(String(300))
    descricao: Mapped[str] = mapped_column(Text)
    quantidade: Mapped[str] = mapped_column(String(5), default="N/A")
    foto: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(40), index=True)
    execucao_terceiro: Mapped[bool] = mapped_column(Boolean, default=False)
    obs_execucao: Mapped[str | None] = mapped_column(Text)
    concluido_por: Mapped[str | None] = mapped_column(String(190))
    data_fechamento: Mapped[datetime | None] = mapped_column(DateTime)
    cancelado_por: Mapped[str | None] = mapped_column(String(190))
    motivo_cancelamento: Mapped[str | None] = mapped_column(Text)
    avaliacao_nota: Mapped[int | None] = mapped_column(Integer)
    avaliacao_comentario: Mapped[str | None] = mapped_column(Text)
    atualizado_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now)

    categoria: Mapped[Categoria] = relationship()
    subcategoria: Mapped[Subcategoria | None] = relationship()
    historico: Mapped[list["Historico"]] = relationship(
        back_populates="chamado", order_by="Historico.id", cascade="all, delete-orphan")


class Historico(Base):
    __tablename__ = "historico"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chamado_id: Mapped[str] = mapped_column(ForeignKey("chamados.id"), index=True)
    data: Mapped[datetime] = mapped_column(DateTime)
    usuario_email: Mapped[str] = mapped_column(String(190))
    etapa: Mapped[str] = mapped_column(String(40))
    acao: Mapped[str] = mapped_column(String(40))
    observacao: Mapped[str | None] = mapped_column(Text)

    chamado: Mapped[Chamado] = relationship(back_populates="historico")


class Config(Base):
    __tablename__ = "config"

    chave: Mapped[str] = mapped_column(String(60), primary_key=True)
    valor: Mapped[str] = mapped_column(String(1000), default="")


class Notificacao(Base):
    """Log de cada e-mail disparado (para conferir falhas e reenviar)."""
    __tablename__ = "notificacoes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chamado_id: Mapped[str] = mapped_column(String(12), index=True)
    tipo: Mapped[str] = mapped_column(String(20))
    para: Mapped[str] = mapped_column(String(1000))
    cc: Mapped[str] = mapped_column(String(1000), default="")
    ok: Mapped[bool] = mapped_column(Boolean, default=False)
    erro: Mapped[str | None] = mapped_column(Text)
    data: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
