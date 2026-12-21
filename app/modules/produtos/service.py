from datetime import UTC, datetime, timedelta
from pathlib import PurePosixPath, PureWindowsPath
from typing import BinaryIO
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import storage
from app.core.exceptions import ErroCampo, ValidacaoError
from app.modules.produtos.models import Arquivo, FinalidadeArquivo
from app.modules.produtos.repository import ArquivoRepository
from app.modules.produtos.schemas import ArquivoResponse

MB = 1024 * 1024
VALIDADE_SEM_USO = timedelta(hours=24)

# finalidade -> (formatos aceitos ou None para qualquer um, limite em bytes)
_REGRAS: dict[FinalidadeArquivo, tuple[frozenset[str] | None, int]] = {
    FinalidadeArquivo.programa_executavel: (frozenset({"exe", "msi", "zip", "dmg", "appimage"}), 200 * MB),
    FinalidadeArquivo.documento_pdf: (frozenset({"pdf"}), 50 * MB),
    FinalidadeArquivo.outro: (None, 200 * MB),
    FinalidadeArquivo.imagem: (frozenset({"png", "jpg", "jpeg", "webp"}), 5 * MB),
}
_TIPOS_MIME = {
    "pdf": "application/pdf",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
    "exe": "application/vnd.microsoft.portable-executable",
    "msi": "application/x-msi",
    "zip": "application/zip",
    "dmg": "application/x-apple-diskimage",
}


def _assinatura_valida(formato: str, inicio: bytes) -> bool:
    match formato:
        case "pdf":
            return inicio.startswith(b"%PDF-")
        case "png":
            return inicio.startswith(b"\x89PNG\r\n\x1a\n")
        case "jpg" | "jpeg":
            return inicio.startswith(b"\xff\xd8\xff")
        case "webp":
            return inicio[:4] == b"RIFF" and inicio[8:12] == b"WEBP"
        case _:
            return True


def _nome_base(nome: str) -> str:
    return PurePosixPath(PureWindowsPath(nome).name).name


def _resposta(arquivo: Arquivo) -> ArquivoResponse:
    return ArquivoResponse(
        id=arquivo.id,
        finalidade=arquivo.finalidade,
        nome=arquivo.nome_original,
        formato=arquivo.formato,
        tamanho_bytes=arquivo.tamanho_bytes,
        sha256=arquivo.sha256,
    )


class ProdutoService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.arquivos = ArquivoRepository(session)

    async def receber_arquivo(
        self, finalidade: FinalidadeArquivo, nome: str | None, fluxo: BinaryIO
    ) -> ArquivoResponse:
        """Valida formato, tamanho e assinatura, guarda no volume e registra os metadados."""
        nome_original = _nome_base(nome or "")[:255]
        if not nome_original:
            raise ValidacaoError([ErroCampo("arquivo", "Informe o arquivo.")])
        formato = nome_original.rpartition(".")[2].lower() if "." in nome_original else ""
        formatos, limite = _REGRAS[finalidade]
        if formatos is not None and formato not in formatos:
            aceitos = ", ".join(sorted(formatos))
            raise ValidacaoError([ErroCampo("arquivo", f"Formato não aceito. Envie um arquivo: {aceitos}.")])

        arquivo_id = uuid4()
        tamanho, sha256, inicio = await storage.gravar(arquivo_id, fluxo, limite)
        try:
            if tamanho == 0 or not _assinatura_valida(formato, inicio):
                raise ValidacaoError([ErroCampo("arquivo", "O conteúdo não corresponde ao formato do arquivo.")])
            arquivo = Arquivo(
                id=arquivo_id,
                finalidade=finalidade,
                nome_original=nome_original,
                formato=formato[:20],
                tipo_mime=_TIPOS_MIME.get(formato, "application/octet-stream"),
                tamanho_bytes=tamanho,
                sha256=sha256,
            )
            await self.arquivos.incluir_arquivo(arquivo)
            await self.session.commit()
        except BaseException:
            await self.session.rollback()
            await storage.remover([arquivo_id])
            raise
        resposta = _resposta(arquivo)
        await self._limpar_sem_uso()
        return resposta

    async def conferir_arquivo(
        self, arquivo_id: UUID, finalidade: FinalidadeArquivo, campo: str, ignorar_trabalho_id: UUID | None = None
    ) -> ErroCampo | None:
        """Erro de campo se o arquivo não existe, tem outra finalidade ou já pertence a outro item."""
        encontrados = await self.arquivos.obter_arquivos([arquivo_id])
        if not encontrados:
            return ErroCampo(campo, "Arquivo não encontrado. Envie-o novamente.")
        if encontrados[0].finalidade is not finalidade:
            return ErroCampo(campo, "O arquivo foi enviado com outra finalidade.")
        if await self.arquivos.arquivo_em_uso(arquivo_id, ignorar_trabalho_id):
            return ErroCampo(campo, "O arquivo já está em uso por outro item.")
        return None

    async def _limpar_sem_uso(self) -> None:
        """Remove arquivos sem uso há mais de 24 horas e os do disco sem registro (R8). Dispensa agendador."""
        limite = datetime.now(UTC) - VALIDADE_SEM_USO
        sem_uso = await self.arquivos.arquivos_sem_uso(limite)
        no_disco = {arquivo_id: mtime for arquivo_id, mtime in (await storage.listar()).items()}
        registrados = {arquivo.id for arquivo in await self.arquivos.obter_arquivos(list(no_disco))}
        sem_registro = [
            arquivo_id
            for arquivo_id, mtime in no_disco.items()
            if arquivo_id not in registrados and mtime < limite.timestamp()
        ]
        if sem_uso:
            await self.arquivos.excluir_arquivos(sem_uso)
            await self.session.commit()
        await storage.remover([*sem_uso, *sem_registro])
