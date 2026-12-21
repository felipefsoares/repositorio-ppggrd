"""Critérios e filtros de busca, e a dependência FastAPI que os lê da query string."""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Annotated, Any
from uuid import UUID

from fastapi import Query

from app.core.exceptions import ErroCampo, ValidacaoError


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
    ano_inicial: int | None = None
    ano_final: int | None = None
    ano: list[int] = field(default_factory=list)
    tipo_producao_id: list[UUID] = field(default_factory=list)
    tematica_id: list[UUID] = field(default_factory=list)
    linha_pesquisa_id: list[UUID] = field(default_factory=list)
    orientador_id: list[UUID] = field(default_factory=list)
    local_id: list[UUID] = field(default_factory=list)
    tipo_produto_id: list[UUID] = field(default_factory=list)
    com_produto: bool = False
    com_coordenadas: bool = False
    ordem: Ordem = Ordem.recentes

    def filtros_aplicados(self) -> dict[str, Any]:
        """Período e filtros informados, para devolver junto com os resultados."""
        valores = {
            "ano_inicial": self.ano_inicial,
            "ano_final": self.ano_final,
            "ano": self.ano,
            "tipo_producao_id": self.tipo_producao_id,
            "tematica_id": self.tematica_id,
            "linha_pesquisa_id": self.linha_pesquisa_id,
            "orientador_id": self.orientador_id,
            "local_id": self.local_id,
            "tipo_produto_id": self.tipo_produto_id,
            "com_produto": self.com_produto,
            "com_coordenadas": self.com_coordenadas,
        }
        return {nome: valor for nome, valor in valores.items() if valor not in (None, False, [])}


def criterios_de_texto_livre(q: str | None) -> list[Criterio]:
    """`q` equivale a `e:todos:<q>`; termo vazio é descartado."""
    termo = (q or "").strip()
    return [Criterio(Operador.e, Campo.todos, termo)] if termo else []


def tem_termo_positivo(parametros: ParametrosBusca) -> bool:
    return any(criterio.operador is not Operador.nao and criterio.termo.strip() for criterio in parametros.criterios)


def _ler_criterio(posicao: int, texto: str, erros: list[ErroCampo]) -> Criterio | None:
    """`<operador>:<campo>:<termo>`; o termo pode conter `:`. Termo vazio é descartado sem erro."""
    campo_erro = f"criterio.{posicao}"
    partes = texto.split(":", 2)
    if len(partes) != 3:
        erros.append(ErroCampo(campo_erro, "Use o formato operador:campo:termo."))
        return None
    operador_texto, campo_texto, termo = (parte.strip() for parte in partes)
    try:
        operador = Operador(operador_texto.lower())
    except ValueError:
        erros.append(ErroCampo(campo_erro, "Operador inválido. Use e, ou ou nao."))
        return None
    try:
        campo = Campo(campo_texto.lower())
    except ValueError:
        validos = ", ".join(item.value for item in Campo)
        erros.append(ErroCampo(campo_erro, f"Campo inválido. Use um destes: {validos}."))
        return None
    return Criterio(operador, campo, termo) if termo else None


def parametros_busca(
    q: Annotated[str | None, Query(max_length=200, description="Texto livre; equivale a `e:todos:<q>`.")] = None,
    criterio: Annotated[
        list[str] | None,
        Query(description="`<operador>:<campo>:<termo>`, repetível. Operadores: e, ou, nao."),
    ] = None,
    ano_inicial: Annotated[int | None, Query(description="Início do período, inclusive.")] = None,
    ano_final: Annotated[int | None, Query(description="Fim do período, inclusive.")] = None,
    ano: Annotated[list[int] | None, Query(description="Ano de publicação.")] = None,
    tipo_producao_id: Annotated[list[UUID] | None, Query(description="Tipo de produção.")] = None,
    tematica_id: Annotated[list[UUID] | None, Query(description="Temática principal ou secundária.")] = None,
    linha_pesquisa_id: Annotated[list[UUID] | None, Query(description="Linha de pesquisa.")] = None,
    orientador_id: Annotated[list[UUID] | None, Query(description="Orientação.")] = None,
    local_id: Annotated[list[UUID] | None, Query(description="Local de estudo.")] = None,
    tipo_produto_id: Annotated[list[UUID] | None, Query(description="Tipo de produto anexado.")] = None,
    com_produto: Annotated[bool, Query(description="Só trabalhos com produto.")] = False,
    com_coordenadas: Annotated[bool, Query(description="Só trabalhos com coordenadas (lista do mapa).")] = False,
    ordem: Annotated[Ordem, Query(description="Ordenação.")] = Ordem.recentes,
) -> ParametrosBusca:
    erros: list[ErroCampo] = []
    criterios = criterios_de_texto_livre(q)
    for posicao, texto in enumerate(criterio or []):
        lido = _ler_criterio(posicao, texto, erros)
        if lido is not None:
            criterios.append(lido)
    if ano_inicial is not None and ano_final is not None and ano_inicial > ano_final:
        erros.append(ErroCampo("ano_final", "O ano final deve ser igual ou posterior ao inicial."))
    if erros:
        raise ValidacaoError(erros)
    return ParametrosBusca(
        criterios=criterios,
        ano_inicial=ano_inicial,
        ano_final=ano_final,
        ano=ano or [],
        tipo_producao_id=tipo_producao_id or [],
        tematica_id=tematica_id or [],
        linha_pesquisa_id=linha_pesquisa_id or [],
        orientador_id=orientador_id or [],
        local_id=local_id or [],
        tipo_produto_id=tipo_produto_id or [],
        com_produto=com_produto,
        com_coordenadas=com_coordenadas,
        ordem=ordem,
    )
