import os
import tempfile

import pytest

_tmp = tempfile.mkdtemp()
os.environ.update({
    "DATABASE_URL": f"sqlite:///{_tmp}/teste.db",
    "AUTH_MODE": "dev",
    "COOKIE_SECURE": "false",
    "UPLOAD_DIR": f"{_tmp}/uploads",
    "BASE_URL": "https://chamados.teste",
    "EMAIL_WEBAPP_TOKEN": "tok",
})

from fastapi.testclient import TestClient  # noqa: E402

from app import notificacao  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Usuario  # noqa: E402

ENVIADOS: list[dict] = []


@pytest.fixture(autouse=True)
def banco(monkeypatch):
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    ENVIADOS.clear()
    monkeypatch.setattr(notificacao, "enviar", lambda payload: ENVIADOS.append(payload))
    db = SessionLocal()
    pessoas = [
        ("colab@faoliva.com.br", "Colaborador", "gestor@faoliva.com.br", "gerente@faoliva.com.br", "", False),
        ("semgestor@faoliva.com.br", "Sem Gestor", None, None, "", False),
        ("gestor@faoliva.com.br", "Gestor", None, None, "", False),
        ("gerente@faoliva.com.br", "Gerente", None, None, "", False),
        ("ana.sst@faoliva.com.br", "Ana SST", None, None, "SST", False),
        ("geriel@faoliva.com.br", "Geriel", None, None, "Manutencao", False),
        ("supri@faoliva.com.br", "Suprimentos", None, None, "Suprimentos", False),
        ("ti@faoliva.com.br", "TI", None, None, "TI", False),
        ("admin@faoliva.com.br", "Admin", None, None, "", True),
    ]
    for email, nome, gest, ger, eq, adm in pessoas:
        db.add(Usuario(email=email, nome=nome, gestor_email=gest, gerente_email=ger, equipes=eq,
                       admin=adm, ativo=True))
    db.commit()
    db.close()
    yield


@pytest.fixture
def cliente():
    with TestClient(app) as c:
        yield c


def entrar(c: TestClient, email: str) -> TestClient:
    c.cookies.clear()
    r = c.post("/api/login", json={"usuario": email})
    assert r.status_code == 200, r.text
    return c


@pytest.fixture
def como(cliente):
    return lambda email: entrar(cliente, email)
