from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Configuração lida do ambiente. Único ponto da aplicação que lê variáveis de ambiente."""

    model_config = SettingsConfigDict(extra="ignore")

    database_url: SecretStr
    jwt_secret: SecretStr
    jwt_expira_minutos: int = Field(default=480, gt=0)
    cors_origins: Annotated[list[str], NoDecode] = []
    arquivos_dir: Path

    @field_validator("jwt_secret")
    @classmethod
    def _segredo_longo(cls, valor: SecretStr) -> SecretStr:
        if len(valor.get_secret_value()) < 32:
            raise ValueError("JWT_SECRET deve ter ao menos 32 caracteres.")
        return valor

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _separar_origens(cls, valor: object) -> object:
        if isinstance(valor, str):
            return [item.strip() for item in valor.split(",") if item.strip()]
        return valor


@lru_cache
def get_settings() -> Settings:
    return Settings()
