"""Dados iniciais (mesma configuração final do AppSheet, nov/2026).
Só insere o que ainda não existe — rodar de novo não sobrescreve ajustes feitos pela tela de Admin."""
from sqlalchemy.orm import Session

from .models import Categoria, Config, Subcategoria

SST = "sst@faoliva.com.br"
SUP = "suprimentos@faoliva.com.br"
MANUTENCAO = "manutencao.interna@faoliva.com.br"

CATEGORIAS = [
    # nome, exemplos, sst, gestor, gerencia, manutencao, equipe_exec, copia, email_aprov, email_exec, ordem
    ("Apoio de pé", "", True, False, False, False, "SST", "", SST, SST, 1),
    ("Apoio de monitor", "", True, False, False, False, "TI", "", SST, "ti@faoliva.com.br", 2),
    ("Serviços de escritório", "Persianas, cadeiras, mesas e mobílias",
     False, True, False, False, "Suprimentos", "", "", f"{SST}, {SUP}", 3),
    ("Manutenção predial", "Elétrica, hidráulica, edificações, divisórias",
     False, True, False, True, "Manutencao", "", "", MANUTENCAO, 4),
    ("Ar-condicionado", "PMOC, preventiva, preditiva, limpeza e avaliação do ar",
     False, True, False, False, "SST", SST, "", f"{SST}, {SUP}", 5),
    ("Limpeza e organização", "", False, False, False, False, "SST", "", "", SST, 6),
    ("Outros / Sugestões", "Pedidos que não se encaixam nas outras categorias, sugestões de melhoria",
     False, False, False, False, "SST", "", "", SST, 7),
]

SUBCATEGORIAS = [
    ("SE01", "Serviços de escritório", "Manutenção Persianas", False),
    ("SE02", "Serviços de escritório", "Manutenção Cadeiras", False),
    ("SE03", "Serviços de escritório", "Manutenção Mesas", False),
    ("SE04", "Serviços de escritório", "Manutenção Mobílias", False),
    ("SE05", "Serviços de escritório", "Aquisição Persianas", True),
    ("SE06", "Serviços de escritório", "Aquisição Cadeiras", True),
    ("SE07", "Serviços de escritório", "Aquisição Mesas", True),
    ("SE08", "Serviços de escritório", "Aquisição Mobílias", True),
    ("MP01", "Manutenção predial", "Manutenção Elétrica", False),
    ("MP02", "Manutenção predial", "Manutenção Hidráulica", False),
    ("MP03", "Manutenção predial", "Manutenção Edificações", False),
    ("MP04", "Manutenção predial", "Manutenção Divisórias", False),
    ("MP05", "Manutenção predial", "Nova instalação Elétrica", True),
    ("MP06", "Manutenção predial", "Nova instalação Hidráulica", True),
    ("MP07", "Manutenção predial", "Nova instalação Edificações", True),
    ("MP08", "Manutenção predial", "Nova instalação Divisórias", True),
    ("AC01", "Ar-condicionado", "Limpeza", False),
    ("AC02", "Ar-condicionado", "Manutenção", False),
    ("AC03", "Ar-condicionado", "Aquisição", True),
]

DESCRICOES = {
    "Apoio de pé": "Peça um apoio de pé para o seu posto de trabalho.",
    "Apoio de monitor": "Suporte ou ajuste de altura para o monitor.",
    "Serviços de escritório": "Conserto ou compra de mobília do escritório.",
    "Manutenção predial": "Reparos e novas instalações no prédio.",
    "Ar-condicionado": "Limpeza, manutenção ou compra de ar-condicionado.",
    "Limpeza e organização": "Limpeza ou organização de um ambiente.",
    "Outros / Sugestões": "Pedidos que não se encaixam nas outras categorias, ou sugestões de melhoria.",
}

CONFIGS = {
    "EMAIL_COPIA": "",   # cópia geral (aprovação, conclusão, reprovação)
    "EMAIL_SST": SST,    # quem é avisado quando a Manutenção recusa (terceiro)
}


USUARIOS_DEMO = [
    # e-mail, nome, setor, gestor, gerente, equipes, admin
    ("colaborador@teste.com", "Colaborador (solicitante)", "Obras", "gestor@teste.com", "gerente@teste.com", "", False),
    ("gestor@teste.com", "Gestor", "Obras", None, None, "", False),
    ("gerente@teste.com", "Gerente", "Diretoria", None, None, "", False),
    ("sst@teste.com", "SST", "Segurança do Trabalho", None, None, "SST", False),
    ("geriel@teste.com", "Geriel (Manutenção)", "Manutenção", None, None, "Manutencao", False),
    ("suprimentos@teste.com", "Suprimentos", "Suprimentos", None, None, "Suprimentos", False),
    ("ti@teste.com", "TI", "TI", None, None, "TI", False),
    ("admin@teste.com", "Admin", "TI", None, None, "TI", True),
]


def popular_demo(db: Session) -> None:
    """Só para teste local (AUTH_MODE=dev): um usuário de cada papel."""
    from .models import Usuario
    for email, nome, setor, gest, ger, eq, adm in USUARIOS_DEMO:
        if not db.query(Usuario).filter(Usuario.email == email).first():
            db.add(Usuario(email=email, nome=nome, setor=setor, gestor_email=gest, gerente_email=ger,
                           equipes=eq, admin=adm, ativo=True, manter=True))
    db.commit()


def popular(db: Session) -> None:
    cats = {c.nome: c for c in db.query(Categoria).all()}
    for (nome, ex, sst, gest, ger, man, eq, copia, aprov, execu, ordem) in CATEGORIAS:
        if nome in cats:
            continue
        c = Categoria(nome=nome, descricao=DESCRICOES.get(nome, ""), exemplos=ex, aprov_sst=sst, aprov_gestor=gest, aprov_gerencia=ger,
                      aprov_manutencao=man, equipe_execucao=eq, copia_email=copia,
                      email_aprovacao=aprov, email_executor=execu, ordem=ordem, ativa=True)
        db.add(c)
        cats[nome] = c
    db.flush()

    existentes = {s.id for s in db.query(Subcategoria.id).all()}
    for i, (sid, cat, nome, ger) in enumerate(SUBCATEGORIAS):
        if sid not in existentes:
            db.add(Subcategoria(id=sid, categoria_id=cats[cat].id, nome=nome,
                                aprov_gerencia=ger, ordem=i, ativa=True))

    for chave, valor in CONFIGS.items():
        if not db.get(Config, chave):
            db.add(Config(chave=chave, valor=valor))
    db.commit()
