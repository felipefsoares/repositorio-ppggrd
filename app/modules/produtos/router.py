from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from fastapi.responses import FileResponse

from app.core.exceptions import respostas_erro
from app.modules.produtos.models import FinalidadeArquivo
from app.modules.produtos.schemas import ArquivoResponse, ProdutoResponse
from app.modules.produtos.service import ProdutoService
from app.shared.dependencies import SessionDep, obter_conta_atual

router = APIRouter(prefix="/produtos", tags=["Produtos"])

# Toda rota nasce protegida: um endpoint novo neste router já exige conta autenticada.
router_admin = APIRouter(
    prefix="/admin/arquivos",
    tags=["Arquivos (área restrita)"],
    dependencies=[Depends(obter_conta_atual)],
)


@router_admin.post(
    "",
    response_model=ArquivoResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Enviar um arquivo",
    description=(
        "Primeira etapa do cadastro: guarda o arquivo e devolve o `id`, que o trabalho ou o produto informa ao ser "
        "salvo. Para o PDF do trabalho use `finalidade=documento_pdf` (até 50 MB). "
        "Arquivos que não forem associados a nada em 24 horas são removidos."
    ),
    responses=respostas_erro(401, 413, 422),
)
async def enviar_arquivo(
    session: SessionDep,
    finalidade: Annotated[FinalidadeArquivo, Form(description="Para que o arquivo será usado.")],
    arquivo: Annotated[UploadFile, File(description="O arquivo.")],
) -> ArquivoResponse:
    return await ProdutoService(session).receber_arquivo(finalidade, arquivo.filename, arquivo.file)


@router.get(
    "/{produto_id}",
    response_model=ProdutoResponse,
    summary="Página de um produto",
    description="Endpoint público. Produto de trabalho oculto responde 404, como um inexistente.",
    responses=respostas_erro(404, 422),
)
async def obter_produto(produto_id: UUID, session: SessionDep) -> ProdutoResponse:
    return await ProdutoService(session).obter_publico(produto_id)


@router.get(
    "/{produto_id}/arquivo",
    response_class=FileResponse,
    summary="Arquivo do produto",
    description=(
        "Endpoint público. Baixa o arquivo do produto; com `exibir=true` um PDF abre no navegador. "
        "Aceita `Range`. Produto de trabalho oculto responde 404."
    ),
    responses={
        **respostas_erro(404, 422),
        200: {"content": {"application/octet-stream": {}}, "description": "O arquivo."},
    },
)
async def baixar_arquivo_do_produto(
    produto_id: UUID,
    session: SessionDep,
    exibir: Annotated[bool, Query(description="Abrir um PDF no navegador em vez de baixar.")] = False,
) -> FileResponse:
    arquivo = await ProdutoService(session).obter_arquivo_publico(produto_id, exibir)
    return FileResponse(
        arquivo.caminho,
        media_type=arquivo.tipo_mime,
        filename=arquivo.nome,
        content_disposition_type="inline" if arquivo.inline else "attachment",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.get(
    "/{produto_id}/imagens/{imagem_id}",
    response_class=FileResponse,
    summary="Imagem do produto",
    description="Endpoint público. Produto de trabalho oculto responde 404.",
    responses={**respostas_erro(404, 422), 200: {"content": {"image/*": {}}, "description": "A imagem."}},
)
async def obter_imagem_do_produto(produto_id: UUID, imagem_id: UUID, session: SessionDep) -> FileResponse:
    arquivo = await ProdutoService(session).obter_imagem_publica(produto_id, imagem_id)
    return FileResponse(
        arquivo.caminho,
        media_type=arquivo.tipo_mime,
        filename=arquivo.nome,
        content_disposition_type="inline",
        headers={"X-Content-Type-Options": "nosniff"},
    )
