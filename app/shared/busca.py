"""Critérios e filtros de busca, sem depender de HTTP nem de SQL."""

from dataclasses import dataclass, field
from enum import StrEnum
from uuid import UUID


class Operador(StrEnum):
    e = "e"
    ou = "ou"
    nao = "nao"


class Campo(StrEnum):
    todos = "todos"
    titulo = "titulo"
    autoria = "autoria"
    orientacao = "orientacao"
    palavras_chave = "palavras_chave"
    resumo = "resumo"
    local = "local"
    produto = "produto"


class Ordem(StrEnum):
    recentes = "recentes"
    relevancia = "relevancia"
    titulo = "titulo"


@dataclass(frozen=True)
class Criterio:
    operador: Operador
    campo: Campo
    termo: str


@dataclass
class ParametrosBusca:
    criterios: list[Criterio] = field(default_factory=list)
    tematica_id: list[UUID] = field(default_factory=list)
    local_id: list[UUID] = field(default_factory=list)
    orientador_id: list[UUID] = field(default_factory=list)
    ordem: Ordem = Ordem.recentes


def criterios_de_texto_livre(q: str | None) -> list[Criterio]:
    """`q` equivale a `e:todos:<q>`; termo vazio é descartado."""
    termo = (q or "").strip()
    return [Criterio(Operador.e, Campo.todos, termo)] if termo else []


def tem_termo_positivo(parametros: ParametrosBusca) -> bool:
    return any(criterio.operador is not Operador.nao and criterio.termo.strip() for criterio in parametros.criterios)
