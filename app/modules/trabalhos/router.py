from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.responses import FileResponse

from app.core.exceptions import respostas_erro
from app.modules.trabalhos.schemas import (
    TrabalhoAdminResponse,
    TrabalhoCreate,
    TrabalhoResponse,
    TrabalhoResumoResponse,
)
from app.modules.trabalhos.service import TrabalhoService
from app.shared.busca import Ordem, ParametrosBusca, criterios_de_texto_livre
from app.shared.dependencies import SessionDep, obter_conta_atual
from app.shared.pagination import PaginaBusca, ParametrosPaginacao

router = APIRouter(prefix="/trabalhos", tags=["Trabalhos"])

# Toda rota nasce protegida: um endpoint novo neste router já exige conta autenticada.
router_admin = APIRouter(
    prefix="/admin/trabalhos",
    tags=["Trabalhos (área restrita)"],
    dependencies=[Depends(obter_conta_atual)],
)


@router.get(
    "",
    response_model=PaginaBusca[TrabalhoResumoResponse],
    summary="Buscar trabalhos",
    description=(
        "Endpoint público. Todas as palavras de `q` devem ser encontradas, sem diferenciar acentos nem plural. "
        "Valores repetidos de um filtro se somam; filtros diferentes restringem."
    ),
    responses=respostas_erro(422),
)
async def buscar_trabalhos(
    session: SessionDep,
    paginacao: Annotated[ParametrosPaginacao, Depends()],
    q: Annotated[str | None, Query(max_length=200, description="Texto livre.")] = None,
    tematica_id: Annotated[list[UUID] | None, Query(description="Temática principal ou secundária.")] = None,
    local_id: Annotated[list[UUID] | None, Query(description="Local de estudo.")] = None,
    orientador_id: Annotated[list[UUID] | None, Query(description="Orientação.")] = None,
    ordem: Annotated[Ordem, Query(description="Ordenação.")] = Ordem.recentes,
) -> PaginaBusca[TrabalhoResumoResponse]:
    parametros = ParametrosBusca(
        criterios=criterios_de_texto_livre(q),
        tematica_id=tematica_id or [],
        local_id=local_id or [],
        orientador_id=orientador_id or [],
        ordem=ordem,
    )
    return await TrabalhoService(session).buscar(parametros, paginacao)


@router.get(
    "/{trabalho_id}",
    response_model=TrabalhoResponse,
    summary="Página de um trabalho",
    description="Endpoint público. Trabalho oculto responde 404, como um inexistente.",
    responses=respostas_erro(404, 422),
)
async def obter_trabalho(trabalho_id: UUID, session: SessionDep) -> TrabalhoResponse:
    return await TrabalhoService(session).obter_publico(trabalho_id)


@router.get(
    "/{trabalho_id}/arquivo",
    response_class=FileResponse,
    summary="PDF do trabalho",
    description=(
        "Endpoint público. Baixa o PDF do trabalho; com `exibir=true` o navegador o abre na própria página. "
        "Aceita `Range`. Trabalho oculto responde 404."
    ),
    responses={**respostas_erro(404, 422), 200: {"content": {"application/pdf": {}}, "description": "O PDF."}},
)
async def baixar_arquivo_do_trabalho(
    trabalho_id: UUID,
    session: SessionDep,
    exibir: Annotated[bool, Query(description="Abrir no navegador em vez de baixar.")] = False,
) -> FileResponse:
    arquivo = await TrabalhoService(session).obter_arquivo_publico(trabalho_id)
    return FileResponse(
        arquivo.caminho,
        media_type=arquivo.tipo_mime,
        filename=arquivo.nome,
        content_disposition_type="inline" if exibir else "attachment",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router_admin.post(
    "",
    response_model=TrabalhoAdminResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Cadastrar e publicar um trabalho",
    description="O trabalho é publicado de imediato. Sem coordenadas, recebe as do local.",
    responses=respostas_erro(401, 422),
)
async def cadastrar_trabalho(dados: TrabalhoCreate, session: SessionDep, response: Response) -> TrabalhoAdminResponse:
    trabalho = await TrabalhoService(session).cadastrar(dados)
    response.headers["Location"] = f"/api/v1/trabalhos/{trabalho.id}"
    return trabalho


@router_admin.get(
    "/{trabalho_id}",
    response_model=TrabalhoAdminResponse,
    summary="Dados de um trabalho para edição",
    description="Inclui trabalhos ocultos.",
    responses=respostas_erro(401, 404, 422),
)
async def obter_trabalho_admin(trabalho_id: UUID, session: SessionDep) -> TrabalhoAdminResponse:
    return await TrabalhoService(session).obter_admin(trabalho_id)
