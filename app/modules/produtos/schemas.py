from datetime import date
from typing import Annotated, Literal, NoReturn
from urllib.parse import urlparse
from uuid import UUID

from pydantic import ConfigDict, Field, ValidationInfo, field_validator

from app.modules.classificacoes.schemas import ItemPublicoResponse
from app.modules.produtos.models import FinalidadeArquivo
from app.shared.base_schema import SchemaBase

LOJAS = {"play.google.com": "Google Play", "apps.apple.com": "App Store"}


class ArquivoResponse(SchemaBase):
    """Arquivo enviado. O `id` é usado no cadastro do trabalho ou do produto."""

    id: UUID
    finalidade: FinalidadeArquivo
    nome: str
    formato: str
    tamanho_bytes: int
    sha256: str


def _https(valor: str | None) -> str | None:
    valor = (valor or "").strip() or None
    if valor is None:
        return None
    if not valor.startswith("https://") or len(valor) == len("https://"):
        raise ValueError("Informe um endereço iniciado por https://.")
    return valor


class ImagemCreate(SchemaBase):
    arquivo_id: UUID = Field(description="Imagem enviada antes em POST /admin/arquivos (finalidade `imagem`).")
    texto_alternativo: str = Field(min_length=1, max_length=300, description="Descrição da imagem, obrigatória.")


class _ProdutoBase(SchemaBase):
    """Campos comuns. Campo que a regra do tipo não aceita é recusado por `extra="forbid"`."""

    model_config = ConfigDict(extra="forbid")

    tipo_produto_id: UUID
    nome: str = Field(min_length=1, max_length=200)
    descricao: str = Field(min_length=1)
    licenca: str | None = Field(default=None, max_length=200)
    plataforma: str | None = Field(default=None, max_length=200)
    versao: str | None = Field(default=None, max_length=200)
    data: date | None = None
    instrucoes: list[Annotated[str, Field(min_length=1)]] = Field(
        default_factory=list, description="Um passo por item."
    )
    imagens: list[ImagemCreate] = Field(default_factory=list, max_length=5)

    @field_validator("licenca", "plataforma", "versao")
    @classmethod
    def _vazio_vira_nulo(cls, valor: str | None) -> str | None:
        return valor or None


class SistemaWebCreate(_ProdutoBase):
    regra: Literal["sistema_web"]
    link: str

    @field_validator("link")
    @classmethod
    def _link_https(cls, valor: str) -> str:
        return _https(valor) or _erro_link()


class AplicativoMovelCreate(_ProdutoBase):
    regra: Literal["aplicativo_movel"]
    link: str
    plataforma: str = Field(min_length=1, max_length=200)

    @field_validator("link")
    @classmethod
    def _link_de_loja(cls, valor: str) -> str:
        endereco = _https(valor) or _erro_link()
        if (urlparse(endereco).hostname or "") not in LOJAS:
            raise ValueError("Informe o endereço do aplicativo no Google Play ou na App Store.")
        return endereco


class ProgramaExecutavelCreate(_ProdutoBase):
    regra: Literal["programa_executavel"]
    arquivo_id: UUID
    plataforma: str = Field(min_length=1, max_length=200)
    versao: str = Field(min_length=1, max_length=200)


class DocumentoPdfCreate(_ProdutoBase):
    regra: Literal["documento_pdf"]
    arquivo_id: UUID


class OutroCreate(_ProdutoBase):
    regra: Literal["outro"]
    link: str | None = None
    arquivo_id: UUID | None = Field(default=None, validate_default=True)

    @field_validator("link")
    @classmethod
    def _link_https(cls, valor: str | None) -> str | None:
        return _https(valor)

    @field_validator("arquivo_id")
    @classmethod
    def _link_ou_arquivo(cls, valor: UUID | None, info: ValidationInfo) -> UUID | None:
        if valor is None and info.data.get("link") is None and "link" in info.data:
            raise ValueError("Informe o link, o arquivo ou os dois.")
        return valor


def _erro_link() -> NoReturn:
    raise ValueError("Informe um endereço iniciado por https://.")


class SistemaWebUpdate(SistemaWebCreate):
    id: UUID | None = None


class AplicativoMovelUpdate(AplicativoMovelCreate):
    id: UUID | None = None


class ProgramaExecutavelUpdate(ProgramaExecutavelCreate):
    id: UUID | None = None


class DocumentoPdfUpdate(DocumentoPdfCreate):
    id: UUID | None = None


class OutroUpdate(OutroCreate):
    id: UUID | None = None


ProdutoCreate = Annotated[
    SistemaWebCreate | AplicativoMovelCreate | ProgramaExecutavelCreate | DocumentoPdfCreate | OutroCreate,
    Field(discriminator="regra"),
]
ProdutoUpdate = Annotated[
    SistemaWebUpdate | AplicativoMovelUpdate | ProgramaExecutavelUpdate | DocumentoPdfUpdate | OutroUpdate,
    Field(discriminator="regra"),
]
ProdutoEntrada = SistemaWebCreate | AplicativoMovelCreate | ProgramaExecutavelCreate | DocumentoPdfCreate | OutroCreate


class ReferenciaResponse(SchemaBase):
    texto: str
    destaque: str


class ImagemAdminResponse(SchemaBase):
    id: UUID
    arquivo_id: UUID
    arquivo: ArquivoResponse
    texto_alternativo: str


class ProdutoAdminResponse(SchemaBase):
    """Produto como o formulário de edição o recebe de volta."""

    id: UUID
    regra: str
    tipo_produto_id: UUID
    tipo_produto: ItemPublicoResponse
    nome: str
    descricao: str
    link: str | None
    arquivo_id: UUID | None
    arquivo: ArquivoResponse | None
    licenca: str | None
    plataforma: str | None
    versao: str | None
    data: date | None
    instrucoes: list[str]
    imagens: list[ImagemAdminResponse]


class ProdutoOrigemResponse(SchemaBase):
    id: UUID
    titulo: str
    ano: int


class ProdutoResumoResponse(SchemaBase):
    id: UUID
    nome: str
    tipo: ItemPublicoResponse
    descricao: str
    trabalho: ProdutoOrigemResponse


class ImagemResponse(SchemaBase):
    id: UUID
    texto_alternativo: str
    url: str


class AcaoResponse(SchemaBase):
    tipo: Literal[
        "acessar_sistema", "abrir_loja", "baixar_programa", "ver_pdf", "baixar_pdf", "abrir_link", "baixar_arquivo"
    ]
    url: str
    loja: str | None = None


class ProdutoArquivoResponse(SchemaBase):
    """Arquivo do produto na página pública. O `sha256` só aparece em programas. Nada sobre verificação de vírus."""

    nome: str
    formato: str
    tamanho_bytes: int
    sha256: str | None = None


class ProdutoResponse(SchemaBase):
    id: UUID
    nome: str
    tipo: ItemPublicoResponse
    descricao: str
    trabalho: ProdutoOrigemResponse
    autoria: list[str]
    data: date | None
    versao: str | None
    licenca: str | None
    plataforma: str | None
    instrucoes: list[str]
    imagens: list[ImagemResponse]
    referencia: ReferenciaResponse
    arquivo: ProdutoArquivoResponse | None
    acoes: list[AcaoResponse]
