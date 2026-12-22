from datetime import datetime
from enum import StrEnum
from typing import Annotated
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import Field, ValidationInfo, field_validator

from app.modules.classificacoes.schemas import ItemPublicoResponse
from app.modules.produtos.schemas import (
    ArquivoResponse,
    ProdutoAdminResponse,
    ProdutoCreate,
    ProdutoResumoResponse,
    ProdutoUpdate,
    ReferenciaResponse,
)
from app.shared.base_schema import SchemaBase

ANO_MINIMO = 2016
PALAVRAS_RESUMO_MAXIMO = 300
FUSO = ZoneInfo("America/Belem")

TextoObrigatorio = Annotated[str, Field(min_length=1)]


class TrabalhoBase(SchemaBase):
    """A ordem dos campos importa: cada regra entre campos fica no último campo envolvido (R9)."""

    titulo: str = Field(min_length=1, max_length=500)
    autores: list[TextoObrigatorio] = Field(min_length=1, description="Nomes, na ordem de autoria.")
    ano: int = Field(description="De 2016 até o ano corrente.")
    orientador_id: UUID
    coorientador_id: UUID | None = None
    tipo_producao_id: UUID
    linha_pesquisa_id: UUID
    tematica_principal_id: UUID
    tematicas_secundarias_ids: list[UUID] = Field(default_factory=list)
    palavras_chave: list[TextoObrigatorio] = Field(description="De 3 a 6, sem repetição.")
    local_id: UUID
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180, validate_default=True)
    resumo: str = Field(min_length=1, description="Até 300 palavras.")
    link_texto_completo: str | None = Field(default=None, description="Opcional. Inicia por https://.")
    arquivo_id: UUID = Field(description="PDF do trabalho, enviado antes em POST /admin/arquivos (documento_pdf).")
    problema: str | None = None
    objetivos: str | None = None
    resultados: str | None = None
    relevancia: str | None = None

    @field_validator("ano")
    @classmethod
    def _ano_no_intervalo(cls, valor: int) -> int:
        ano_corrente = datetime.now(FUSO).year
        if not ANO_MINIMO <= valor <= ano_corrente:
            raise ValueError(f"Informe um ano entre {ANO_MINIMO} e {ano_corrente}.")
        return valor

    @field_validator("coorientador_id")
    @classmethod
    def _coorientacao_diferente(cls, valor: UUID | None, info: ValidationInfo) -> UUID | None:
        if valor is not None and valor == info.data.get("orientador_id"):
            raise ValueError("A coorientação deve ser diferente da orientação.")
        return valor

    @field_validator("tematicas_secundarias_ids")
    @classmethod
    def _secundarias_validas(cls, valor: list[UUID], info: ValidationInfo) -> list[UUID]:
        if len(set(valor)) != len(valor):
            raise ValueError("Não repita temáticas secundárias.")
        if info.data.get("tematica_principal_id") in valor:
            raise ValueError("A temática principal não pode estar entre as secundárias.")
        return valor

    @field_validator("palavras_chave")
    @classmethod
    def _palavras_chave_validas(cls, valor: list[str]) -> list[str]:
        if not 3 <= len(valor) <= 6:
            raise ValueError("Informe de 3 a 6 palavras-chave.")
        if len({palavra.casefold() for palavra in valor}) != len(valor):
            raise ValueError("Não repita palavras-chave.")
        return valor

    @field_validator("longitude")
    @classmethod
    def _coordenadas_em_par(cls, valor: float | None, info: ValidationInfo) -> float | None:
        if "latitude" in info.data and (info.data["latitude"] is None) != (valor is None):
            raise ValueError("Informe latitude e longitude juntas.")
        return valor

    @field_validator("resumo")
    @classmethod
    def _tamanho_do_resumo(cls, valor: str) -> str:
        if len(valor.split()) > PALAVRAS_RESUMO_MAXIMO:
            raise ValueError(f"O resumo deve ter no máximo {PALAVRAS_RESUMO_MAXIMO} palavras.")
        return valor

    @field_validator("link_texto_completo")
    @classmethod
    def _link_https(cls, valor: str | None) -> str | None:
        valor = (valor or "").strip() or None
        if valor is None:
            return None
        if not valor.startswith("https://") or len(valor) == len("https://"):
            raise ValueError("Informe um endereço iniciado por https://.")
        return valor

    @field_validator("problema", "objetivos", "resultados", "relevancia")
    @classmethod
    def _vazio_vira_nulo(cls, valor: str | None) -> str | None:
        return valor or None


class TrabalhoCreate(TrabalhoBase):
    produtos: list[ProdutoCreate] = Field(default_factory=list, description="Produtos do trabalho, validados por tipo.")


