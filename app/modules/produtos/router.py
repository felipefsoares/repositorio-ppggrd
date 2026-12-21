from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile, status

from app.core.exceptions import respostas_erro
from app.modules.produtos.models import FinalidadeArquivo
from app.modules.produtos.schemas import ArquivoResponse
from app.modules.produtos.service import ProdutoService
from app.shared.dependencies import SessionDep, obter_conta_atual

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
