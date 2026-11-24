from app import ad
from app.db import SessionLocal
from app.models import Usuario

from .conftest import ENVIADOS


def cat_id(c, nome):
    return next(x["id"] for x in c.get("/api/categorias").json()["categorias"] if x["nome"] == nome)


def abrir(c, categoria, sub="", **extra):
    dados = {"categoria_id": cat_id(c, categoria), "subcategoria_id": sub,
             "local": "2º andar", "descricao": "Teste", **extra}
    return c.post("/api/chamados", data=dados)


def agir(c, cid, acao, obs="", nota=None):
    return c.post(f"/api/chamados/{cid}/acao", json={"acao": acao, "observacao": obs, "nota": nota})


def ultimo(tipo):
    return [p for p in ENVIADOS if p["tipo"] == tipo][-1]


def test_manutencao_predial_conserto_completo(como):
    c = como("colab@faoliva.com.br")
    r = abrir(c, "Manutenção predial", "MP03")
    assert r.status_code == 200, r.text
    cid = r.json()["id"]
    assert r.json()["status"] == "Aguardando Gestor"
    assert r.json()["protocolo"].startswith("CH-")
    assert ultimo("ABERTO")["para"] == ["colab@faoliva.com.br"]
    assert ultimo("RESPONSAVEL")["para"] == ["gestor@faoliva.com.br"]
    assert ultimo("RESPONSAVEL")["linkChamado"] == f"https://chamados.teste/#/chamado/{cid}"

    assert agir(c, cid, "aprovar").status_code == 403          # solicitante não aprova

    c = como("gestor@faoliva.com.br")
    assert "aprovar" in c.get(f"/api/chamados/{cid}").json()["acoes"]
    assert agir(c, cid, "aprovar").json()["status"] == "Aguardando Manutenção"   # conserto: sem gerência
    assert ultimo("RESPONSAVEL")["para"] == ["manutencao.interna@faoliva.com.br"]

    c = como("geriel@faoliva.com.br")
    assert c.get(f"/api/chamados/{cid}").json()["acoes"] == ["aceitar", "recusar"]   # sem "reprovar"
    assert agir(c, cid, "aceitar").json()["status"] == "Em execução"
    assert agir(c, cid, "concluir", "Piso refixado").json()["status"] == "Concluído"
    env = ultimo("CONCLUIDO")
    assert env["para"] == ["colab@faoliva.com.br"]
    assert env["linkAvaliar"].endswith(f"/chamado/{cid}/avaliar")
    assert env["chamado"]["obsExecucao"] == "Piso refixado"

    c = como("colab@faoliva.com.br")
    assert agir(c, cid, "avaliar", nota=7).status_code == 400
    assert agir(c, cid, "avaliar", "Ótimo", nota=5).status_code == 200
    d = c.get(f"/api/chamados/{cid}").json()
    assert d["avaliacao_nota"] == 5 and "avaliar" not in d["acoes"]
    assert [h["acao"] for h in d["historico"]] == ["Aberto", "Aprovado", "Aceito", "Concluído", "Avaliado"]
    assert [e["estado"] for e in d["etapas"]] == ["feito", "feito", "feito"]


def test_nova_instalacao_passa_pela_gerencia_e_recusa_vai_ao_sst(como):
    c = como("colab@faoliva.com.br")
    cid = abrir(c, "Manutenção predial", "MP05").json()["id"]
    agir(como("gestor@faoliva.com.br"), cid, "aprovar")
    assert ultimo("RESPONSAVEL")["para"] == ["gerente@faoliva.com.br"]
    assert agir(como("gerente@faoliva.com.br"), cid, "aprovar").json()["status"] == "Aguardando Manutenção"

    c = como("geriel@faoliva.com.br")
    assert agir(c, cid, "recusar", "Sem equipe").json()["status"] == "Em execução"
    env = ultimo("RESPONSAVEL")
    assert env["para"] == ["sst@faoliva.com.br"] and env["chamado"]["terceiro"] is True
    assert agir(c, cid, "concluir").status_code == 403         # agora é do SST

    c = como("ana.sst@faoliva.com.br")
    assert agir(c, cid, "concluir", "Terceiro executou").json()["status"] == "Concluído"


def test_gerente_trocado_no_cadastro_vale_para_o_proximo_chamado(como):
    """O bug do AppSheet: o chamado pegava o gerente antigo."""
    db = SessionLocal()
    u = db.query(Usuario).filter_by(email="colab@faoliva.com.br").one()
    u.gerente_email = "novo.gerente@faoliva.com.br"
    db.commit()
    db.close()
    c = como("colab@faoliva.com.br")
    cid = abrir(c, "Serviços de escritório", "SE06").json()["id"]   # aquisição → gerência
    agir(como("gestor@faoliva.com.br"), cid, "aprovar")
    assert ultimo("RESPONSAVEL")["para"] == ["novo.gerente@faoliva.com.br"]


