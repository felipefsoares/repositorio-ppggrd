from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from fastapi.responses import FileResponse

from app.core.exceptions import respostas_erro
from app.modules.produtos.models import FinalidadeArquivo
from app.modules.produtos.schemas import ArquivoResponse, ProdutoResponse, ProdutoResumoResponse
from app.modules.produtos.service import ProdutoService
from app.modules.trabalhos.schemas import FiltrosResponse
from app.shared.busca import ParametrosBusca, parametros_busca
from app.shared.dependencies import SessionDep, obter_conta_atual
from app.shared.pagination import PaginaBusca, ParametrosPaginacao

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
    "",
    response_model=PaginaBusca[ProdutoResumoResponse],
    summary="Buscar produtos",
    description=(
        "Endpoint público. Mesmos critérios e filtros da busca de trabalhos; `todos` e `produto` olham o nome e a "
        "descrição do produto, e os demais campos o trabalho de origem. Só produtos de trabalhos visíveis. "
        "`tipo_produto_id` filtra o produto; `ordem=titulo` ordena pelo nome do produto."
    ),
    responses=respostas_erro(422),
)
async def buscar_produtos(
    session: SessionDep,
    paginacao: Annotated[ParametrosPaginacao, Depends()],
    parametros: Annotated[ParametrosBusca, Depends(parametros_busca)],
) -> PaginaBusca[ProdutoResumoResponse]:
    return await ProdutoService(session).buscar(parametros, paginacao)


@router.get(
    "/filtros",
    response_model=FiltrosResponse,
    summary="Opções de filtro com contagem de produtos",
    description=(
        "Endpoint público. Aceita os mesmos parâmetros da busca, sem ordem nem paginação. As contagens são de "
        "produtos; `com_produto` traz o total de produtos que atendem à busca."
    ),
    responses=respostas_erro(422),
)
async def filtros_de_produtos(
    session: SessionDep, parametros: Annotated[ParametrosBusca, Depends(parametros_busca)]
) -> FiltrosResponse:
    return await ProdutoService(session).filtros(parametros)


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
