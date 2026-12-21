from uuid import UUID

from app.modules.produtos.models import FinalidadeArquivo
from app.shared.base_schema import SchemaBase


class ArquivoResponse(SchemaBase):
    """Arquivo enviado. O `id` é usado no cadastro do trabalho ou do produto."""

    id: UUID
    finalidade: FinalidadeArquivo
    nome: str
    formato: str
    tamanho_bytes: int
    sha256: str
