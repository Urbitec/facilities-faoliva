"""Testes das correções da revisão de segurança (nov/2026)."""
import pytest

from app import ad, main, routes_auth
from app.config import get_settings
from tests.conftest import entrar


def test_sst_nao_vira_admin_pelo_csv(como):
    c = como("ana.sst@faoliva.com.br")                      # SST administra, mas não é Admin
    csv = "Email,Nome,Admin\nana.sst@faoliva.com.br,Ana SST,TRUE\nnovo@faoliva.com.br,Novo,TRUE\n"
    r = c.post("/api/admin/importar-usuarios", files={"arquivo": ("u.csv", csv.encode(), "text/csv")})
    assert r.status_code == 200
    us = {u["email"]: u for u in c.get("/api/admin/usuarios").json()}
    assert us["ana.sst@faoliva.com.br"]["admin"] is False
    assert us["novo@faoliva.com.br"]["admin"] is False


def test_admin_ainda_define_admin_pelo_csv(como):
    c = como("admin@faoliva.com.br")
    csv = "Email,Nome,Admin\nti@faoliva.com.br,TI,TRUE\n"
    c.post("/api/admin/importar-usuarios", files={"arquivo": ("u.csv", csv.encode(), "text/csv")})
    us = {u["email"]: u for u in c.get("/api/admin/usuarios").json()}
    assert us["ti@faoliva.com.br"]["admin"] is True


def test_csv_vazio_nao_da_erro_500(como):
    c = como("admin@faoliva.com.br")
    r = c.post("/api/admin/importar-usuarios", files={"arquivo": ("u.csv", b"", "text/csv")})
    assert r.status_code == 400


def test_limite_de_tentativas_de_login(cliente, monkeypatch):
    monkeypatch.setattr(get_settings(), "AUTH_MODE", "ldap")
    routes_auth._falhas.clear()

    def senha_errada(usuario, senha):
        raise ad.ErroLogin("Usuário ou senha inválidos.")
    monkeypatch.setattr(ad, "autenticar", senha_errada)
    codigos = [cliente.post("/api/login", json={"usuario": "GRUPO\\Fulano", "senha": "x"}).status_code
               for _ in range(routes_auth.MAX_FALHAS_USUARIO + 1)]
    assert codigos[:-1] == [401] * routes_auth.MAX_FALHAS_USUARIO
    assert codigos[-1] == 429
    # mesmo com a senha certa, continua bloqueado na janela
    monkeypatch.setattr(ad, "autenticar", lambda u, s: ad.PessoaAD("fulano", "colab@faoliva.com.br", "Colab", ""))
    assert cliente.post("/api/login", json={"usuario": "fulano", "senha": "certa"}).status_code == 429
    # outro usuário não é afetado
    monkeypatch.setattr(ad, "autenticar", lambda u, s: ad.PessoaAD("gestor", "gestor@faoliva.com.br", "Gestor", ""))
    assert cliente.post("/api/login", json={"usuario": "gestor", "senha": "certa"}).status_code == 200
    routes_auth._falhas.clear()


def test_ad_fora_do_ar_nao_conta_tentativa(cliente, monkeypatch):
    monkeypatch.setattr(get_settings(), "AUTH_MODE", "ldap")
    routes_auth._falhas.clear()

    def ad_fora(usuario, senha):
        raise ad.ErroLogin("Não foi possível falar com o AD.", conta_tentativa=False)
    monkeypatch.setattr(ad, "autenticar", ad_fora)
    for _ in range(10):
        assert cliente.post("/api/login", json={"usuario": "fulano", "senha": "x"}).status_code == 401
    routes_auth._falhas.clear()


@pytest.mark.parametrize("modo,chave,banco,ok", [
    ("ldap", "", "mysql+pymysql://x", False),
    ("ldap", "troque-esta-chave", "mysql+pymysql://x", False),
    ("ldap", "k" * 48, "mysql+pymysql://x", True),
    ("dev", "", "mysql+pymysql://x", False),          # login sem senha no banco de produção
    ("dev", "", "sqlite:///teste.db", True),
    ("qualquer", "k" * 48, "mysql+pymysql://x", False),
])
def test_conferir_config(monkeypatch, modo, chave, banco, ok):
    s = get_settings()
    monkeypatch.setattr(s, "AUTH_MODE", modo)
    monkeypatch.setattr(s, "SECRET_KEY", chave)
    monkeypatch.setattr(s, "DATABASE_URL", banco)
    if ok:
        main.conferir_config()
    else:
        with pytest.raises(RuntimeError):
            main.conferir_config()


def test_foto_precisa_ser_imagem_de_verdade(como):
    c = como("colab@faoliva.com.br")
    cat = next(x["id"] for x in c.get("/api/categorias").json()["categorias"] if x["nome"] == "Limpeza e organização")
    falsa = c.post("/api/chamados", data={"categoria_id": cat, "local": "Copa", "descricao": "x"},
                   files={"foto": ("f.jpg", b"<html><script>alert(1)</script>", "image/jpeg")})
    assert falsa.status_code == 400
    png = c.post("/api/chamados", data={"categoria_id": cat, "local": "Copa", "descricao": "x"},
                 files={"foto": ("f.bin", b"\x89PNG\r\n\x1a\n" + b"0" * 20, "application/octet-stream")})
    assert png.status_code == 200
    d = c.get(f"/api/chamados/{png.json()['id']}").json()
    r = c.get(d["foto"])
    assert r.headers["content-type"] == "image/png"
    assert r.headers["x-content-type-options"] == "nosniff"


def test_cabecalhos_de_seguranca(cliente):
    r = cliente.get("/")
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["x-content-type-options"] == "nosniff"
