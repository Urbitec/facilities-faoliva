"""Comandos de linha (rodar de dentro da pasta do sistema, com o venv ativo):

    python -m app.cli testar-login fulano     # testa o login no AD (pede a senha)
    python -m app.cli sync-ad                 # sincroniza usuários ativos do AD (usar no cron)
    python -m app.cli admin fulano@faoliva.com.br   # marca alguém como Admin
"""
import sys

from . import ad, seed
from .db import Base, SessionLocal, engine
from .models import Usuario


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 1
    Base.metadata.create_all(engine)
    db = SessionLocal()
    try:
        seed.popular(db)
        cmd = argv[0]
        if cmd == "sync-ad":
            print(ad.sincronizar(db, ad.listar_ad()))
        elif cmd == "testar-login" and len(argv) > 1:
            import getpass
            try:
                print(ad.autenticar(argv[1], getpass.getpass("Senha: ")))
            except ad.ErroLogin as exc:
                print("FALHOU:", exc)
                return 1
        elif cmd == "admin" and len(argv) > 1:
            email = argv[1].strip().lower()
            u = db.query(Usuario).filter(Usuario.email == email).first()
            if not u:
                u = Usuario(email=email, nome=email, ativo=True)
                db.add(u)
            u.admin = True
            db.commit()
            print(f"{email} agora é Admin.")
        else:
            print(__doc__)
            return 1
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