def test_sem_gestor_bloqueia_so_categorias_que_precisam(como):
    c = como("semgestor@faoliva.com.br")
    r = abrir(c, "Manutenção predial", "MP01")
    assert r.status_code == 400 and "gestor" in r.json()["detail"]
    assert abrir(c, "Apoio de pé").json()["status"] == "Aguardando SST"


def test_subcategoria_obrigatoria_e_da_mesma_categoria(como):
    c = como("colab@faoliva.com.br")
    assert abrir(c, "Manutenção predial").status_code == 400
    assert abrir(c, "Manutenção predial", "SE01").status_code == 400


def test_reprovar_exige_motivo_e_cancela(como):
    cid = abrir(como("colab@faoliva.com.br"), "Serviços de escritório", "SE02").json()["id"]
    c = como("gestor@faoliva.com.br")
    assert agir(c, cid, "reprovar").status_code == 400
    assert agir(c, cid, "reprovar", "Não é prioridade").json()["status"] == "Cancelado"
    env = ultimo("CANCELADO")
    assert env["para"] == ["colab@faoliva.com.br"] and env["chamado"]["motivo"] == "Não é prioridade"
    assert env["chamado"]["canceladoPeloSolicitante"] is False
    assert agir(c, cid, "aprovar").status_code == 403


def test_servicos_escritorio_manutencao_vai_direto_para_suprimentos(como):
    cid = abrir(como("colab@faoliva.com.br"), "Serviços de escritório", "SE01").json()["id"]
    assert agir(como("gestor@faoliva.com.br"), cid, "aprovar").json()["status"] == "Em execução"
    assert ultimo("RESPONSAVEL")["para"] == ["sst@faoliva.com.br", "suprimentos@faoliva.com.br"]
    assert agir(como("supri@faoliva.com.br"), cid, "concluir").json()["status"] == "Concluído"


def test_ar_condicionado_copia_sst(como):
    cid = abrir(como("colab@faoliva.com.br"), "Ar-condicionado", "AC01").json()["id"]
    env = ultimo("RESPONSAVEL")
    assert env["para"] == ["gestor@faoliva.com.br"] and env["cc"] == ["sst@faoliva.com.br"]
    assert agir(como("gestor@faoliva.com.br"), cid, "aprovar").json()["status"] == "Em execução"
    env = ultimo("RESPONSAVEL")
    assert env["para"] == ["sst@faoliva.com.br", "suprimentos@faoliva.com.br"] and env["cc"] == []
    assert agir(como("ana.sst@faoliva.com.br"), cid, "concluir").status_code == 200


def test_ar_condicionado_aquisicao_pede_gerencia(como):
    cid = abrir(como("colab@faoliva.com.br"), "Ar-condicionado", "AC03").json()["id"]
    assert agir(como("gestor@faoliva.com.br"), cid, "aprovar").json()["status"] == "Aguardando Gerência"


def test_limpeza_sem_aprovacao_e_apoio_monitor(como):
    c = como("colab@faoliva.com.br")
    assert abrir(c, "Limpeza e organização").json()["status"] == "Em execução"
    cid = abrir(c, "Apoio de monitor").json()["id"]
    assert ultimo("RESPONSAVEL")["para"] == ["sst@faoliva.com.br"]
    assert agir(como("ana.sst@faoliva.com.br"), cid, "aprovar").json()["status"] == "Em execução"
    assert ultimo("RESPONSAVEL")["para"] == ["ti@faoliva.com.br"]
    assert agir(como("ti@faoliva.com.br"), cid, "concluir").status_code == 200


def test_solicitante_cancela_antes_da_execucao(como):
    c = como("colab@faoliva.com.br")
    cid = abrir(c, "Manutenção predial", "MP02").json()["id"]
    assert agir(c, cid, "cancelar", "Abri errado").json()["status"] == "Cancelado"
    env = ultimo("CANCELADO")
    assert env["para"] == ["colab@faoliva.com.br"]
    assert "gestor@faoliva.com.br" in env["cc"]                 # estava com o gestor: ele fica sabendo
    assert env["chamado"]["canceladoPeloSolicitante"] is True
    assert env["chamado"]["motivo"] == "Cancelado pelo solicitante: Abri errado"


def test_visibilidade_e_listas(como):
    cid = abrir(como("colab@faoliva.com.br"), "Manutenção predial", "MP03").json()["id"]
    c = como("gerente@faoliva.com.br")      # ainda não é a vez dele, mas é o gerente do chamado
    assert c.get(f"/api/chamados/{cid}").status_code == 200
    c = como("semgestor@faoliva.com.br")
    assert c.get(f"/api/chamados/{cid}").status_code == 403
    assert c.get("/api/chamados?escopo=painel").status_code == 403
    assert c.get("/api/chamados?escopo=meus").json() == []
    c = como("gestor@faoliva.com.br")
    assert [x["id"] for x in c.get("/api/chamados?escopo=pendencias").json()] == [cid]
    assert c.get("/api/me").json()["pendencias"] == 1
    c = como("ti@faoliva.com.br")
    assert len(c.get("/api/chamados?escopo=painel").json()) == 1
    assert len(c.get("/api/chamados?escopo=todos&q=CH-").json()) == 1