class TrabalhoUpdate(TrabalhoBase):
    """Edição completa: os mesmos campos do cadastro. Produto sem `id` é criado; o ausente da lista é removido."""

    produtos: list[ProdutoUpdate] = Field(default_factory=list, description="Produtos do trabalho, validados por tipo.")


class VisibilidadeUpdate(SchemaBase):
    visivel: bool


class Situacao(StrEnum):
    todos = "todos"
    visiveis = "visiveis"
    ocultos = "ocultos"


class TrabalhoAdminResponse(SchemaBase):
    id: UUID
    titulo: str
    autores: list[str]
    ano: int
    orientador_id: UUID
    orientador: ItemPublicoResponse
    coorientador_id: UUID | None
    coorientador: ItemPublicoResponse | None
    tipo_producao_id: UUID
    tipo_producao: ItemPublicoResponse
    linha_pesquisa_id: UUID
    linha_pesquisa: ItemPublicoResponse
    tematica_principal_id: UUID
    tematica_principal: ItemPublicoResponse
    tematicas_secundarias_ids: list[UUID]
    tematicas_secundarias: list[ItemPublicoResponse]
    palavras_chave: list[str]
    local_id: UUID
    local: ItemPublicoResponse
    latitude: float | None
    longitude: float | None
    resumo: str
    link_texto_completo: str | None
    arquivo_id: UUID | None
    arquivo: ArquivoResponse | None
    problema: str | None
    objetivos: str | None
    resultados: str | None
    relevancia: str | None
    produtos: list[ProdutoAdminResponse]
    visivel: bool
    criado_em: datetime
    atualizado_em: datetime


class TrabalhoResumoResponse(SchemaBase):
    id: UUID
    tipo_producao: ItemPublicoResponse
    ano: int
    titulo: str
    autores: list[str]
    orientador: ItemPublicoResponse
    tematica_principal: ItemPublicoResponse
    local: ItemPublicoResponse
    quantidade_produtos: int


class TrabalhoAdminResumoResponse(SchemaBase):
    id: UUID
    titulo: str
    autores: list[str]
    ano: int
    tipo_producao: ItemPublicoResponse
    visivel: bool
    sem_coordenadas: bool
    atualizado_em: datetime


class PainelResponse(SchemaBase):
    publicados: int
    ocultos: int
    sem_coordenadas: int


class OpcaoFiltroResponse(SchemaBase):
    valor: str
    rotulo: str
    quantidade: int


class FiltrosResponse(SchemaBase):
    ano: list[OpcaoFiltroResponse]
    tipo_producao: list[OpcaoFiltroResponse]
    tematica: list[OpcaoFiltroResponse]
    linha_pesquisa: list[OpcaoFiltroResponse]
    orientador: list[OpcaoFiltroResponse]
    local: list[OpcaoFiltroResponse]
    tipo_produto: list[OpcaoFiltroResponse]
    com_produto: int


class ArquivoTrabalhoResponse(SchemaBase):
    """PDF do trabalho, como a página pública o apresenta."""

    nome: str
    formato: str
    tamanho_bytes: int
    url: str


class FonteResponse(SchemaBase):
    programa: str = "PPGGRD/UFPA"
    autores: list[str]
    link: str | None
    cadastrado_em: datetime
    atualizado_em: datetime


class SemelhantesResponse(SchemaBase):
    """Quantidades que incluem o próprio trabalho, para coincidir com a lista que abrem."""

    tematica: int
    local: int
    orientacao: int


class TrabalhoResponse(SchemaBase):
    id: UUID
    titulo: str
    autores: list[str]
    ano: int
    tipo_producao: ItemPublicoResponse
    linha_pesquisa: ItemPublicoResponse
    tematica_principal: ItemPublicoResponse
    tematicas_secundarias: list[ItemPublicoResponse]
    orientador: ItemPublicoResponse
    coorientador: ItemPublicoResponse | None
    local: ItemPublicoResponse
    latitude: float | None
    longitude: float | None
    palavras_chave: list[str]
    resumo: str
    link_texto_completo: str | None
    arquivo: ArquivoTrabalhoResponse | None
    problema: str | None
    objetivos: str | None
    resultados: str | None
    relevancia: str | None
    fonte: FonteResponse
    referencia: ReferenciaResponse
    produtos: list[ProdutoResumoResponse]
    semelhantes: SemelhantesResponse
    relacionados: list[TrabalhoResumoResponse]


class TematicaContagemResponse(SchemaBase):
    id: UUID
    nome: str
    quantidade: int


class TematicaFrequenteResponse(SchemaBase):
    id: UUID
    nome: str


class LocalMapaResponse(SchemaBase):
    id: UUID
    nome: str
    latitude: float
    longitude: float
    quantidade: int
    tematica_mais_frequente: TematicaFrequenteResponse


class InicioResponse(SchemaBase):
    total_trabalhos: int
    total_dissertacoes: int
    total_locais: int
    recentes: list[TrabalhoResumoResponse]
