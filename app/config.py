"""Configurações lidas do .env (ou variáveis de ambiente)."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Banco
    DATABASE_URL: str = "mysql+pymysql://chamados_app:SENHA@localhost/chamados?charset=utf8mb4"

    # Sessão
    SECRET_KEY: str = "troque-esta-chave"
    SESSION_HORAS: int = 12
    SESSION_INATIVO_MIN: int = 30   # desloga quem ficar parado
    COOKIE_SECURE: bool = True          # True quando estiver atrás do HTTPS do NPM

    # Endereço público (usado nos links dos e-mails)
    BASE_URL: str = "https://facilities.faoliva.com.br"

    # Login
    AUTH_MODE: str = "ldap"             # ldap | dev (dev = sem senha, SÓ para teste local)
    LDAP_URL: str = "ldap://grupo.local"
    LDAP_BIND_FORMAT: str = "{usuario}@grupo.local"   # como montar o login do bind
    LDAP_BASE_DN: str = "OU=FAOLIVA,OU=GRUPO ASTRA,DC=grupo,DC=local"
    LDAP_GRUPO_IGNORAR: str = "CN=GLPI_IGNORAR,OU=GRUPOS,OU=INFORMATICA,OU=FAOLIVA,OU=GRUPO ASTRA,DC=grupo,DC=local"
    # Conta de serviço (opcional) para o "Sincronizar com o AD" — pode ser a mesma do GLPI
    LDAP_SYNC_USUARIO: str = ""
    LDAP_SYNC_SENHA: str = ""

    # E-mails (Apps Script publicado como web app)
    EMAIL_WEBAPP_URL: str = ""
    EMAIL_WEBAPP_TOKEN: str = ""

    # Arquivos
    UPLOAD_DIR: str = "uploads"
    FOTO_MAX_MB: int = 8

    FUSO: str = "America/Sao_Paulo"


@lru_cache
def get_settings() -> Settings:
    return Settings()
