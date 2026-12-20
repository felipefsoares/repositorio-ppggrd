from enum import StrEnum
from uuid import UUID

from pydantic import Field, ValidationInfo, field_validator

from app.shared.base_schema import SchemaBase


class Lista(StrEnum):
    """Listas gerenciáveis, identificadas pelo trecho do endereço."""

    tipos_producao = "tipos-producao"
    tematicas = "tematicas"
    linhas_pesquisa = "linhas-pesquisa"
    locais = "locais"
    tipos_produto = "tipos-produto"
    orientadores = "orientadores"


class ItemCreate(SchemaBase):
    nome: str = Field(min_length=1, max_length=200, description="Nome único na lista, sem diferenciar maiúsculas.")
    latitude: float | None = Field(default=None, ge=-90, le=90, description="Somente para locais de estudo.")
    longitude: float | None = Field(
        default=None, ge=-180, le=180, validate_default=True, description="Somente para locais de estudo."
    )

    @field_validator("longitude")
    @classmethod
    def _coordenadas_em_par(cls, valor: float | None, info: ValidationInfo) -> float | None:
        # Se a latitude já falhou, ela não está em info.data e o erro dela basta.
        if "latitude" in info.data and (info.data["latitude"] is None) != (valor is None):
            raise ValueError("Informe latitude e longitude juntas.")
        return valor


class ItemUpdate(ItemCreate):
    """Renomear; em locais, também as coordenadas (a ausência de coordenadas as remove)."""


class ItemPublicoResponse(SchemaBase):
    id: UUID
    nome: str


class ItemResponse(SchemaBase):
    id: UUID
    nome: str
    usos: int
    latitude: float | None = None
    longitude: float | None = None
    regra: str | None = None
    natureza: str | None = None
