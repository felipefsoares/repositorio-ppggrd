from decimal import Decimal
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ErroCampo, ItemEmUsoError, NaoEncontradoError, NomeDuplicadoError, ValidacaoError
from app.modules.classificacoes.models import (
    ItemLista,
    LinhaPesquisa,
    LocalEstudo,
    Orientador,
    Tematica,
    TipoProducao,
    TipoProduto,
)
from app.modules.classificacoes.repository import ClassificacaoRepository
from app.modules.classificacoes.schemas import ItemCreate, ItemPublicoResponse, ItemResponse, ItemUpdate, Lista

MODELOS: dict[Lista, type[ItemLista]] = {
    Lista.tipos_producao: TipoProducao,
    Lista.tematicas: Tematica,
    Lista.linhas_pesquisa: LinhaPesquisa,
    Lista.locais: LocalEstudo,
    Lista.tipos_produto: TipoProduto,
    Lista.orientadores: Orientador,
}


def _decimal(valor: float | None) -> Decimal | None:
    return None if valor is None else Decimal(str(round(valor, 6)))


class ClassificacaoService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = ClassificacaoRepository(session)

    async def listar_publico(self, lista: Lista) -> list[ItemPublicoResponse]:
        itens = await self.repository.listar(MODELOS[lista])
        return [ItemPublicoResponse(id=item.id, nome=item.nome) for item in itens]

    async def listar_admin(self, lista: Lista) -> list[ItemResponse]:
        modelo = MODELOS[lista]
        itens = await self.repository.listar(modelo)
        usos = await self.repository.contar_usos(modelo, [item.id for item in itens])
        return [self._resposta(item, usos[item.id]) for item in itens]

    async def incluir(self, lista: Lista, dados: ItemCreate) -> ItemResponse:
        modelo = MODELOS[lista]
        self._conferir_coordenadas(modelo, dados)
        if await self.repository.nome_existe(modelo, dados.nome):
            raise self._nome_duplicado(dados.nome)
        item = modelo(nome=dados.nome)
        if isinstance(item, LocalEstudo):
            item.latitude = _decimal(dados.latitude)
            item.longitude = _decimal(dados.longitude)
        try:
            await self.repository.incluir(item)
        except IntegrityError as erro:  # inclusão simultânea do mesmo nome
            raise self._nome_duplicado(dados.nome) from erro
        await self.session.commit()
        return self._resposta(item, 0)

    async def renomear(self, lista: Lista, item_id: UUID, dados: ItemUpdate) -> ItemResponse:
        modelo = MODELOS[lista]
        item = await self._obter(modelo, item_id)
        self._conferir_coordenadas(modelo, dados)
        if await self.repository.nome_existe(modelo, dados.nome, ignorar_id=item_id):
            raise self._nome_duplicado(dados.nome)
        item.nome = dados.nome
        # Mudar as coordenadas do local vale para novos cadastros; trabalhos existentes mantêm as suas.
        if isinstance(item, LocalEstudo):
            item.latitude = _decimal(dados.latitude)
            item.longitude = _decimal(dados.longitude)
        try:
            await self.repository.atualizar()
        except IntegrityError as erro:  # renomeação simultânea para o mesmo nome
            raise self._nome_duplicado(dados.nome) from erro
        usos = (await self.repository.contar_usos(modelo, [item_id]))[item_id]
        await self.session.commit()
        return self._resposta(item, usos)

    async def excluir(self, lista: Lista, item_id: UUID) -> None:
        modelo = MODELOS[lista]
        item = await self._obter(modelo, item_id)
        usos = (await self.repository.contar_usos(modelo, [item_id]))[item_id]
        if usos > 0:
            raise ItemEmUsoError(usos)
        try:
            await self.repository.excluir(item)
        except IntegrityError as erro:  # item passou a ser usado por outra gravação, ao mesmo tempo
            await self.session.rollback()
            usos = (await self.repository.contar_usos(modelo, [item_id]))[item_id]
            raise ItemEmUsoError(max(usos, 1)) from erro
        await self.session.commit()

    async def obter_existentes(self, lista: Lista, ids: list[UUID]) -> dict[UUID, ItemLista]:
        """Usado pelos outros domínios para conferir referências: devolve só os ids que existem."""
        itens = await self.repository.obter_varios(MODELOS[lista], ids)
        return {item.id: item for item in itens}

    async def _obter(self, modelo: type[ItemLista], item_id: UUID) -> ItemLista:
        item = await self.repository.obter(modelo, item_id)
        if item is None:
            raise NaoEncontradoError("Item não encontrado na lista.")
        return item

    @staticmethod
    def _conferir_coordenadas(modelo: type[ItemLista], dados: ItemCreate) -> None:
        if modelo is not LocalEstudo and (dados.latitude is not None or dados.longitude is not None):
            raise ValidacaoError([ErroCampo("latitude", "Coordenadas só se aplicam a locais de estudo.")])

    @staticmethod
    def _nome_duplicado(nome: str) -> NomeDuplicadoError:
        return NomeDuplicadoError(f'Já existe um item chamado "{nome}" nesta lista.')

    @staticmethod
    def _resposta(item: ItemLista, usos: int) -> ItemResponse:
        resposta = ItemResponse(id=item.id, nome=item.nome, usos=usos)
        if isinstance(item, LocalEstudo):
            resposta.latitude = None if item.latitude is None else float(item.latitude)
            resposta.longitude = None if item.longitude is None else float(item.longitude)
        elif isinstance(item, TipoProduto):
            resposta.regra = item.regra.value
        elif isinstance(item, TipoProducao):
            resposta.natureza = item.natureza.value
        return resposta
