"""Login e sincronização com o Active Directory (grupo.local)."""
from dataclasses import dataclass
from datetime import datetime

from ldap3 import ALL_ATTRIBUTES, SUBTREE, Connection, Server  # noqa: F401
from ldap3.core.exceptions import LDAPBindError, LDAPException
from ldap3.utils.conv import escape_filter_chars
from sqlalchemy.orm import Session

from .config import get_settings
from .models import Usuario

ATRIBUTOS = ["sAMAccountName", "mail", "displayName", "department"]


class ErroLogin(Exception):
    def __init__(self, msg: str, conta_tentativa: bool = True):
        super().__init__(msg)
        self.conta_tentativa = conta_tentativa   # False quando a culpa é do AD fora do ar, não da senha


@dataclass
class PessoaAD:
    login: str
    email: str
    nome: str
    setor: str


def _filtro(extra: str) -> str:
    s = get_settings()
    partes = ["(objectClass=user)", "(objectCategory=person)",
              "(!(userAccountControl:1.2.840.113556.1.4.803:=2))"]   # só contas ativas
    if s.LDAP_GRUPO_IGNORAR:
        partes.append(f"(!(memberOf={s.LDAP_GRUPO_IGNORAR}))")
    return "(&" + "".join(partes) + extra + ")"


def _pessoa(entry) -> PessoaAD | None:
    def v(attr):
        val = entry[attr].value if attr in entry else None
        return str(val).strip() if val else ""
    email = v("mail").lower()
    if not email:
        return None
    return PessoaAD(login=v("sAMAccountName"), email=email, nome=v("displayName"), setor=v("department"))


def _limpar_login(usuario: str) -> str:
    usuario = usuario.strip()
    if "\\" in usuario:                       # GRUPO\fulano
        usuario = usuario.split("\\", 1)[1]
    if "@" in usuario:                        # fulano@faoliva.com.br
        usuario = usuario.split("@", 1)[0]
    return usuario


def autenticar(usuario: str, senha: str) -> PessoaAD:
    """Faz bind com a senha da própria pessoa e lê os dados dela no AD."""
    s = get_settings()
    login = _limpar_login(usuario)
    if not login or not senha:
        raise ErroLogin("Informe usuário e senha.")
    server = Server(s.LDAP_URL, connect_timeout=8)
    try:
        conn = Connection(server, user=s.LDAP_BIND_FORMAT.format(usuario=login), password=senha,
                          auto_bind=True, receive_timeout=15)
    except LDAPBindError:
        raise ErroLogin("Usuário ou senha inválidos.")
    except LDAPException as exc:
        raise ErroLogin(f"Não foi possível falar com o AD ({exc.__class__.__name__}).", conta_tentativa=False)
    try:
        try:
            conn.search(s.LDAP_BASE_DN, _filtro(f"(sAMAccountName={escape_filter_chars(login)})"),
                        SUBTREE, attributes=ATRIBUTOS)
        except LDAPException as exc:
            raise ErroLogin(f"Erro ao consultar o AD ({exc.__class__.__name__}).", conta_tentativa=False)
        if not conn.entries:
            raise ErroLogin("Seu usuário não tem acesso a este sistema. Procure o TI.")
        pessoa = _pessoa(conn.entries[0])
        if not pessoa:
            raise ErroLogin("Seu usuário está sem e-mail no AD. Procure o TI.")
        return pessoa
    finally:
        conn.unbind()


def gravar_login(db: Session, p: PessoaAD) -> Usuario:
    """Cria/atualiza o usuário no primeiro acesso. Nunca mexe em gestor, gerente, equipes e admin."""
    u = db.query(Usuario).filter(Usuario.email == p.email).first()
    if not u:
        u = Usuario(email=p.email, equipes="", admin=False)
        db.add(u)
    u.login = p.login or u.login
    u.nome = p.nome or u.nome or p.email
    u.setor = p.setor or u.setor or ""
    u.ativo = True
    u.ultimo_login = datetime.now()
    db.commit()
    return u


def listar_ad() -> list[PessoaAD]:
    """Lista todos os usuários ativos (precisa da conta de serviço no .env)."""
    s = get_settings()
    if not s.LDAP_SYNC_USUARIO:
        raise RuntimeError("Configure LDAP_SYNC_USUARIO e LDAP_SYNC_SENHA no .env para sincronizar com o AD.")
    conn = Connection(Server(s.LDAP_URL, connect_timeout=8), user=s.LDAP_SYNC_USUARIO,
                      password=s.LDAP_SYNC_SENHA, auto_bind=True, receive_timeout=30)
    try:
        pessoas = []
        gen = conn.extend.standard.paged_search(s.LDAP_BASE_DN, _filtro(""), SUBTREE,
                                                attributes=ATRIBUTOS, paged_size=500, generator=True)
        for item in gen:
            if item.get("type") != "searchResEntry":
                continue
            attrs = item["attributes"]

            def a(k):
                val = attrs.get(k)
                if isinstance(val, list):
                    val = val[0] if val else ""
                return str(val or "").strip()
            email = a("mail").lower()
            if email:
                pessoas.append(PessoaAD(a("sAMAccountName"), email, a("displayName"), a("department")))
        return pessoas
    finally:
        conn.unbind()


def sincronizar(db: Session, pessoas: list[PessoaAD], minimo: int = 20) -> dict:
    """Ativos no AD entram/atualizam; quem sumiu do AD fica inativo (não apaga, preserva o histórico).
    Usuários com 'manter' marcado (terceiros cadastrados à mão) não são inativados."""
    if len(pessoas) < minimo:
        raise RuntimeError(f"O AD devolveu só {len(pessoas)} usuários. Sincronização cancelada por segurança.")
    por_email = {p.email: p for p in pessoas}
    novos = atualizados = inativados = 0
    existentes = {u.email.lower(): u for u in db.query(Usuario).all()}
    for email, p in por_email.items():
        u = existentes.get(email)
        if not u:
            db.add(Usuario(email=email, login=p.login, nome=p.nome or email, setor=p.setor, ativo=True))
            novos += 1
        else:
            u.login, u.nome, u.setor = p.login or u.login, p.nome or u.nome, p.setor or u.setor
            if not u.ativo:
                u.ativo = True
            atualizados += 1
    for email, u in existentes.items():
        if email not in por_email and u.ativo and not u.manter:
            u.ativo = False
            inativados += 1
    db.commit()
    return {"ad": len(pessoas), "novos": novos, "atualizados": atualizados, "inativados": inativados}
