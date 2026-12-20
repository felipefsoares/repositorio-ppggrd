from uuid import UUID

from fastapi import APIRouter, Depends, Response, status

from app.core.exceptions import respostas_erro
from app.modules.classificacoes.schemas import ItemCreate, ItemPublicoResponse, ItemResponse, ItemUpdate, Lista
from app.modules.classificacoes.service import ClassificacaoService
from app.shared.dependencies import SessionDep, obter_conta_atual

router = APIRouter(prefix="/listas", tags=["Listas"])

# Toda rota nasce protegida: um endpoint novo neste router já exige conta autenticada.
router_admin = APIRouter(
    prefix="/admin/listas",
    tags=["Listas (área restrita)"],
    dependencies=[Depends(obter_conta_atual)],
)


@router.get(
    "/{lista}",
    response_model=list[ItemPublicoResponse],
    summary="Valores de uma lista",
    description=(
        "Endpoint público. Devolve `id` e `nome` dos itens, para os filtros e formulários. "
        "Listas: `tipos-producao`, `tematicas`, `linhas-pesquisa`, `locais`, `tipos-produto`, `orientadores`."
    ),
    responses=respostas_erro(422),
)
async def listar_valores(lista: Lista, session: SessionDep) -> list[ItemPublicoResponse]:
    return await ClassificacaoService(session).listar_publico(lista)


@router_admin.get(
    "/{lista}",
    response_model=list[ItemResponse],
    summary="Itens de uma lista, com usos",
    description="Inclui a quantidade de usos (trabalhos ocultos contam), as coordenadas dos locais e a regra interna.",
    responses=respostas_erro(401, 422),
)
async def listar_itens(lista: Lista, session: SessionDep) -> list[ItemResponse]:
    return await ClassificacaoService(session).listar_admin(lista)


@router_admin.post(
    "/{lista}",
    response_model=ItemResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Incluir item",
    description=(
        "O nome é único na lista, sem diferenciar maiúsculas nem espaços nas pontas. "
        "Latitude e longitude só valem em `locais`, sempre em par."
    ),
    responses=respostas_erro(401, 409, 422),
)
async def incluir_item(lista: Lista, dados: ItemCreate, session: SessionDep) -> ItemResponse:
    return await ClassificacaoService(session).incluir(lista, dados)


@router_admin.put(
    "/{lista}/{item_id}",
    response_model=ItemResponse,
    summary="Renomear item",
    description="Em locais, também altera as coordenadas, que valem só para novos cadastros.",
    responses=respostas_erro(401, 404, 409, 422),
)
async def renomear_item(lista: Lista, item_id: UUID, dados: ItemUpdate, session: SessionDep) -> ItemResponse:
    return await ClassificacaoService(session).renomear(lista, item_id, dados)


@router_admin.delete(
    "/{lista}/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Excluir item sem uso",
    description="Recusada se o item for usado por algum trabalho, inclusive oculto; a resposta traz `usos`.",
    responses=respostas_erro(401, 404, 409, 422),
)
async def excluir_item(lista: Lista, item_id: UUID, session: SessionDep) -> Response:
    await ClassificacaoService(session).excluir(lista, item_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
