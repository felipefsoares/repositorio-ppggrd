import logging
from dataclasses import dataclass
from typing import Any, cast

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)

MEDIA_TYPE_PROBLEMA = "application/problem+json"

# Rótulos das uniões discriminadas (regra do produto) que o Pydantic põe no caminho do erro.
_ROTULOS_UNIAO = frozenset({"sistema_web", "aplicativo_movel", "programa_executavel", "documento_pdf", "outro"})


@dataclass(frozen=True)
class ErroCampo:
    campo: str
    mensagem: str


class ErroCampoResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    campo: str
    mensagem: str


class ProblemaResponse(BaseModel):
    """Corpo de toda resposta de erro (RFC 7807)."""

    model_config = ConfigDict(from_attributes=True)

    type: str
    title: str
    status: int
    detail: str
    instance: str
    erros: list[ErroCampoResponse] | None = None
    usos: int | None = None
    limite_bytes: int | None = None


class DominioError(Exception):
    """Base das exceções de domínio. Os Services lançam subclasses; só este módulo as converte em HTTP."""

    status: int = 500
    tipo: str = "/problemas/erro-interno"
    titulo: str = "Erro interno"
    detalhe_padrao: str = "Ocorreu um erro inesperado."
    cabecalhos: dict[str, str] = {}

    def __init__(self, detalhe: str | None = None) -> None:
        self.detalhe = detalhe or self.detalhe_padrao
        super().__init__(self.detalhe)

    def extras(self) -> dict[str, Any]:
        return {}


class NaoAutenticadoError(DominioError):
    status = 401
    tipo = "/problemas/nao-autenticado"
    titulo = "Não autenticado"
    detalhe_padrao = "Autenticação necessária."
    cabecalhos = {"WWW-Authenticate": "Bearer"}


class NaoEncontradoError(DominioError):
    status = 404
    tipo = "/problemas/nao-encontrado"
    titulo = "Não encontrado"
    detalhe_padrao = "Recurso não encontrado."


class ConflitoError(DominioError):
    status = 409
    tipo = "/problemas/conflito"
    titulo = "Conflito"
    detalhe_padrao = "A operação conflita com o estado atual dos dados."


class NomeDuplicadoError(DominioError):
    status = 409
    tipo = "/problemas/nome-duplicado"
    titulo = "Nome duplicado"
    detalhe_padrao = "Já existe um item com este nome na lista."


class ItemEmUsoError(DominioError):
    status = 409
    tipo = "/problemas/item-em-uso"
    titulo = "Item em uso"

    def __init__(self, usos: int, detalhe: str | None = None) -> None:
        self.usos = usos
        super().__init__(detalhe or f"O item está em uso ({usos}) e não pode ser excluído.")

    def extras(self) -> dict[str, Any]:
        return {"usos": self.usos}


class ArquivoMuitoGrandeError(DominioError):
    status = 413
    tipo = "/problemas/arquivo-muito-grande"
    titulo = "Arquivo muito grande"

    def __init__(self, limite_bytes: int, detalhe: str | None = None) -> None:
        self.limite_bytes = limite_bytes
        limite_mb = limite_bytes // (1024 * 1024)
        super().__init__(detalhe or f"O arquivo ultrapassa o limite de {limite_mb} MB.")

    def extras(self) -> dict[str, Any]:
        return {"limite_bytes": self.limite_bytes}


class ValidacaoError(DominioError):
    status = 422
    tipo = "/problemas/validacao"
    titulo = "Dados inválidos"
    detalhe_padrao = "Corrija os campos indicados."

    def __init__(self, erros: list[ErroCampo], detalhe: str | None = None) -> None:
        self.erros = erros
        super().__init__(detalhe)

    def extras(self) -> dict[str, Any]:
        return {"erros": [{"campo": erro.campo, "mensagem": erro.mensagem} for erro in self.erros]}


_DESCRICOES_RESPOSTA = {
    401: "Não autenticado: sem token, token inválido ou expirado, ou conta inativa.",
    404: "Não encontrado.",
    409: "Conflito com o estado atual dos dados.",
    413: "Arquivo acima do limite permitido.",
    422: "Dados inválidos.",
}


def respostas_erro(*codigos: int) -> dict[int | str, dict[str, Any]]:
    """Declara no OpenAPI os erros possíveis de um endpoint, em application/problem+json."""
    referencia = {"$ref": "#/components/schemas/ProblemaResponse"}
    return {
        codigo: {
            "model": ProblemaResponse,
            "description": _DESCRICOES_RESPOSTA.get(codigo, "Erro."),
            "content": {MEDIA_TYPE_PROBLEMA: {"schema": referencia}},
        }
        for codigo in codigos
    }


def _problema(
    request: Request,
    status: int,
    tipo: str,
    titulo: str,
    detalhe: str,
    extras: dict[str, Any] | None = None,
    cabecalhos: dict[str, str] | None = None,
) -> JSONResponse:
    corpo: dict[str, Any] = {
        "type": tipo,
        "title": titulo,
        "status": status,
        "detail": detalhe,
        "instance": request.url.path,
    }
    corpo.update(extras or {})
    return JSONResponse(corpo, status_code=status, media_type=MEDIA_TYPE_PROBLEMA, headers=cabecalhos)


