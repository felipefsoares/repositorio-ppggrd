from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Query

from app.shared.base_schema import SchemaBase


@dataclass
class ParametrosPaginacao:
    """Uso: `Annotated[ParametrosPaginacao, Depends()]`."""

    pagina: Annotated[int, Query(ge=1, description="Número da página, a partir de 1.")] = 1
    tamanho: Annotated[int, Query(ge=1, le=100, description="Itens por página (máximo 100).")] = 10

    @property
    def offset(self) -> int:
        return (self.pagina - 1) * self.tamanho


class Pagina[T](SchemaBase):
    itens: list[T]
    total: int
    pagina: int
    tamanho: int


class CriterioResponse(SchemaBase):
    operador: str
    campo: str
    termo: str


class PaginaBusca[T](Pagina[T]):
    """Página de resultados de busca, com os critérios e filtros aplicados."""

    criterios: list[CriterioResponse]
    filtros: dict[str, Any]
