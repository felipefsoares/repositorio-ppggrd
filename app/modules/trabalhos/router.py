from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.responses import FileResponse

from app.core.exceptions import respostas_erro
from app.modules.trabalhos.schemas import (
    FiltrosResponse,
    InicioResponse,
    LocalMapaResponse,
    PainelResponse,
    Situacao,
    TematicaContagemResponse,
    TrabalhoAdminResponse,
    TrabalhoAdminResumoResponse,
    TrabalhoCreate,
    TrabalhoResponse,
    TrabalhoResumoResponse,
    TrabalhoUpdate,
    VisibilidadeUpdate,
)
from app.modules.trabalhos.service import TrabalhoService
from app.shared.busca import ParametrosBusca, parametros_busca
from app.shared.dependencies import SessionDep, obter_conta_atual
from app.shared.pagination import Pagina, PaginaBusca, ParametrosPaginacao

router = APIRouter(prefix="/trabalhos", tags=["Trabalhos"])

# Toda rota nasce protegida: um endpoint novo neste router já exige conta autenticada.
router_admin = APIRouter(
    prefix="/admin/trabalhos",
    tags=["Trabalhos (área restrita)"],
    dependencies=[Depends(obter_conta_atual)],
)

# Endpoints públicos de exploração, fora do prefixo `/trabalhos`.
router_inicio = APIRouter(tags=["Exploração"])

router_painel = APIRouter(
    prefix="/admin/painel",
    tags=["Trabalhos (área restrita)"],
    dependencies=[Depends(obter_conta_atual)],
)


@router.get(
    "",
    response_model=PaginaBusca[TrabalhoResumoResponse],
    summary="Buscar trabalhos",
    description=(
        "Endpoint público. Todas as palavras de um termo devem ser encontradas, sem diferenciar acentos nem plural. "
        "`criterio` (`operador:campo:termo`) pode se repetir e é avaliado da esquerda para a direita. "
        "Valores repetidos de um filtro se somam; filtros diferentes restringem."
    ),
    responses=respostas_erro(422),
)
async def buscar_trabalhos(
    session: SessionDep,
    paginacao: Annotated[ParametrosPaginacao, Depends()],
    parametros: Annotated[ParametrosBusca, Depends(parametros_busca)],
) -> PaginaBusca[TrabalhoResumoResponse]:
    return await TrabalhoService(session).buscar(parametros, paginacao)


@router.get(
    "/filtros",
    response_model=FiltrosResponse,
    summary="Opções de filtro com contagem",
    description=(
        "Endpoint público. Aceita os mesmos parâmetros da busca, sem ordem nem paginação. Cada grupo conta os "
        "resultados com os filtros dos outros grupos e não com o próprio."
    ),
    responses=respostas_erro(422),
)
async def filtros_de_trabalhos(
    session: SessionDep, parametros: Annotated[ParametrosBusca, Depends(parametros_busca)]
) -> FiltrosResponse:
    return await TrabalhoService(session).filtros(parametros)


@router_inicio.get(
    "/inicio",
    response_model=InicioResponse,
    summary="Dados da página inicial",
    description="Endpoint público. Totais de trabalhos, dissertações e locais, e os trabalhos mais recentes.",
)
async def inicio(session: SessionDep) -> InicioResponse:
    return await TrabalhoService(session).inicio()


@router_inicio.get(
    "/tematicas",
    response_model=list[TematicaContagemResponse],
    summary="Temáticas com contagem",
    description=(
        "Endpoint público. Todas as temáticas, inclusive as sem trabalho, com a quantidade de trabalhos visíveis "
        "que as têm como principal ou secundária."
    ),
)
async def tematicas(session: SessionDep) -> list[TematicaContagemResponse]:
    return await TrabalhoService(session).tematicas()


@router_inicio.get(
    "/mapa",
    response_model=list[LocalMapaResponse],
    summary="Locais do mapa",
    description=(
        "Endpoint público. Locais com trabalhos visíveis e com coordenadas, com a quantidade e a temática principal "
        "mais frequente. Trabalhos sem coordenadas não entram."
    ),
)
async def mapa(session: SessionDep) -> list[LocalMapaResponse]:
    return await TrabalhoService(session).mapa()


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


@router_painel.get(
    "",
    response_model=PainelResponse,
    summary="Números do painel",
    description="Totais de trabalhos publicados, ocultos e sem coordenadas.",
    responses=respostas_erro(401),
)
async def painel(session: SessionDep) -> PainelResponse:
    return await TrabalhoService(session).painel()


@router_admin.get(
    "",
    response_model=Pagina[TrabalhoAdminResumoResponse],
    summary="Listar trabalhos da área restrita",
    description="Inclui ocultos. `q` procura em título ou autoria. Do mais recente cadastro ao mais antigo.",
    responses=respostas_erro(401, 422),
)
async def listar_trabalhos_admin(
    session: SessionDep,
    paginacao: Annotated[ParametrosPaginacao, Depends()],
    q: Annotated[str | None, Query(max_length=200, description="Título ou autoria.")] = None,
    situacao: Annotated[Situacao, Query(description="Situação de publicação.")] = Situacao.todos,
    sem_coordenadas: Annotated[bool, Query(description="Só trabalhos sem coordenadas.")] = False,
) -> Pagina[TrabalhoAdminResumoResponse]:
    return await TrabalhoService(session).listar_admin(q, situacao, sem_coordenadas, paginacao)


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


@router_admin.put(
    "/{trabalho_id}",
    response_model=TrabalhoAdminResponse,
    summary="Salvar a edição de um trabalho",
    description="Substitui todos os campos. A visibilidade não muda. Vale a última gravação.",
    responses=respostas_erro(401, 404, 422),
)
async def editar_trabalho(trabalho_id: UUID, dados: TrabalhoUpdate, session: SessionDep) -> TrabalhoAdminResponse:
    return await TrabalhoService(session).editar(trabalho_id, dados)


@router_admin.patch(
    "/{trabalho_id}/visibilidade",
    response_model=TrabalhoAdminResponse,
    summary="Ocultar ou mostrar um trabalho",
    description="Trabalho oculto some da consulta pública, das buscas e das contagens. `atualizado_em` não muda.",
    responses=respostas_erro(401, 404, 422),
)
async def alterar_visibilidade(
    trabalho_id: UUID, dados: VisibilidadeUpdate, session: SessionDep
) -> TrabalhoAdminResponse:
    return await TrabalhoService(session).alterar_visibilidade(trabalho_id, dados.visivel)


@router_admin.delete(
    "/{trabalho_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Excluir um trabalho",
    description="Exclusão definitiva, com o PDF do trabalho.",
    responses=respostas_erro(401, 404, 422),
)
async def excluir_trabalho(trabalho_id: UUID, session: SessionDep) -> None:
    await TrabalhoService(session).excluir(trabalho_id)
