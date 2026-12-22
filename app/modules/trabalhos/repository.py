from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import (
    ColumnElement,
    Select,
    Text,
    and_,
    cast,
    collate,
    delete,
    distinct,
    func,
    insert,
    literal,
    literal_column,
    not_,
    or_,
    select,
    union,
    union_all,
    update,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.classificacoes.models import (
    COLLATION,
    ItemLista,
    LinhaPesquisa,
    LocalEstudo,
    NaturezaProducao,
    Orientador,
    Tematica,
    TipoProducao,
    TipoProduto,
)
from app.modules.produtos.models import Produto
from app.modules.trabalhos.models import Trabalho, trabalho_tematicas
from app.modules.trabalhos.schemas import Situacao
from app.shared.busca import Campo, Criterio, Operador, Ordem, ParametrosBusca

_CARGA_RESUMO = (
    selectinload(Trabalho.tipo_producao),
    selectinload(Trabalho.orientador),
    selectinload(Trabalho.tematica_principal),
    selectinload(Trabalho.local),
)
_CARGA_COMPLETA = (
    *_CARGA_RESUMO,
    selectinload(Trabalho.coorientador),
    selectinload(Trabalho.linha_pesquisa),
    selectinload(Trabalho.tematicas_secundarias),
    selectinload(Trabalho.arquivo),
)
_QUANTIDADE_PRODUTOS = (
    select(func.count(Produto.id)).where(Produto.trabalho_id == Trabalho.id).correlate(Trabalho).scalar_subquery()
)


@dataclass(frozen=True)
class LinhaResumo:
    trabalho: Trabalho
    quantidade_produtos: int


@dataclass(frozen=True)
class PontoMapa:
    local_id: UUID
    nome: str
    latitude: Decimal
    longitude: Decimal
    quantidade: int
    tematica_id: UUID
    tematica_nome: str


@dataclass(frozen=True)
class TotaisInicio:
    trabalhos: int
    dissertacoes: int
    locais: int


@dataclass(frozen=True)
class Semelhantes:
    tematica: int
    local: int
    orientacao: int


def condicao_visivel() -> ColumnElement[bool]:
    """Única condição de visibilidade; toda consulta pública parte dela (FR-013)."""
    return Trabalho.visivel.is_(True)


def _consulta_palavra(palavra: str) -> ColumnElement[Any]:
    return func.plainto_tsquery("portuguese", func.normalizar_busca(palavra))


def _so_peso(peso: str) -> ColumnElement[Any]:
    """`busca` restrita a um peso: A título, B palavras-chave, C autoria, D resumo."""
    return func.ts_filter(Trabalho.busca, literal_column(f"'{{{peso}}}'::\"char\"[]"))


def _condicao_todos_os_campos(palavra: str) -> ColumnElement[bool]:
    consulta = _consulta_palavra(palavra)
    return or_(
        # Palavras sem valor de busca ("de", "para") não restringem o resultado.
        func.numnode(consulta) == 0,
        Trabalho.busca.op("@@")(consulta),
        Trabalho.tematica_principal.has(Tematica.busca.op("@@")(consulta)),
        Trabalho.tematicas_secundarias.any(Tematica.busca.op("@@")(consulta)),
        Trabalho.local.has(LocalEstudo.busca.op("@@")(consulta)),
        Trabalho.orientador.has(Orientador.busca.op("@@")(consulta)),
        Trabalho.coorientador.has(Orientador.busca.op("@@")(consulta)),
        Trabalho.produtos.any(Produto.busca.op("@@")(consulta)),
    )


def _condicao_palavra(campo: Campo, palavra: str) -> ColumnElement[bool]:
    if campo is Campo.todos:
        return _condicao_todos_os_campos(palavra)
    consulta = _consulta_palavra(palavra)
    sem_valor = func.numnode(consulta) == 0
    match campo:
        case Campo.titulo:
            achou = and_(Trabalho.busca.op("@@")(consulta), _so_peso("a").op("@@")(consulta))
        case Campo.palavras_chave:
            achou = and_(Trabalho.busca.op("@@")(consulta), _so_peso("b").op("@@")(consulta))
        case Campo.autoria:
            achou = and_(Trabalho.busca.op("@@")(consulta), _so_peso("c").op("@@")(consulta))
        case Campo.resumo:
            achou = and_(Trabalho.busca.op("@@")(consulta), _so_peso("d").op("@@")(consulta))
        case Campo.orientacao:
            achou = or_(
                Trabalho.orientador.has(Orientador.busca.op("@@")(consulta)),
                Trabalho.coorientador.has(Orientador.busca.op("@@")(consulta)),
            )
        case Campo.local:
            achou = Trabalho.local.has(LocalEstudo.busca.op("@@")(consulta))
        case _:
            achou = Trabalho.produtos.any(Produto.busca.op("@@")(consulta))
    return or_(sem_valor, achou)


def _condicao_criterio(criterio: Criterio) -> ColumnElement[bool]:
    """Todas as palavras do termo devem ser encontradas no campo."""
    return and_(*(_condicao_palavra(criterio.campo, palavra) for palavra in criterio.termo.split()))


def condicao_palavra(campo: Campo, palavra: str) -> ColumnElement[bool]:
    """Condição de uma palavra sobre o trabalho; reutilizada pela busca de produtos (R7)."""
    return _condicao_palavra(campo, palavra)


def _condicao_criterios(
    criterios: Sequence[Criterio], por_criterio: Callable[[Criterio], ColumnElement[bool]] = _condicao_criterio
) -> ColumnElement[bool] | None:
    """Avaliação da esquerda para a direita, sem precedência. No primeiro par, `e`/`ou` não têm efeito (R5)."""
    atual: ColumnElement[bool] | None = None
    for criterio in criterios:
        if not criterio.termo.strip():
            continue
        condicao = por_criterio(criterio)
        if atual is None:
            atual = not_(condicao) if criterio.operador is Operador.nao else condicao
        elif criterio.operador is Operador.ou:
            atual = or_(atual, condicao)
        elif criterio.operador is Operador.nao:
            atual = and_(atual, not_(condicao))
        else:
            atual = and_(atual, condicao)
    return atual


def _da_tematica(ids: Sequence[UUID]) -> ColumnElement[bool]:
    """Temática principal ou secundária (FR-029)."""
    return or_(Trabalho.tematica_principal_id.in_(ids), Trabalho.tematicas_secundarias.any(Tematica.id.in_(ids)))


def _palavras(parametros: ParametrosBusca) -> list[str]:
    """Palavras dos critérios positivos; as de `nao` não contam para a relevância."""
    return [
        palavra
        for criterio in parametros.criterios
        if criterio.operador is not Operador.nao
        for palavra in criterio.termo.split()
    ]


GRUPOS_FILTRO = ("ano", "tipo_producao", "tematica", "linha_pesquisa", "orientador", "local", "produto")


def _condicao_grupo(grupo: str, parametros: ParametrosBusca) -> ColumnElement[bool] | None:
    """Opções do mesmo grupo se somam (OR); grupos diferentes se combinam por AND (FR-028)."""
    match grupo:
        case "ano" if parametros.ano:
            return Trabalho.ano.in_(parametros.ano)
        case "tipo_producao" if parametros.tipo_producao_id:
            return Trabalho.tipo_producao_id.in_(parametros.tipo_producao_id)
        case "tematica" if parametros.tematica_id:
            return _da_tematica(parametros.tematica_id)
        case "linha_pesquisa" if parametros.linha_pesquisa_id:
            return Trabalho.linha_pesquisa_id.in_(parametros.linha_pesquisa_id)
        case "orientador" if parametros.orientador_id:
            # Só a orientação; a coorientação não entra no filtro (FR-011).
            return Trabalho.orientador_id.in_(parametros.orientador_id)
        case "local" if parametros.local_id:
            return Trabalho.local_id.in_(parametros.local_id)
        case "produto":
            partes: list[ColumnElement[bool]] = []
            if parametros.com_produto:
                partes.append(Trabalho.produtos.any())
            if parametros.tipo_produto_id:
                partes.append(Trabalho.produtos.any(Produto.tipo_produto_id.in_(parametros.tipo_produto_id)))
            return or_(*partes) if partes else None
    return None


def _condicoes_base(parametros: ParametrosBusca) -> list[ColumnElement[bool]]:
    """Visibilidade, texto, período e mapa: o que vale para todas as contagens de filtro."""
    condicoes = [condicao_visivel()]
    criterios = _condicao_criterios(parametros.criterios)
    if criterios is not None:
        condicoes.append(criterios)
    if parametros.ano_inicial is not None:
        condicoes.append(Trabalho.ano >= parametros.ano_inicial)
    if parametros.ano_final is not None:
        condicoes.append(Trabalho.ano <= parametros.ano_final)
    if parametros.com_coordenadas:
        condicoes.append(Trabalho.latitude.is_not(None))
    return condicoes


def _condicoes_grupos(parametros: ParametrosBusca, ignorar: str | None = None) -> list[ColumnElement[bool]]:
    condicoes = (_condicao_grupo(grupo, parametros) for grupo in GRUPOS_FILTRO if grupo != ignorar)
    return [condicao for condicao in condicoes if condicao is not None]


def condicao_criterios(
    criterios: Sequence[Criterio], por_criterio: Callable[[Criterio], ColumnElement[bool]]
) -> ColumnElement[bool] | None:
    return _condicao_criterios(criterios, por_criterio)


def condicoes_periodo(parametros: ParametrosBusca) -> list[ColumnElement[bool]]:
    """Período e mapa, sobre o trabalho de origem."""
    condicoes: list[ColumnElement[bool]] = []
    if parametros.ano_inicial is not None:
        condicoes.append(Trabalho.ano >= parametros.ano_inicial)
    if parametros.ano_final is not None:
        condicoes.append(Trabalho.ano <= parametros.ano_final)
    if parametros.com_coordenadas:
        condicoes.append(Trabalho.latitude.is_not(None))
    return condicoes


def condicoes_classificacao(parametros: ParametrosBusca, ignorar: str | None = None) -> list[ColumnElement[bool]]:
    """Filtros de classificação do trabalho (sem o grupo `produto`), para a busca de produtos."""
    grupos = (g for g in GRUPOS_FILTRO if g not in ("produto", ignorar))
    condicoes = (_condicao_grupo(grupo, parametros) for grupo in grupos)
    return [condicao for condicao in condicoes if condicao is not None]


def palavras_positivas(parametros: ParametrosBusca) -> list[str]:
    return _palavras(parametros)


def condicoes_busca(parametros: ParametrosBusca) -> list[ColumnElement[bool]]:
    return [*_condicoes_base(parametros), *_condicoes_grupos(parametros)]


@dataclass(frozen=True)
class OpcaoContada:
    valor: str
    rotulo: str
    quantidade: int


@dataclass(frozen=True)
class FiltrosContados:
    grupos: dict[str, list[OpcaoContada]]
    com_produto: int


# grupo -> (modelo da lista, atributo de ParametrosBusca com os valores selecionados)
_LISTAS_DO_GRUPO: dict[str, tuple[type[ItemLista], str]] = {
    "tipo_producao": (TipoProducao, "tipo_producao_id"),
    "tematica": (Tematica, "tematica_id"),
    "linha_pesquisa": (LinhaPesquisa, "linha_pesquisa_id"),
    "orientador": (Orientador, "orientador_id"),
    "local": (LocalEstudo, "local_id"),
    "tipo_produto": (TipoProduto, "tipo_produto_id"),
}


def _ordenacao(parametros: ParametrosBusca, ordem: Ordem) -> list[ColumnElement[Any]]:
    if ordem is Ordem.titulo:
        return [collate(Trabalho.titulo, COLLATION).asc(), Trabalho.id.asc()]
    palavras = _palavras(parametros)
    if ordem is Ordem.relevancia and palavras:
        consulta = _consulta_palavra(palavras[0])
        for palavra in palavras[1:]:
            consulta = consulta.op("||")(_consulta_palavra(palavra))
        return [func.ts_rank(Trabalho.busca, consulta).desc(), Trabalho.id.asc()]
    return [Trabalho.ano.desc(), Trabalho.criado_em.desc(), Trabalho.id.asc()]


class TrabalhoRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def incluir(self, trabalho: Trabalho, secundarias_ids: Sequence[UUID]) -> Trabalho:
        self.session.add(trabalho)
        await self.session.flush()
        if secundarias_ids:
            linhas = [{"trabalho_id": trabalho.id, "tematica_id": tematica_id} for tematica_id in secundarias_ids]
            await self.session.execute(insert(trabalho_tematicas), linhas)
        return trabalho

    async def obter_admin(self, trabalho_id: UUID) -> Trabalho | None:
        return await self._obter(Trabalho.id == trabalho_id)

    async def obter_publico(self, trabalho_id: UUID) -> Trabalho | None:
        return await self._obter(Trabalho.id == trabalho_id, condicao_visivel())

    async def buscar(
        self, parametros: ParametrosBusca, ordem: Ordem, offset: int, limite: int
    ) -> tuple[list[LinhaResumo], int]:
        condicoes = condicoes_busca(parametros)
        consulta = (
            select(Trabalho, _QUANTIDADE_PRODUTOS, func.count().over())
            .where(*condicoes)
            .options(*_CARGA_RESUMO)
            .order_by(*_ordenacao(parametros, ordem))
            .offset(offset)
            .limit(limite)
        )
        linhas = (await self.session.execute(consulta)).all()
        if linhas:
            return [LinhaResumo(linha[0], linha[1]) for linha in linhas], linhas[0][2]
        # Página além da última: a janela não traz o total.
        return [], await self._contar(*condicoes)

    async def contar_semelhantes(self, trabalho: Trabalho) -> Semelhantes:
        return Semelhantes(
            tematica=await self._contar(condicao_visivel(), _da_tematica([trabalho.tematica_principal_id])),
            local=await self._contar(condicao_visivel(), Trabalho.local_id == trabalho.local_id),
            orientacao=await self._contar(condicao_visivel(), Trabalho.orientador_id == trabalho.orientador_id),
        )

    async def relacionados(self, trabalho: Trabalho, limite: int = 3) -> list[LinhaResumo]:
        consulta = (
            select(Trabalho, _QUANTIDADE_PRODUTOS)
            .where(condicao_visivel(), _da_tematica([trabalho.tematica_principal_id]), Trabalho.id != trabalho.id)
            .options(*_CARGA_RESUMO)
            .order_by(*_ordenacao(ParametrosBusca(), Ordem.recentes))
            .limit(limite)
        )
        return [LinhaResumo(linha[0], linha[1]) for linha in (await self.session.execute(consulta)).all()]

    async def contar_filtros(self, parametros: ParametrosBusca) -> FiltrosContados:
        """Contagem por opção; cada grupo aplica os filtros dos demais, nunca o próprio."""
        base = select(Trabalho.id).where(*_condicoes_base(parametros)).cte("base").prefix_with("MATERIALIZED")

        def contar(grupo: str, valor: Any, rotulo: Any, *juncoes: tuple[Any, ColumnElement[bool]]) -> Any:
            consulta: Select[Any] = select(
                literal_column(f"'{grupo}'").label("grupo"),
                cast(valor, Text).label("valor"),
                cast(rotulo, Text).label("rotulo"),
                func.count(distinct(Trabalho.id)).label("quantidade"),
            ).select_from(Trabalho.__table__.join(base, base.c.id == Trabalho.id))
            for tabela, condicao in juncoes:
                consulta = consulta.join(tabela, condicao)
            return consulta.where(*_condicoes_grupos(parametros, ignorar=grupo)).group_by(valor, rotulo)

        pares_tematica = union(
            select(Trabalho.id.label("trabalho_id"), Trabalho.tematica_principal_id.label("tematica_id")),
            select(trabalho_tematicas.c.trabalho_id, trabalho_tematicas.c.tematica_id),
        ).subquery("pares_tematica")
        por_tematica: Select[Any] = (
            select(
                literal_column("'tematica'").label("grupo"),
                cast(Tematica.id, Text).label("valor"),
                Tematica.nome.label("rotulo"),
                func.count(distinct(Trabalho.id)).label("quantidade"),
            )
            .select_from(Trabalho.__table__.join(base, base.c.id == Trabalho.id))
            .join(pares_tematica, pares_tematica.c.trabalho_id == Trabalho.id)
            .join(Tematica, Tematica.id == pares_tematica.c.tematica_id)
            .where(*_condicoes_grupos(parametros, ignorar="tematica"))
            .group_by(Tematica.id, Tematica.nome)
        )
        contagens = union_all(
            contar("ano", Trabalho.ano, Trabalho.ano),
            contar(
                "tipo_producao",
                TipoProducao.id,
                TipoProducao.nome,
                (TipoProducao, TipoProducao.id == Trabalho.tipo_producao_id),
            ),
            por_tematica,
            contar(
                "linha_pesquisa",
                LinhaPesquisa.id,
                LinhaPesquisa.nome,
                (LinhaPesquisa, LinhaPesquisa.id == Trabalho.linha_pesquisa_id),
            ),
            contar("orientador", Orientador.id, Orientador.nome, (Orientador, Orientador.id == Trabalho.orientador_id)),
            contar("local", LocalEstudo.id, LocalEstudo.nome, (LocalEstudo, LocalEstudo.id == Trabalho.local_id)),
            contar(
                "tipo_produto",
                TipoProduto.id,
                TipoProduto.nome,
                (Produto, Produto.trabalho_id == Trabalho.id),
                (TipoProduto, TipoProduto.id == Produto.tipo_produto_id),
            ),
            select(
                literal_column("'com_produto'").label("grupo"),
                literal_column("''").label("valor"),
                literal_column("''").label("rotulo"),
                func.count(distinct(Trabalho.id)).label("quantidade"),
            )
            .select_from(Trabalho.__table__.join(base, base.c.id == Trabalho.id))
            .where(Trabalho.produtos.any(), *_condicoes_grupos(parametros, ignorar="produto")),
        ).subquery("contagens")
        consulta = select(contagens).order_by(
            contagens.c.grupo, collate(contagens.c.rotulo, COLLATION), contagens.c.valor
        )
        grupos: dict[str, list[OpcaoContada]] = {nome: [] for nome in ("ano", *_LISTAS_DO_GRUPO)}
        com_produto = 0
        for grupo, valor, rotulo, quantidade in (await self.session.execute(consulta)).all():
            if grupo == "com_produto":
                com_produto = quantidade
            else:
                grupos[grupo].append(OpcaoContada(valor, rotulo, quantidade))
        grupos["ano"].sort(key=lambda opcao: int(opcao.valor), reverse=True)
        await self._acrescentar_selecionadas(grupos, parametros)
        return FiltrosContados(grupos, com_produto)

    async def _acrescentar_selecionadas(
        self, grupos: dict[str, list[OpcaoContada]], parametros: ParametrosBusca
    ) -> None:
        """Opções já selecionadas continuam aparecendo, mesmo com zero resultados."""
        for ano in parametros.ano:
            if str(ano) not in {opcao.valor for opcao in grupos["ano"]}:
                grupos["ano"].append(OpcaoContada(str(ano), str(ano), 0))
        grupos["ano"].sort(key=lambda opcao: int(opcao.valor), reverse=True)
        for grupo, (modelo, atributo) in _LISTAS_DO_GRUPO.items():
            presentes = {opcao.valor for opcao in grupos[grupo]}
            faltantes = [item for item in getattr(parametros, atributo) if str(item) not in presentes]
            if not faltantes:
                continue
            consulta = select(modelo.id, modelo.nome).where(modelo.id.in_(faltantes))
            grupos[grupo] += [
                OpcaoContada(str(item_id), nome, 0) for item_id, nome in await self.session.execute(consulta)
            ]
            grupos[grupo].sort(key=lambda opcao: opcao.rotulo.casefold())

    async def contar_por_tematica(self) -> list[tuple[UUID, str, int]]:
        """Todas as temáticas, inclusive sem trabalho, contando principal ou secundária de trabalhos visíveis."""
        pares = union(
            select(Trabalho.id.label("trabalho_id"), Trabalho.tematica_principal_id.label("tematica_id")).where(
                condicao_visivel()
            ),
            select(trabalho_tematicas.c.trabalho_id, trabalho_tematicas.c.tematica_id)
            .join(Trabalho, Trabalho.id == trabalho_tematicas.c.trabalho_id)
            .where(condicao_visivel()),
        ).subquery()
        consulta = (
            select(Tematica.id, Tematica.nome, func.count(pares.c.trabalho_id))
            .outerjoin(pares, pares.c.tematica_id == Tematica.id)
            .group_by(Tematica.id, Tematica.nome)
            .order_by(collate(Tematica.nome, COLLATION), Tematica.id)
        )
        return [(linha[0], linha[1], linha[2]) for linha in (await self.session.execute(consulta)).all()]

    async def pontos_mapa(self) -> list[PontoMapa]:
        """Locais com trabalho visível e com coordenadas. Sem coordenadas no local, vale a do trabalho mais recente."""
        consulta = (
            select(
                Trabalho.local_id,
                Trabalho.tematica_principal_id,
                Trabalho.latitude,
                Trabalho.longitude,
            )
            .where(condicao_visivel(), Trabalho.latitude.is_not(None), Trabalho.longitude.is_not(None))
            .order_by(*_ordenacao(ParametrosBusca(), Ordem.recentes))
        )
        trabalhos = (await self.session.execute(consulta)).all()  # do mais recente ao mais antigo
        if not trabalhos:
            return []
        locais = {
            local.id: local
            for local in (
                await self.session.execute(select(LocalEstudo).where(LocalEstudo.id.in_({t[0] for t in trabalhos})))
            )
            .scalars()
            .all()
        }
        tematicas = {
            tematica.id: tematica.nome
            for tematica in (
                await self.session.execute(select(Tematica).where(Tematica.id.in_({t[1] for t in trabalhos})))
            )
            .scalars()
            .all()
        }
        por_local: dict[UUID, list[Any]] = {}
        for trabalho in trabalhos:
            por_local.setdefault(trabalho[0], []).append(trabalho)
        pontos: list[PontoMapa] = []
        for local_id, itens in por_local.items():
            local = locais[local_id]
            contagem = Counter(item[1] for item in itens)
            tematica_id = min(contagem, key=lambda tid: (-contagem[tid], tematicas[tid].casefold(), str(tid)))
            if local.latitude is not None and local.longitude is not None:
                latitude, longitude = local.latitude, local.longitude
            else:
                latitude, longitude = itens[0][2], itens[0][3]
            pontos.append(
                PontoMapa(local_id, local.nome, latitude, longitude, len(itens), tematica_id, tematicas[tematica_id])
            )
        return sorted(pontos, key=lambda ponto: (ponto.nome.casefold(), str(ponto.local_id)))

    async def totais_inicio(self) -> TotaisInicio:
        consulta = (
            select(
                func.count(),
                func.count().filter(TipoProducao.natureza == NaturezaProducao.dissertacao),
                func.count(distinct(Trabalho.local_id)),
            )
            .select_from(Trabalho)
            .join(TipoProducao, TipoProducao.id == Trabalho.tipo_producao_id)
            .where(condicao_visivel())
        )
        trabalhos, dissertacoes, locais = (await self.session.execute(consulta)).one()
        return TotaisInicio(trabalhos, dissertacoes, locais)

    async def obter_para_edicao(self, trabalho_id: UUID) -> Trabalho | None:
        """Bloqueia a linha até o fim da transação; vale a última gravação."""
        consulta = (
            select(Trabalho)
            .where(Trabalho.id == trabalho_id)
            .options(*_CARGA_COMPLETA)
            .with_for_update(of=Trabalho)
            .execution_options(populate_existing=True)
        )
        return (await self.session.execute(consulta)).scalar_one_or_none()

    async def atualizar(self, trabalho_id: UUID, valores: dict[str, Any]) -> None:
        await self.session.execute(update(Trabalho).where(Trabalho.id == trabalho_id).values(**valores))

    async def substituir_secundarias(self, trabalho_id: UUID, tematicas_ids: Sequence[UUID]) -> None:
        await self.session.execute(delete(trabalho_tematicas).where(trabalho_tematicas.c.trabalho_id == trabalho_id))
        if tematicas_ids:
            linhas = [{"trabalho_id": trabalho_id, "tematica_id": tematica_id} for tematica_id in tematicas_ids]
            await self.session.execute(insert(trabalho_tematicas), linhas)

    async def excluir(self, trabalho_id: UUID) -> None:
        await self.session.execute(delete(Trabalho).where(Trabalho.id == trabalho_id))

    async def listar_admin(
        self, q: str | None, situacao: Situacao, sem_coordenadas: bool, offset: int, limite: int
    ) -> tuple[list[Trabalho], int]:
        """Inclui ocultos. `q` procura em título ou autoria, sem diferenciar caixa nem acentos."""
        condicoes: list[ColumnElement[bool]] = []
        termo = (q or "").strip()
        if termo:
            escapado = termo.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            padrao = literal("%") + func.normalizar_busca(escapado) + literal("%")
            condicoes.append(
                or_(
                    func.normalizar_busca(Trabalho.titulo).like(padrao, escape="\\"),
                    func.normalizar_busca(Trabalho.autores).like(padrao, escape="\\"),
                )
            )
        if situacao is Situacao.visiveis:
            condicoes.append(Trabalho.visivel.is_(True))
        elif situacao is Situacao.ocultos:
            condicoes.append(Trabalho.visivel.is_(False))
        if sem_coordenadas:
            condicoes.append(Trabalho.latitude.is_(None))
        consulta = (
            select(Trabalho, func.count().over())
            .where(*condicoes)
            .options(selectinload(Trabalho.tipo_producao))
            .order_by(Trabalho.criado_em.desc(), Trabalho.id.asc())
            .offset(offset)
            .limit(limite)
        )
        linhas = (await self.session.execute(consulta)).all()
        if linhas:
            return [linha[0] for linha in linhas], linhas[0][1]
        return [], await self._contar(*condicoes)

    async def totais_painel(self) -> tuple[int, int, int]:
        """Publicados, ocultos e sem coordenadas, em uma consulta."""
        consulta = select(
            func.count().filter(Trabalho.visivel.is_(True)),
            func.count().filter(Trabalho.visivel.is_(False)),
            func.count().filter(Trabalho.latitude.is_(None)),
        )
        publicados, ocultos, sem_coordenadas = (await self.session.execute(consulta)).one()
        return publicados, ocultos, sem_coordenadas

    async def _obter(self, *condicoes: ColumnElement[bool]) -> Trabalho | None:
        consulta = (
            select(Trabalho).where(*condicoes).options(*_CARGA_COMPLETA).execution_options(populate_existing=True)
        )
        return (await self.session.execute(consulta)).scalar_one_or_none()

    async def _contar(self, *condicoes: ColumnElement[bool]) -> int:
        consulta = select(func.count()).select_from(Trabalho).where(*condicoes)
        return (await self.session.execute(consulta)).scalar_one()