def test_foto(como):
    c = como("colab@faoliva.com.br")
    r = c.post("/api/chamados", data={"categoria_id": cat_id(c, "Limpeza e organização"),
                                      "local": "Copa", "descricao": "Sujeira"},
               files={"foto": ("f.jpg", b"\xff\xd8\xff\xe0fakejpeg", "image/jpeg")})
    cid = r.json()["id"]
    d = c.get(f"/api/chamados/{cid}").json()
    assert c.get(d["foto"]).content.startswith(b"\xff\xd8")
    r = c.post("/api/chamados", data={"categoria_id": cat_id(c, "Limpeza e organização"),
                                      "local": "Copa", "descricao": "x"},
               files={"foto": ("f.txt", b"oi", "text/plain")})
    assert r.status_code == 400


def test_email_copia_geral(como):
    c = como("admin@faoliva.com.br")
    assert c.put("/api/admin/config", json={"EMAIL_COPIA": "Chefe@faoliva.com.br; x"}).status_code == 200
    abrir(como("colab@faoliva.com.br"), "Manutenção predial", "MP03")
    assert ultimo("RESPONSAVEL")["cc"] == ["chefe@faoliva.com.br"]
    assert ultimo("ABERTO")["cc"] == []


def test_admin_permissoes_e_edicao(como):
    c = como("colab@faoliva.com.br")
    assert c.get("/api/admin/usuarios").status_code == 403
    c = como("ana.sst@faoliva.com.br")                 # SST administra
    uid = next(u["id"] for u in c.get("/api/admin/usuarios?q=Sem").json())
    r = c.patch(f"/api/admin/usuarios/{uid}", json={"gestor_email": " Gestor@FAOLIVA.com.br ",
                                                    "equipes": ["ti", "xyz"]})
    assert r.json()["gestor_email"] == "gestor@faoliva.com.br" and r.json()["equipes"] == ["TI"]
    assert c.patch(f"/api/admin/usuarios/{uid}", json={"admin": True}).status_code == 403
    assert como("admin@faoliva.com.br").patch(f"/api/admin/usuarios/{uid}",
                                              json={"admin": True}).json()["admin"] is True


def test_importar_csv_do_appsheet(como):
    c = como("admin@faoliva.com.br")
    csv = ("Email,Nome,Setor,Gestor_Email,Gerente_Email,Ativo,Equipes,Admin\n"
           "novo@faoliva.com.br,Novo,Obra,gestor@faoliva.com.br,gerente@faoliva.com.br,TRUE,\"SST , TI\",FALSE\n"
           "semgestor@faoliva.com.br,,,gestor@faoliva.com.br,,TRUE,,\n")
    r = c.post("/api/admin/importar-usuarios", files={"arquivo": ("u.csv", csv.encode(), "text/csv")})
    assert r.json() == {"novos": 1, "atualizados": 1}
    us = {u["email"]: u for u in c.get("/api/admin/usuarios").json()}
    assert us["novo@faoliva.com.br"]["equipes"] == ["SST", "TI"]
    assert us["semgestor@faoliva.com.br"]["gestor_email"] == "gestor@faoliva.com.br"


def test_sync_ad_inativa_ausentes_e_respeita_manter():
    db = SessionLocal()
    db.add(Usuario(email="terceiro@x.com", nome="Terceiro", ativo=True, manter=True))
    db.commit()
    pessoas = [ad.PessoaAD(f"u{i}", f"u{i}@faoliva.com.br", f"U{i}", "") for i in range(20)]
    pessoas.append(ad.PessoaAD("colab", "colab@faoliva.com.br", "Colaborador Novo Nome", "Obra"))
    res = ad.sincronizar(db, pessoas)
    assert res["novos"] == 20 and res["atualizados"] == 1
    ativos = {u.email for u in db.query(Usuario).filter_by(ativo=True)}
    assert "colab@faoliva.com.br" in ativos and "terceiro@x.com" in ativos
    assert "gestor@faoliva.com.br" not in ativos
    colab = db.query(Usuario).filter_by(email="colab@faoliva.com.br").one()
    assert colab.gestor_email == "gestor@faoliva.com.br" and colab.nome == "Colaborador Novo Nome"
    try:
        ad.sincronizar(db, pessoas[:3])
        raise AssertionError("deveria travar")
    except RuntimeError:
        pass
    db.close()