def _campo(loc: tuple[Any, ...]) -> str:
    partes: list[str] = []
    anterior_indice = False
    for posicao, parte in enumerate(loc):
        if posicao == 0 and parte in {"body", "query", "path", "header", "cookie"}:
            continue
        if anterior_indice and isinstance(parte, str) and parte in _ROTULOS_UNIAO:
            anterior_indice = False
            continue
        anterior_indice = isinstance(parte, int)
        partes.append(str(parte))
    return ".".join(partes) or "corpo"


def _mensagem(erro: dict[str, Any]) -> str:
    """Traduz o erro do Pydantic para português sem devolver o valor recebido (pode ser uma senha)."""
    ctx: dict[str, Any] = erro.get("ctx") or {}
    match erro.get("type", ""):
        case "missing":
            return "Campo obrigatório."
        case "string_too_short":
            return f"Informe ao menos {ctx.get('min_length')} caractere(s)."
        case "string_too_long":
            return f"Informe no máximo {ctx.get('max_length')} caractere(s)."
        case "too_short":
            return f"Informe ao menos {ctx.get('min_length')} item(ns)."
        case "too_long":
            return f"Informe no máximo {ctx.get('max_length')} item(ns)."
        case "greater_than_equal":
            return f"O valor deve ser maior ou igual a {ctx.get('ge')}."
        case "greater_than":
            return f"O valor deve ser maior que {ctx.get('gt')}."
        case "less_than_equal":
            return f"O valor deve ser menor ou igual a {ctx.get('le')}."
        case "less_than":
            return f"O valor deve ser menor que {ctx.get('lt')}."
        case "int_type" | "int_parsing" | "int_from_float":
            return "Informe um número inteiro."
        case "float_type" | "float_parsing":
            return "Informe um número."
        case "bool_type" | "bool_parsing":
            return "Informe verdadeiro ou falso."
        case "string_type":
            return "Informe um texto."
        case "list_type":
            return "Informe uma lista."
        case "uuid_parsing" | "uuid_type":
            return "Informe um identificador válido."
        case "date_type" | "date_parsing" | "date_from_datetime_parsing":
            return "Informe uma data válida (AAAA-MM-DD)."
        case "enum" | "literal_error" | "union_tag_invalid" | "union_tag_not_found":
            return "Valor não aceito."
        case "extra_forbidden":
            return "Campo não permitido."
        case "json_invalid":
            return "O corpo da requisição não é um JSON válido."
        case "string_pattern_mismatch" | "model_type" | "model_attributes_type" | "dict_type":
            return "Formato inválido."
        case "value_error" | "assertion_error":
            return str(ctx.get("error") or "Valor inválido.")
        case _:
            return "Valor inválido."


async def _tratar_dominio(request: Request, exc: Exception) -> JSONResponse:
    erro = cast(DominioError, exc)
    return _problema(
        request, erro.status, erro.tipo, erro.titulo, erro.detalhe, erro.extras(), dict(erro.cabecalhos) or None
    )


async def _tratar_validacao(request: Request, exc: Exception) -> JSONResponse:
    erro = cast(RequestValidationError, exc)
    erros = [
        {"campo": _campo(tuple(item["loc"])), "mensagem": _mensagem(dict(item))}
        for item in erro.errors()
    ]
    return _problema(
        request, 422, "/problemas/validacao", "Dados inválidos", "Corrija os campos indicados.", {"erros": erros}
    )


async def _tratar_http(request: Request, exc: Exception) -> JSONResponse:
    erro = cast(StarletteHTTPException, exc)
    cabecalhos = dict(erro.headers) if erro.headers else None
    match erro.status_code:
        case 401:
            tipo, titulo, detalhe = "/problemas/nao-autenticado", "Não autenticado", "Autenticação necessária."
        case 404:
            tipo, titulo, detalhe = "/problemas/nao-encontrado", "Não encontrado", "Recurso não encontrado."
        case 405:
            tipo, titulo, detalhe = (
                "/problemas/metodo-nao-permitido",
                "Método não permitido",
                "Método não permitido para este recurso.",
            )
        case _:
            tipo, titulo, detalhe = (
                "/problemas/requisicao-invalida",
                "Requisição inválida",
                "Não foi possível processar a requisição.",
            )
    return _problema(request, erro.status_code, tipo, titulo, detalhe, cabecalhos=cabecalhos)


async def _tratar_inesperado(request: Request, exc: Exception) -> JSONResponse:
    logger.error("Erro não tratado em %s", request.url.path, exc_info=exc)
    return _problema(
        request, 500, "/problemas/erro-interno", "Erro interno", "Ocorreu um erro inesperado. Tente novamente."
    )


def registrar_handlers(app: FastAPI) -> None:
    """Único ponto de conversão de exceções em respostas HTTP."""
    app.add_exception_handler(DominioError, _tratar_dominio)
    app.add_exception_handler(RequestValidationError, _tratar_validacao)
    app.add_exception_handler(StarletteHTTPException, _tratar_http)
    app.add_exception_handler(Exception, _tratar_inesperado)
