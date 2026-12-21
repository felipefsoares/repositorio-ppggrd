---

description: "Lista de tarefas da feature Catálogo da Produção Acadêmica do PPGGRD/UFPA"
---

# Tasks: Catálogo da Produção Acadêmica do PPGGRD/UFPA

**Input**: documentos de projeto em `/specs/001-catalogo-producao-academica/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md),
[contracts/api.md](contracts/api.md), [contracts/cli.md](contracts/cli.md), [quickstart.md](quickstart.md)

**Tests**: poucos testes simples, só de caminho feliz, para adição, edição e exclusão (T073 a T076), com `pytest` e
cliente HTTP assíncrono (`httpx`), validando contrato, status e banco (constituição, Princípio VII; plano, seção 5).
Nenhum outro teste deve ser criado. Além deles, a verificação usa Ruff, Mypy, `alembic check` e o roteiro manual do
[quickstart](quickstart.md).

**Organization**: tarefas agrupadas por história de usuário, para que cada uma seja implementada e verificada
separadamente.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: pode rodar em paralelo (arquivos diferentes, sem dependência de tarefa incompleta)
- **[Story]**: história de usuário a que a tarefa pertence (US1 a US8)
- Caminhos relativos à raiz do repositório

## Convenções válidas para todas as tarefas

- Prefixo da API: `/api/v1`. Todo `router_admin` é criado com `dependencies=[Depends(...)]` da conta autenticada.
- Routers só validam, injetam e delegam. Services não importam `Request`, `Response` nem `HTTPException` e são os únicos
  que chamam `commit()`. Repositories usam apenas `select()`/`insert()`/`update()`/`delete()` do SQLAlchemy 2.0.
- Schemas herdam de `app/shared/base_schema.py` (`from_attributes=True`); nenhum endpoint retorna modelo do banco.
- Relacionamentos com `lazy="raise"`; carregar com `selectinload`/`joinedload`.
- Type hints em 100% das funções; supressões (`# noqa`, `# type: ignore`) com regra e motivo na mesma linha.
- Ordenação de textos com `COLLATE "pt-BR-x-icu"`; toda ordenação paginada termina em `id`.
- Consultas públicas partem da condição única `visivel` do repository de trabalhos (FR-013).
- Cada endpoint declara `summary`, `description`, `response_model`, `status_code` e `responses` com os erros em
  `application/problem+json`.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: inicializar o projeto e o ambiente Docker

- [X] T001 Criar `.gitattributes` (`* text=auto eol=lf`), `.gitignore` (`.env`, `__pycache__/`, `.venv/`, `.mypy_cache/`, `.ruff_cache/`) e `.dockerignore` (`.git`, `.env`, caches, `specs/`, `docs/`) na raiz
- [X] T002 Criar `pyproject.toml` com `requires-python = ">=3.12"`; dependências `fastapi`, `pydantic>=2`, `pydantic-settings`, `sqlalchemy>=2.0,<2.1`, `asyncpg`, `alembic`, `uvicorn[standard]`, `pyjwt`, `pwdlib[argon2]`, `python-multipart`; grupo `dev` com `ruff`, `mypy`, `pytest`, `pytest-asyncio` e `httpx`; `[tool.ruff]` (line-length 120, regras `E,F,I,B,UP,N,ASYNC,S` com `S101` ignorado) e `[tool.mypy]` com `strict = true` e plugin `pydantic.mypy`; `[tool.pytest.ini_options]` com `asyncio_mode = "auto"`, `asyncio_default_fixture_loop_scope = "session"`, `asyncio_default_test_loop_scope = "session"` e `testpaths = ["tests"]`
- [X] T003 [P] Criar `Dockerfile` a partir de `python:3.12-slim`: copiar `uv` de `ghcr.io/astral-sh/uv`, `ENV UV_PROJECT_ENVIRONMENT=/opt/venv PATH=/opt/venv/bin:$PATH`, `WORKDIR /code`, copiar `pyproject.toml` e `uv.lock`, `uv sync --frozen` (incluindo o grupo `dev`), copiar o código e `CMD uvicorn app.main:app --host 0.0.0.0 --port 8000`
- [X] T004 [P] Criar `docker-compose.yml` exatamente como a seção "1. Infraestrutura Docker" de `specs/001-catalogo-producao-academica/plan.md` (serviços `api`, `db`, `pgadmin`; config `pgadmin_servers`; volumes `pgdata`, `arquivos`, `pgadmin`; rede `ppggrd`; `db` sem porta publicada)
- [X] T005 [P] Criar `.env.example` com todas as variáveis da tabela do plano, sem valores reais: `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `DATABASE_URL=postgresql+asyncpg://usuario:senha@db:5432/banco`, `JWT_SECRET` (comentário: mínimo 32 caracteres), `JWT_EXPIRA_MINUTOS=480`, `CORS_ORIGINS`, `PGADMIN_DEFAULT_EMAIL`, `PGADMIN_DEFAULT_PASSWORD`, `API_PORT=8000`, `PGADMIN_PORT=5050`
- [X] T006 Gerar `uv.lock` sem Python no host: `docker run --rm -v "${PWD}:/code" -w /code ghcr.io/astral-sh/uv:python3.12-bookworm-slim uv lock` (depende de T002)
- [X] T007 Criar os pacotes vazios `app/__init__.py`, `app/core/__init__.py`, `app/shared/__init__.py`, `app/modules/__init__.py` e `app/modules/{contas,classificacoes,trabalhos,produtos}/__init__.py`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: núcleo, todos os modelos, migrations, autenticação e comandos de contas. Toda rota restrita depende da
autenticação e toda história depende do esquema.

**⚠️ CRITICAL**: nenhuma história começa antes desta fase terminar

### Núcleo e base comum

- [X] T008 Criar `app/core/config.py` com `Settings(BaseSettings)`: `database_url: SecretStr`, `jwt_secret: SecretStr` (validador: obrigatório, mínimo 32 caracteres; sem ele a API não inicia), `jwt_expira_minutos: int = 480`, `cors_origins: list[str] = []`, `arquivos_dir: Path`; função `get_settings()` com `lru_cache`. Único ponto do código que lê variáveis de ambiente
- [X] T009 [P] Criar `app/core/database.py`: `create_async_engine(settings.database_url, pool_pre_ping=True)`, `async_sessionmaker(expire_on_commit=False)` e `async def get_session() -> AsyncIterator[AsyncSession]`, que abre e fecha a sessão sem commit
- [X] T010 [P] Criar `app/core/exceptions.py`: base `DominioError` e as subclasses `NaoAutenticadoError` (401, `/problemas/nao-autenticado`), `NaoEncontradoError` (404, `/problemas/nao-encontrado`), `NomeDuplicadoError` (409, `/problemas/nome-duplicado`), `ItemEmUsoError(usos: int)` (409, `/problemas/item-em-uso`), `ArquivoMuitoGrandeError(limite_bytes: int)` (413, `/problemas/arquivo-muito-grande`), `ValidacaoError(erros: list[ErroCampo])` (422, `/problemas/validacao`, `ErroCampo = {campo, mensagem}`); função `registrar_handlers(app)` com handlers para `DominioError`, `RequestValidationError` (converte para `erros` em português pelo `type` do erro Pydantic, campo em notação `produtos.0.versao` sem o prefixo `body`, e nunca devolve o valor recebido), `StarletteHTTPException` e `Exception` (500, `/problemas/erro-interno`, sem detalhes). Todas as respostas com `Content-Type: application/problem+json` e campos `type`, `title`, `status`, `detail`, `instance` (caminho da requisição); 401 com `WWW-Authenticate: Bearer`
- [X] T011 [P] Criar `app/core/security.py`: `hash_senha` e `verificar_senha` com `pwdlib` (Argon2), expostas também como versões `async` que rodam em `anyio.to_thread.run_sync`; constante com hash de senha fictícia para e-mails inexistentes (R11); `criar_token(conta_id: UUID) -> tuple[str, datetime]` (HS256, `sub` e `exp` de `jwt_expira_minutos`); `ler_token(token: str) -> UUID`, que lança `NaoAutenticadoError` se inválido ou expirado
- [X] T012 [P] Criar `app/shared/base_model.py`: `Base(DeclarativeBase)` com `MetaData(naming_convention={"ix": "ix_%(column_0_label)s", "uq": "uq_%(table_name)s_%(column_0_name)s", "ck": "ck_%(table_name)s_%(constraint_name)s", "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s", "pk": "pk_%(table_name)s"})` e mixin `UUIDPk` com `id: Mapped[UUID] = mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))`
- [X] T013 [P] Criar `app/shared/base_schema.py` com `SchemaBase(BaseModel)` e `model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)`
- [X] T014 [P] Criar `app/shared/pagination.py`: `ParametrosPaginacao` (`pagina >= 1`, padrão 1; `tamanho` de 1 a 100, padrão 10; propriedade `offset`), `Pagina[T]` genérico (`itens`, `total`, `pagina`, `tamanho`) e `PaginaBusca[T]` (acrescenta `criterios: list[CriterioResponse]` e `filtros: dict[str, object]`)

### Modelos (contrato completo em data-model.md)

- [X] T015 [P] Criar `app/modules/contas/models.py` com `Conta` (tabela `contas`): `nome VARCHAR(150)`; `email VARCHAR(254)` "Único; gravado em minúsculas"; `senha_hash TEXT` "Argon2; nunca exposto"; `perfil` ENUM `perfil_conta` (`administrador`, `equipe`); `ativa BOOLEAN` "Padrão `true`"; `criado_em TIMESTAMPTZ` `now()`
- [X] T016 [P] Criar `app/modules/classificacoes/models.py` com as seis tabelas `tipos_producao`, `tematicas`, `linhas_pesquisa`, `locais_estudo`, `tipos_produto`, `orientadores` (base comum por mixin): `nome VARCHAR(200)` "Não vazio; único por `lower(nome COLLATE "pt-BR-x-icu")`" (`CheckConstraint` de não vazio e `Index(..., unique=True)` funcional); `busca TSVECTOR` gerada (`Computed("to_tsvector('portuguese', normalizar_busca(nome))", persisted=True)`) em `tematicas`, `locais_estudo` e `orientadores`; `latitude`, `longitude NUMERIC(9,6)` "opcionais e sempre em par" em `locais_estudo` (CHECK de par e faixa -90..90 / -180..180); `natureza` ENUM `dissertacao`, `outro` (padrão) em `tipos_producao`; `regra` ENUM `sistema_web`, `aplicativo_movel`, `programa_executavel`, `documento_pdf`, `outro` (padrão) em `tipos_produto`
- [X] T017 Criar `app/modules/trabalhos/models.py` com `Trabalho` e a tabela de associação `trabalho_tematicas` conforme data-model.md: `titulo VARCHAR(500)`; `autores TEXT[]` "Ao menos 1; ordem preservada"; `ano SMALLINT` "No banco, só o mínimo" (CHECK `ano >= 2016`); `palavras_chave TEXT[]` "3 a 6, sem repetição"; `resumo TEXT`; `link_texto_completo TEXT` "Inicia por `https://`"; FKs `tipo_producao_id`, `linha_pesquisa_id`, `local_id`, `orientador_id`, `tematica_principal_id` (`RESTRICT`, B-tree); `coorientador_id` opcional "diferente de `orientador_id`"; `latitude`, `longitude NUMERIC(9,6)` "Opcionais, em par; -90 a 90 e -180 a 180"; `problema`, `objetivos`, `resultados`, `relevancia TEXT` opcionais; `visivel BOOLEAN` "Padrão `true`"; `criado_em`, `atualizado_em TIMESTAMPTZ`; `busca TSVECTOR` gerada com pesos A título, B palavras-chave, C autoria, D resumo, usando `normalizar_busca` e `'portuguese'`; índice GIN em `busca`; todos os CHECKs listados em data-model.md; `trabalho_tematicas(trabalho_id FK ON DELETE CASCADE, tematica_id FK indexada)` com PK composta. Relacionamentos com `lazy="raise"`, incluindo `produtos` por nome de classe (depende de T016)
- [X] T018 Criar `app/modules/produtos/models.py` com `Arquivo`, `Produto` e `ProdutoImagem` conforme data-model.md: `arquivos` (`finalidade` ENUM `finalidade_arquivo` `programa_executavel`, `documento_pdf`, `outro`, `imagem`; `nome_original VARCHAR(255)`; `formato VARCHAR(20)`; `tipo_mime VARCHAR(100)`; `tamanho_bytes BIGINT` "Maior que zero"; `sha256 CHAR(64)`; `criado_em`); `produtos` (`trabalho_id` FK `ON DELETE CASCADE` indexada; `tipo_produto_id` FK indexada; `nome VARCHAR(200)`; `descricao TEXT`; `link TEXT` opcional `https://`; `arquivo_id` FK única opcional; `plataforma`, `versao`, `licenca VARCHAR(200)` opcionais; `data DATE` opcional; `instrucoes TEXT[]` padrão vazio; `ordem SMALLINT`; `busca TSVECTOR` gerada de nome e descrição; CHECK "`link` ou `arquivo_id` preenchido; link `https://`"); `produto_imagens` (`produto_id` FK `ON DELETE CASCADE` indexada; `arquivo_id` FK única; `texto_alternativo VARCHAR(300)` obrigatório; `ordem SMALLINT`) (depende de T017)

### Migrations

- [X] T019 Criar `alembic.ini`, `alembic/script.py.mako` e `alembic/env.py` assíncrono (`async_engine_from_config` + `connection.run_sync(do_run_migrations)`), com a URL lida de `app.core.config.get_settings()`, `target_metadata = Base.metadata` e importação dos quatro `models.py`
- [X] T020 Subir `docker compose up -d --build`, gerar `docker compose exec api alembic revision --autogenerate -m "esquema inicial" --rev-id 0001` e renomear para `alembic/versions/0001_esquema_inicial.py`. Revisar à mão: antes das tabelas, `CREATE EXTENSION IF NOT EXISTS unaccent` e as funções `IMMUTABLE` `normalizar_busca(text)` (minúsculas, `public.unaccent('public.unaccent', ...)`, troca do final `oes` por `ao` por palavra com `regexp_replace(..., 'oes\M', 'ao', 'g')`) e `normalizar_busca(text[])` (aplica a de texto sobre `array_to_string(..., ' ')`); conferir ordem de criação, CHECKs, índices funcionais únicos e GIN; `downgrade` remove tabelas, enums, funções e extensão. Aplicar com `alembic upgrade head` e confirmar `alembic check` sem diferenças
- [X] T021 Criar `alembic/versions/0002_listas_iniciais.py` (revisão `0002`, `down_revision = "0001"`) com `op.bulk_insert` dos valores da tabela "Migrations" de data-model.md: tipos de produção (Dissertação com `natureza=dissertacao`; Artigo; Produto técnico/tecnológico; Capítulo de livro; Trabalho em evento), as 8 temáticas, as 2 linhas de pesquisa, os 5 tipos de produto (cada um com sua `regra`), os 8 locais com latitude e longitude e nenhum orientador; `downgrade` remove esses itens. Aplicar com `alembic upgrade head`

### Contas, autenticação e comandos (FR-001 a FR-005, FR-051)

- [X] T022 [P] Criar `app/modules/contas/schemas.py`: `TokenCreate` (`email` em minúsculas, `senha`), `TokenResponse` (`access_token`, `token_type="bearer"`, `expira_em`), `ContaCreate` (`nome` 1..150, `email` 1..254 em minúsculas, `perfil`, `senha` mínimo 12) e `ContaResponse` (`id`, `nome`, `email`, `perfil`, `ativa`, `permissoes: list[str]`), sem `senha_hash`
- [X] T023 [P] Criar `app/modules/contas/repository.py`: `obter_por_id`, `obter_por_email` (comparação em minúsculas), `incluir`
- [X] T024 Criar `app/modules/contas/service.py` `ContaService`: `autenticar` (conta inexistente confere a senha fictícia; senha errada, e-mail inexistente e conta inativa lançam `NaoAutenticadoError` com a mesma mensagem "E-mail ou senha incorretos."), `obter_conta_ativa(token)` (relê a conta; inativa ou inexistente → `NaoAutenticadoError`), `permissoes(conta)` (lista fixa igual para os dois perfis), `criar` (e-mail duplicado → erro de domínio), `ativar`, `desativar`, `alterar_perfil`, `redefinir_senha`; um `commit()` por caso de uso (depende de T022, T023)
- [X] T025 Criar `app/shared/dependencies.py`: `SessionDep = Annotated[AsyncSession, Depends(get_session, scope="function")]` e `ContaAtualDep`, que lê o Bearer com `HTTPBearer(auto_error=False)` (para o botão Authorize do `/docs` aceitar o token colado), chama `ContaService.obter_conta_ativa` e lança `NaoAutenticadoError` quando ausente (depende de T024)
- [X] T026 Criar `app/modules/contas/router.py`: `POST /auth/login` público (`TokenCreate` em JSON → `TokenResponse`) e `GET /auth/me` com `ContaAtualDep` (→ `ContaResponse` com permissões) (depende de T025)
- [X] T027 [P] Criar `app/shared/cli.py` conforme `contracts/cli.md`: `argparse` com `criar-conta --nome --email --perfil`, `ativar-conta --email`, `desativar-conta --email`, `alterar-perfil --email --perfil`, `redefinir-senha --email`; senha pedida duas vezes com `getpass`, mínimo 12 caracteres, nunca como argumento; chama `ContaService` em `asyncio.run` com sessão de `async_sessionmaker`; sucesso em uma linha com saída 0, falha em stderr com saída 1; executável por `python -m app.shared.cli` (depende de T024)
- [X] T028 Criar `app/main.py`: `FastAPI(title="Catálogo PPGGRD API", version="1.0.0")`, `CORSMiddleware` com `settings.cors_origins`, `registrar_handlers(app)` e `include_router` do router de contas com prefixo `/api/v1` (depende de T026)

### Infraestrutura de testes

- [X] T073 Criar `tests/__init__.py`, `tests/modules/__init__.py` e `tests/conftest.py` com: `client` (`httpx.AsyncClient` com `ASGITransport(app=app)` e `base_url="http://test"`), `db` (`AsyncSession` do `async_sessionmaker` de `app/core/database.py`, usada só para conferir o estado do banco) e `auth_headers` (cria uma conta de teste com e-mail único pelo `ContaService`, faz `POST /api/v1/auth/login`, devolve `{"Authorization": "Bearer ..."}` e remove a conta no fim). Cada fixture com type hints (depende de T028)

**Checkpoint**: `alembic upgrade head` aplicado, conta criada pelo comando, login devolve token, `/auth/me` responde
e sem token responde 401 em Problem Details

---

## Phase 3: User Story 5 - Gerenciar as listas de classificação (Priority: P2, antecipada)

**Goal**: a equipe inclui, renomeia e exclui itens das seis listas; o público lê os valores para os filtros.

**Por que antes da US1**: o plano (ordem de implementação, passo 4) antecipa esta história porque a lista de
orientadores começa vazia e, sem ao menos um orientador, não é possível cadastrar trabalhos.

**Independent Test**: incluir um item em cada lista, repetir com outra caixa e espaços nas pontas (409), renomear,
tentar excluir um item em uso (409 com `usos`) e excluir um sem uso (204). Quickstart, cenários 3 e 13.

- [X] T029 [P] [US5] Criar `app/modules/classificacoes/schemas.py`: `ItemCreate` (`nome` sem espaços nas pontas, 1..200; `latitude` opcional -90..90; `longitude` opcional -180..180, com `field_validator` em `longitude` usando `info.data` para exigir as duas juntas), `ItemUpdate` (mesmos campos), `ItemPublicoResponse` (`id`, `nome`) e `ItemResponse` (`id`, `nome`, `usos`, `latitude`, `longitude`, `regra` só em tipos de produto, `natureza` só em tipos de produção). `regra` e `natureza` não são aceitas na entrada
- [X] T030 [P] [US5] Criar `app/modules/classificacoes/repository.py` genérico pelo modelo: `listar(modelo)` ordenado por `nome COLLATE "pt-BR-x-icu"`, `obter`, `obter_varios(modelo, ids)`, `nome_existe(modelo, nome, ignorar_id)` por `lower(nome COLLATE "pt-BR-x-icu")`, `incluir`, `atualizar`, `excluir` e `contar_usos(lista, ids)` em uma consulta agrupada, contando trabalhos ocultos também: orientadores = orientação + coorientação; temáticas = principal + `trabalho_tematicas`; tipos de produto = produtos; demais = FK direta do trabalho
- [X] T031 [US5] Criar `app/modules/classificacoes/service.py` `ClassificacaoService`: enum `Lista` com os slugs `tipos-producao`, `tematicas`, `linhas-pesquisa`, `locais`, `tipos-produto`, `orientadores` mapeados aos modelos; `listar_publico`, `listar_admin` (com usos), `incluir` (nome duplicado → `NomeDuplicadoError`; coordenadas fora de `locais` → `ValidacaoError` em `latitude`; itens novos recebem `regra`/`natureza` `outro`), `renomear` (mudar coordenadas do local não altera trabalhos existentes), `excluir` (usos > 0 → `ItemEmUsoError(usos)`; `IntegrityError` de FK por uso simultâneo também vira `ItemEmUsoError`), `obter_existentes(lista, ids) -> dict[UUID, item]` para os outros domínios; `commit()` em cada escrita (depende de T029, T030)
- [X] T032 [US5] Criar `app/modules/classificacoes/router.py`: `router` com `GET /listas/{lista}` público (`list[ItemPublicoResponse]`, sem usos, R6) e `router_admin` com `GET /admin/listas/{lista}`, `POST /admin/listas/{lista}` (201), `PUT /admin/listas/{lista}/{id}` e `DELETE /admin/listas/{lista}/{id}` (204); `{lista}` tipado pelo enum `Lista`; registrar os dois routers em `app/main.py` (depende de T031)

- [X] T074 [US5] Criar `tests/modules/classificacoes/__init__.py` e `tests/modules/classificacoes/test_classificacoes.py` com um único teste `test_ciclo_orientador` (caminho feliz): `POST /api/v1/admin/listas/orientadores` com nome único (201; corpo valida com `ItemResponse`; linha existe no banco) → `PUT .../{id}` com outro nome (200; nome alterado no banco) → `DELETE .../{id}` (204; linha ausente no banco). Sem testes de erro (depende de T032, T073)

**Checkpoint**: listas gerenciáveis pela área restrita; um orientador incluído permite cadastrar trabalhos

---

## Phase 4: User Story 1 - Cadastrar e publicar um trabalho (Priority: P1) 🎯 MVP

**Goal**: a equipe autenticada cadastra um trabalho válido, que é publicado imediatamente.

**Independent Test**: com as listas iniciais e um orientador, entrar, cadastrar um trabalho completo em Abaetetuba sem
coordenadas (201 com as coordenadas do local) e tentar um cadastro com ano 225, link `http://` e orientação igual à
coorientação (422 com todos os campos de uma vez). Quickstart, cenários 1, 2, 4 (sem o produto), 5 e 19. A consulta
pública do trabalho criado é conferida com a US2.

- [X] T033 [US1] Criar `app/modules/trabalhos/schemas.py` com `TrabalhoCreate` e `TrabalhoAdminResponse`. Campos na ordem de `contracts/api.md` (os validadores entre campos usam `field_validator` com `info.data` no último campo envolvido, R9): `titulo` 1..500; `autores` lista com ao menos 1 nome não vazio, ordem preservada; `ano` "2016 até o ano corrente (fuso `America/Belem`)" com a mensagem "Informe um ano entre 2016 e {ano corrente}."; `orientador_id`; `coorientador_id` opcional, diferente de `orientador_id`; `tipo_producao_id`; `linha_pesquisa_id`; `tematica_principal_id`; `tematicas_secundarias_ids` sem repetição e sem a principal; `palavras_chave` "3 a 6, sem repetição" (comparando sem caixa); `local_id`; `latitude` -90..90 e `longitude` -180..180, opcionais e em par; `resumo` "Até 300 palavras"; `link_texto_completo` "Inicia por `https://`"; `problema`, `objetivos`, `resultados`, `relevancia` opcionais (texto vazio vira `None`). `TrabalhoAdminResponse` traz todos os campos, os ids e nomes das classificações, `visivel`, `criado_em` e `atualizado_em`
- [X] T034 [US1] Implementar em `app/modules/trabalhos/repository.py`: `condicao_visivel()` (única condição de visibilidade, reutilizada por todas as consultas públicas), `incluir(trabalho, secundarias_ids)` e `obter_admin(id)` com `selectinload` das classificações e das temáticas secundárias
- [X] T035 [US1] Criar `app/modules/trabalhos/service.py` `TrabalhoService`: `conferir_referencias(dados) -> list[ErroCampo]` (usa `ClassificacaoService.obter_existentes` para cada lista e aponta cada id inexistente no próprio campo, ex. `tematicas_secundarias_ids.1`), `cadastrar` (reúne todos os erros antes de lançar `ValidacaoError`; sem coordenadas próprias herda as do local, se houver; `visivel=True`; `criado_em` e `atualizado_em` = agora; `commit()`), `obter_admin` (inexistente → `NaoEncontradoError`) (depende de T033, T034)
- [X] T036 [US1] Criar `app/modules/trabalhos/router.py` com `router_admin`: `POST /admin/trabalhos` (201, `TrabalhoAdminResponse`, cabeçalho `Location: /api/v1/trabalhos/{id}`) e `GET /admin/trabalhos/{id}`; registrar em `app/main.py` (depende de T035)

- [X] T077 [US1] PDF do trabalho (acrescentada depois): `app/core/storage.py` (gravar em blocos com SHA-256 e limite, remover, listar); `app/modules/produtos/{schemas,repository,service,router}.py` com `ArquivoResponse`, `ArquivoRepository`, `ProdutoService.receber_arquivo`/`conferir_arquivo`, limpeza de arquivos sem uso e `POST /admin/arquivos` (PDF até 50 MB, assinatura `%PDF-`); registrar o router em `app/main.py`
- [X] T078 [US1] Coluna `trabalhos.arquivo_id` (FK única para `arquivos`, opcional no banco) em `trabalhos/models.py` e migration `0003_pdf_do_trabalho.py`; `TrabalhoCreate.arquivo_id` obrigatório, conferido por `TrabalhoService` (existe, finalidade `documento_pdf`, sem outro dono, erro em `arquivo_id`); `arquivo` nas respostas administrativa e pública
- [X] T079 [US2] `GET /trabalhos/{id}/arquivo` público em `trabalhos/router.py` (`FileResponse`, `Range`, `attachment` por padrão e `inline` com `exibir=true`, `nosniff`); trabalho oculto, inexistente ou sem PDF respondem o mesmo 404

**Checkpoint**: trabalho cadastrado e publicado pela área restrita; operações sem token recusadas com 401

---

## Phase 5: User Story 2 - Encontrar e consultar um trabalho (Priority: P1) 🎯 MVP

**Goal**: o visitante busca por texto livre, pagina e ordena os resultados e abre a página completa do trabalho.

**Independent Test**: sem token, buscar `inundacao`, `Inundação` e `inundações` (mesmo total), pedir página além da
última (lista vazia com total), abrir um trabalho e seguir temática, local e orientação com contagens iguais às
listas; trabalho oculto responde 404. Quickstart, cenários 5 (consulta pública), 6 e 7.

- [X] T037 [US2] Criar `app/shared/busca.py` (parte simples): enums `Operador` (`e`, `ou`, `nao`), `Campo` (`todos`, `titulo`, `autoria`, `orientacao`, `palavras_chave`, `resumo`, `local`, `produto`) e `Ordem` (`recentes`, `relevancia`, `titulo`); `Criterio` (dataclass); `ParametrosBusca` com `criterios`, filtros `tematica_id`, `local_id`, `orientador_id` (listas) e `ordem`; conversão de `q` em `Criterio(e, todos, q)`; descarte de termos vazios; `tem_termo_positivo(parametros)`
- [X] T038 [US2] Implementar em `app/modules/trabalhos/repository.py` as condições de busca: para cada palavra do termo (R2), `plainto_tsquery('portuguese', normalizar_busca(:palavra))`, descartando palavras sem valor de busca; em "todos os campos" a palavra pode estar em `trabalhos.busca` OU no nome da temática principal/secundárias, do local, do orientador, do coorientador (por junção com as colunas `busca` das listas) OU em nome/descrição de produto do trabalho (`EXISTS` em `produtos.busca`); todas as palavras devem ser encontradas (FR-022, FR-023); filtros por `tematica_id` (principal ou secundária, FR-029), `local_id` e `orientador_id` (só a orientação, FR-011); `buscar(condicoes, ordem, offset, limite) -> (linhas, total)` com ordenação `recentes` (`ano DESC, criado_em DESC, id`), `relevancia` (`ts_rank DESC, id`) e `titulo` (`titulo COLLATE "pt-BR-x-icu", id`); total obtido em consulta própria quando a página vem vazia; quantidade de produtos por resultado
- [X] T039 [P] [US2] Criar `app/shared/referencia.py` com a referência ABNT NBR 6023 conforme R14: `referencia_trabalho(autores, titulo, ano, natureza, tipo_nome, link, acesso_em) -> Referencia(texto, destaque)` (formato de dissertação do protótipo; demais tipos com "Disponível em" e "Acesso em"); até três autores separados por ponto e vírgula, quatro ou mais com o primeiro e "et al."; "Filho", "Júnior", "Neto" e "Sobrinho" acompanham o sobrenome; `destaque` é o título
- [X] T040 [US2] Acrescentar a `app/modules/trabalhos/schemas.py`: `CriterioResponse`, `TrabalhoResumoResponse` (`id`, tipo, `ano`, `titulo`, `autores`, orientador, temática principal, local, `quantidade_produtos`) e `TrabalhoResponse` (dados bibliográficos, nomes das classificações, textos em linguagem acessível preenchidos, local, coordenadas, link, `fonte` com Programa "PPGGRD/UFPA", autoria, link e datas, `referencia`, `produtos` (lista vazia até a US7), `semelhantes` com as quantidades por temática principal, local e orientação, e `relacionados` com até 3 resumos)
- [X] T041 [US2] Implementar em `app/modules/trabalhos/repository.py`: `obter_publico(id)` (com `condicao_visivel`), `contar_semelhantes(trabalho)` (mesma temática principal contando principal ou secundária, mesmo local, mesma orientação, incluindo o próprio trabalho, só visíveis) e `relacionados(trabalho, limite=3)` (mesma temática, sem o próprio, mais recentes)
- [X] T042 [US2] Implementar em `app/modules/trabalhos/service.py`: `buscar(parametros, paginacao) -> PaginaBusca[TrabalhoResumoResponse]` (`relevancia` sem termo positivo equivale a `recentes`; devolve critérios e filtros aplicados) e `obter_publico(id)` (oculto ou inexistente → o mesmo `NaoEncontradoError`; monta fonte, referência, semelhantes e relacionados) (depende de T037 a T041)
- [X] T043 [US2] Criar `router` público em `app/modules/trabalhos/router.py`: `GET /trabalhos` (`q`, `tematica_id`, `local_id`, `orientador_id` repetíveis, `ordem`, `pagina`, `tamanho`) → `PaginaBusca[TrabalhoResumoResponse]`, e `GET /trabalhos/{id}` → `TrabalhoResponse`; registrar em `app/main.py` (depende de T042)

**Checkpoint**: US1 + US2 formam a primeira versão utilizável (MVP)

---

## Phase 6: User Story 3 - Refinar a busca (Priority: P2)

**Goal**: busca avançada com vários pares campo + termo, período, classificação e filtros com contagens.

**Independent Test**: `criterio=e:titulo:cheia&criterio=nao:local:Marabá` sem Marabá; período 2023–2025 com os
extremos; `ano_inicial=2025&ano_final=2023` → 422; cada contagem de `/trabalhos/filtros` igual ao total da busca só
com aquela opção. Quickstart, cenários 8, 9 e 10.

- [X] T044 [US3] Completar `app/shared/busca.py`: parâmetro repetível `criterio=<operador>:<campo>:<termo>` lido com `split(":", 2)` (o termo pode conter `:`); operador ou campo inválido → `ValidacaoError` em `criterio.N`; avaliação da esquerda para a direita sem precedência, `nao` = "e não", no primeiro par restante `e`/`ou` ignorados e `nao` mantido (R5); `ParametrosBusca` com `ano_inicial`, `ano_final` (inicial maior que final → `ValidacaoError` em `ano_final` com "O ano final deve ser igual ou posterior ao inicial."), filtros repetíveis `ano`, `tipo_producao_id`, `tematica_id`, `linha_pesquisa_id`, `orientador_id`, `local_id`, `tipo_produto_id`, além de `com_produto` e `com_coordenadas`; dependência FastAPI `parametros_busca()` com `Query` para todos os parâmetros, reutilizável pelos routers de trabalhos e produtos
- [X] T045 [US3] Completar as condições em `app/modules/trabalhos/repository.py`: por campo, `busca @@ q AND ts_filter(busca, '{a}') @@ q` para título (A), palavras-chave (B), autoria (C) e resumo (D); orientação e local pela coluna `busca` da lista; produto por `EXISTS` em `produtos.busca`; combinação dos critérios conforme a avaliação de T044; período inclusivo; grupos de filtro com opções somadas por `IN`/`OR` e grupos combinados por `AND` (FR-028); grupo "produto anexado" soma `com_produto` e `tipo_produto_id` (R6); `com_coordenadas` exige latitude preenchida
- [X] T046 [US3] Implementar `contar_filtros(parametros)` em `app/modules/trabalhos/repository.py`: CTE materializada com os trabalhos visíveis que atendem à busca e ao período; para cada grupo (`ano`, `tipo_producao`, `tematica` principal + secundárias, `linha_pesquisa`, `orientador`, `local`, `tipo_produto`, `com_produto`) a contagem aplica os filtros dos demais grupos e não o do próprio; rótulos pelos nomes das listas; devolve só opções com quantidade ≥ 1 e as já selecionadas
- [X] T047 [US3] Acrescentar a `app/modules/trabalhos/schemas.py` `OpcaoFiltroResponse` (`valor`, `rotulo`, `quantidade`) e `FiltrosResponse` (grupos `ano`, `tipo_producao`, `tematica`, `linha_pesquisa`, `orientador`, `local`, `tipo_produto` e `com_produto` com quantidade); implementar `filtros(parametros)` em `app/modules/trabalhos/service.py` e fazer `buscar` aceitar o `ParametrosBusca` completo
- [X] T048 [US3] Atualizar `app/modules/trabalhos/router.py`: `GET /trabalhos` passa a usar `parametros_busca()`; criar `GET /trabalhos/filtros` → `FiltrosResponse`, declarado antes de `GET /trabalhos/{id}`

**Checkpoint**: busca avançada e filtros com contagens coerentes (SC-005)

---

## Phase 7: User Story 4 - Manter os trabalhos cadastrados (Priority: P2)

**Goal**: painel com números e pendências, lista restrita com pesquisa e situação, edição, ocultar/mostrar e exclusão.

**Independent Test**: ocultar (404 público, fora das buscas e contagens, presente no painel), mostrar (volta completo,
`atualizado_em` igual), editar (`atualizado_em` muda, visibilidade mantida), excluir (404). Quickstart, cenários 11,
12 e 18.

- [X] T049 [US4] Acrescentar a `app/modules/trabalhos/schemas.py`: `TrabalhoUpdate` (mesmos campos e validadores de `TrabalhoCreate`, reaproveitando os validadores), `VisibilidadeUpdate` (`visivel: bool`), `TrabalhoAdminResumoResponse` (`id`, `titulo`, `autores`, `ano`, tipo, `visivel`, `sem_coordenadas`, `atualizado_em`) e `PainelResponse` (`publicados`, `ocultos`, `sem_coordenadas`)
- [X] T050 [US4] Implementar em `app/modules/trabalhos/repository.py`: `obter_para_edicao(id)` com `SELECT ... FOR UPDATE`, `substituir_secundarias`, `excluir`, `listar_admin(q, situacao, sem_coordenadas, offset, limite)` (`q` em título ou autoria com `normalizar_busca(...) LIKE '%' || normalizar_busca(:q) || '%'`, parametrizado; `situacao` `todos`/`visiveis`/`ocultos`; ordenação `criado_em DESC, id`; inclui ocultos) e `totais_painel()` em uma consulta
- [X] T051 [US4] Implementar em `app/modules/trabalhos/service.py`: `editar` (bloqueia a linha, confere referências, herda coordenadas do local quando vierem vazias, `atualizado_em` = agora, visibilidade inalterada, `commit()`; vale a última gravação), `alterar_visibilidade` (não muda `atualizado_em`), `excluir` (definitivo, removendo também o PDF do trabalho do disco depois do `commit()`), `listar_admin` e `painel` (depende de T049, T050)
- [X] T052 [US4] Acrescentar ao `router_admin` de `app/modules/trabalhos/router.py`: `GET /admin/painel` → `PainelResponse`, `GET /admin/trabalhos` (`q`, `situacao`, `sem_coordenadas`, paginação) → `Pagina[TrabalhoAdminResumoResponse]`, `PUT /admin/trabalhos/{id}`, `PATCH /admin/trabalhos/{id}/visibilidade` e `DELETE /admin/trabalhos/{id}` (204). Declarar `GET /admin/trabalhos` antes de `GET /admin/trabalhos/{id}`

- [X] T075 [US4] Criar `tests/modules/trabalhos/__init__.py` e `tests/modules/trabalhos/test_trabalhos.py` com um único teste `test_ciclo_trabalho` (caminho feliz): cria um orientador pela API, busca ids das listas iniciais (migration `0002`) por `GET /api/v1/listas/{lista}`, `POST /api/v1/admin/trabalhos` (201; corpo valida com `TrabalhoAdminResponse`; linha no banco com `visivel = true`) → `PUT /api/v1/admin/trabalhos/{id}` com novo título (200; título alterado e `atualizado_em` posterior no banco) → `DELETE` (204; linha ausente no banco). Remove o orientador no fim. Sem produtos e sem testes de erro (depende de T052, T073, T074)

**Checkpoint**: manutenção completa do catálogo pela área restrita

---

## Phase 8: User Story 6 - Explorar por temática e por mapa (Priority: P3)

**Goal**: temáticas com contagem, pontos do mapa com quantidade e temática mais frequente, e dados da página inicial.

**Independent Test**: cada contagem de `/tematicas` igual ao total de `/trabalhos?tematica_id=…`; cada local de `/mapa`
igual a `/trabalhos?local_id=…&com_coordenadas=true`; trabalho sem coordenadas fora do mapa e presente na busca.
Quickstart, cenário 14. Depende de `com_coordenadas` (US3).

- [ ] T053 [US6] Acrescentar a `app/modules/trabalhos/schemas.py`: `TematicaContagemResponse` (`id`, `nome`, `quantidade`), `LocalMapaResponse` (`id`, `nome`, `latitude`, `longitude`, `quantidade`, `tematica_mais_frequente` com `id` e `nome`) e `InicioResponse` (`total_trabalhos`, `total_dissertacoes`, `total_locais`, `recentes: list[TrabalhoResumoResponse]`)
- [ ] T054 [US6] Implementar em `app/modules/trabalhos/repository.py`: `contar_por_tematica()` (todas as temáticas, inclusive com zero, contando principal ou secundária de trabalhos visíveis, ordenadas pelo nome), `pontos_mapa()` (locais com trabalhos visíveis e com coordenadas; posição = coordenadas do local ou, sem elas, do trabalho mais recente do local; temática principal mais frequente, desempate pelo nome) e `totais_inicio()` (dissertações por `tipos_producao.natureza = 'dissertacao'`; locais distintos com trabalho visível)
- [ ] T055 [US6] Implementar em `app/modules/trabalhos/service.py` `tematicas()`, `mapa()` e `inicio()`; a quantidade de recentes segue o protótipo `docs/prototipo-ppggrd.html` (conferir quantos cartões a seção de recentes mostra) e reutiliza `buscar` com ordem `recentes`
- [ ] T056 [US6] Acrescentar ao `router` público de `app/modules/trabalhos/router.py` `GET /inicio`, `GET /tematicas` e `GET /mapa`

**Checkpoint**: exploração por temática e mapa com contagens iguais às listas

---

## Phase 9: User Story 7 - Anexar e oferecer produtos (Priority: P3)

**Goal**: envio de arquivos, produtos validados por tipo no cadastro e na edição do trabalho, e página pública do
produto com download.

**Independent Test**: enviar um PDF de 60 MB (413 com 50 MB), anexar um produto de cada tipo, abrir cada página sem
token, executar a ação principal e conferir o SHA-256 do executável baixado; ocultar o trabalho torna produto e arquivo
404. Quickstart, cenários 4 (produto), 11, 15, 16 e 18.

- [X] T057 [P] [US7] (feito em T077) Criar `app/core/storage.py`: `caminho(arquivo_id) -> Path` sob `settings.arquivos_dir`; `async gravar(arquivo_id, fluxo, limite_bytes) -> (tamanho, sha256, primeiros_bytes)` que copia em blocos fora do event loop (`anyio.to_thread`), calcula o SHA-256, interrompe e apaga ao passar do limite (lança `ArquivoMuitoGrandeError(limite_bytes)`); `async remover(ids)`; `listar_ids()` dos arquivos no disco
- [ ] T058 [P] [US7] Criar `app/modules/produtos/schemas.py`: `ArquivoResponse` (`id`, `finalidade`, `nome`, `formato`, `tamanho_bytes`, `sha256`); `ImagemCreate` (`arquivo_id`, `texto_alternativo` 1..300 obrigatório); base comum (`tipo_produto_id`, `nome` 1..200, `descricao` obrigatória, `licenca`/`plataforma`/`versao` ≤ 200 opcionais, `data` opcional, `instrucoes: list[str] = []`, `imagens` até 5) com `extra="forbid"`; um `Create` por regra em união discriminada por `regra`: `sistema_web` (`link` `https://` obrigatório; arquivo não aceito), `aplicativo_movel` (`link` `https://` em `play.google.com` ou `apps.apple.com`; `plataforma` obrigatória; arquivo não aceito), `programa_executavel` (`arquivo_id`, `plataforma`, `versao` obrigatórios; link não aceito), `documento_pdf` (`arquivo_id` obrigatório; link não aceito), `outro` (`link` `https://` ou `arquivo_id`, ou ambos, com `field_validator` em `arquivo_id`); `Update` de cada regra com `id` opcional; `ProdutoResumoResponse`, `AcaoResponse` (`tipo`, `url`, `loja` opcional) e `ProdutoResponse` (nome, tipo, descrição, trabalho de origem, autoria, data, versão, licença, plataforma, instruções, imagens com texto alternativo, `referencia`, `arquivo` com nome, formato, tamanho e `sha256` só em programas, `acoes`). Nenhum campo sobre verificação de vírus (FR-045)
- [ ] T059 [US7] Criar `app/modules/produtos/repository.py`: `incluir_arquivo`, `obter_arquivos(ids)`, `arquivos_em_uso(ids)`, `arquivos_sem_uso(antes_de)` (sem produto e sem imagem há mais de 24 horas), `excluir_arquivos(ids)`, `produtos_do_trabalho(trabalho_id)` com imagens e arquivos, `incluir`/`atualizar`/`excluir` produto e imagens, `obter_publico(id)` e `obter_imagem_publica(produto_id, imagem_id)` com `condicao_visivel()` do repository de trabalhos (depende de T018)
- [X] T060 [US7] (feito em T077, sem a regra de imagens e produtos) Criar `app/modules/produtos/service.py` `ProdutoService.receber_arquivo(finalidade, nome, fluxo)`: só o nome base, sem caminho; formato pela extensão em minúsculas; formatos e limites por finalidade conforme data-model.md (`programa_executavel`: exe, msi, zip, dmg, appimage, 200 MB; `documento_pdf`: pdf, 50 MB; `outro`: qualquer, 200 MB; `imagem`: png, jpg, jpeg, webp, 5 MB; 1 MB = 1.048.576 bytes); assinatura conferida em PDF (`%PDF-`) e imagens (PNG, JPEG, `RIFF....WEBP`); `tipo_mime` definido pelo servidor; grava o registro e faz `commit()`; em seguida remove arquivos sem uso há mais de 24 horas e arquivos do disco sem registro (R8) (depende de T057 a T059)
- [ ] T061 [US7] Implementar em `app/modules/produtos/service.py` `sincronizar_produtos(trabalho, produtos_entrada) -> (erros, arquivos_a_remover)` sem `commit()`: confere se `regra` corresponde à do tipo escolhido (`produtos.N.regra`), se cada arquivo existe, tem a finalidade compatível (programa → `programa_executavel`, PDF → `documento_pdf`, outro → `outro`, imagens → `imagem`) e não pertence a outro produto; produto com `id` é atualizado, sem `id` é criado e o ausente é removido; arquivo substituído entra em `arquivos_a_remover`; grava `ordem` pela posição
- [ ] T062 [US7] Integrar produtos aos trabalhos: em `app/modules/trabalhos/schemas.py` acrescentar `produtos` (lista da união discriminada) a `TrabalhoCreate` e `TrabalhoUpdate`, `produtos` a `TrabalhoAdminResponse` e `ProdutoResumoResponse` a `TrabalhoResponse.produtos`; em `app/modules/trabalhos/service.py` chamar `ProdutoService.sincronizar_produtos` em `cadastrar` e `editar`, juntar os erros aos do trabalho antes do `ValidacaoError`, atualizar `atualizado_em` mesmo se só os produtos mudarem e remover os arquivos do disco depois do `commit()`; em `excluir`, coletar os arquivos do trabalho, fazer `commit()` e depois removê-los do disco (FR-014)
- [ ] T063 [US7] Implementar em `app/modules/produtos/service.py` `obter_publico(id)` (oculto ou inexistente → `NaoEncontradoError`), montando `acoes` conforme a tabela de `contracts/api.md` (`acessar_sistema`; `abrir_loja` com `loja` Google Play ou App Store pelo domínio; `baixar_programa`; `ver_pdf` com `url` `/api/v1/produtos/{id}/arquivo?exibir=true` e `baixar_pdf`; `abrir_link` e/ou `baixar_arquivo`) e a referência do produto por `app/shared/referencia.py` (acrescentar `referencia_produto`: "SOBRENOME, Nome. Nome do produto. Versão X. Belém: PPGGRD/UFPA, Ano. Tipo.", sem data vale o ano do trabalho); `obter_arquivo_publico(id)` e `obter_imagem_publica(produto_id, imagem_id)` devolvem caminho, nome, `tipo_mime` e se pode ser exibido inline (só PDF com `exibir` e imagens)
- [ ] T064 [US7] (`POST /admin/arquivos` feito em T077) Criar `app/modules/produtos/router.py`: `router_admin` com `POST /admin/arquivos` (`multipart`: `finalidade` em `Form`, `arquivo` em `UploadFile`; passa ao service só `arquivo.filename` e `arquivo.file`) → 201 `ArquivoResponse`; `router` público com `GET /produtos/{id}` → `ProdutoResponse`, `GET /produtos/{id}/arquivo` (`FileResponse` com suporte a `Range`/206, `Content-Disposition: attachment` salvo PDF com `exibir=true`, `X-Content-Type-Options: nosniff`) e `GET /produtos/{id}/imagens/{imagem_id}`; registrar em `app/main.py`

**Checkpoint**: produtos anexados, validados por tipo e oferecidos ao público junto com o trabalho visível

---

## Phase 10: User Story 8 - Buscar produtos diretamente (Priority: P3)

**Goal**: busca de produtos com os mesmos critérios e filtros, contagens de produtos e totais separados.

**Independent Test**: `GET /produtos?q=<palavra do nome>` traz o produto com tipo, descrição e trabalho de origem;
`tipo_produto_id` filtra; `/produtos/filtros` conta produtos; `/trabalhos?com_produto=true` só traz trabalhos com
produto disponível. Quickstart, cenário 17. Depende de US3 e US7.

- [ ] T065 [US8] Acrescentar a `app/modules/produtos/repository.py` `buscar(parametros, ordem, offset, limite)` e `contar_filtros(parametros)`: produtos de trabalhos visíveis; `todos` e `produto` olham só `produtos.busca`; os demais campos, o período e os filtros de classificação reutilizam as condições do repository de trabalhos sobre o trabalho de origem (R7); `tipo_produto_id` filtra o produto; ordem `recentes` pelo trabalho de origem, `relevancia` por `ts_rank` de `produtos.busca`, `titulo` pelo nome do produto; contagens de produtos, não de trabalhos (R6)
- [ ] T066 [US8] Completar `ProdutoResumoResponse` em `app/modules/produtos/schemas.py` (`id`, `nome`, tipo, `descricao`, trabalho de origem com `id`, `titulo` e `ano`) e implementar `buscar` e `filtros` em `app/modules/produtos/service.py` (`relevancia` sem termo positivo equivale a `recentes`)
- [ ] T067 [US8] Acrescentar ao `router` público de `app/modules/produtos/router.py` `GET /produtos` (`parametros_busca()`, ordem e paginação) → `PaginaBusca[ProdutoResumoResponse]` e `GET /produtos/filtros` → `FiltrosResponse`, ambos declarados antes de `GET /produtos/{id}`

**Checkpoint**: todas as histórias funcionando de forma independente

---

## Phase 11: Polish & Cross-Cutting Concerns

**Purpose**: portões de qualidade, documentação OpenAPI e validação final

- [ ] T068 [P] Revisar todos os routers (`app/modules/*/router.py`): `summary`, `description`, `response_model`, `status_code`, `responses` com os erros possíveis em `application/problem+json`, e `tags`; conferir em `/docs` que só os endpoints públicos de `contracts/api.md` dispensam token
- [ ] T069 Rodar os portões e corrigir até passarem: `docker compose exec api ruff check .`, `ruff format --check .`, `mypy app`, `alembic check` e `pytest`
- [ ] T070 Executar o roteiro completo de `specs/001-catalogo-producao-academica/quickstart.md` (seções 1 a 3, cenários 1 a 19) e corrigir as divergências
- [ ] T071 Medir o SC-004 conforme a seção 4 do quickstart (1.000 trabalhos em banco de homologação, 50 visitantes com pausas, `/trabalhos` e `/trabalhos/filtros`); se o percentil 95 passar de 2 s, aplicar o tratamento de R3 (mais CPU ao banco, depois menor peso do resumo) e registrar o resultado em `specs/001-catalogo-producao-academica/research.md`
- [ ] T072 [P] Remover o comentário "SYNC IMPACT REPORT (temporário: remover antes do commit)" do topo de `.specify/memory/constitution.md`
- [ ] T076 Rodar `docker compose exec api pytest` e confirmar que os dois testes (T074 e T075) passam e não deixam dados no banco (contas de teste, orientadores e trabalhos removidos)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: sem dependências
- **Foundational (Phase 2)**: depende do Setup; bloqueia todas as histórias
- **US5 (Phase 3)**: depende da Foundational; antecipada porque a US1 precisa de um orientador cadastrado
- **US1 (Phase 4)**: depende da US5 (`ClassificacaoService.obter_existentes` e a inclusão de orientador)
- **US2 (Phase 5)**: depende da US1 (trabalhos para buscar e `condicao_visivel`)
- **US3 (Phase 6)**: depende da US2 (amplia `busca.py` e as condições do repository)
- **US4 (Phase 7)**: depende da US1; pode correr em paralelo com US2/US3 por outra pessoa, coordenando os arquivos de `trabalhos/`
- **US6 (Phase 8)**: depende da US2 e de `com_coordenadas` da US3
- **US7 (Phase 9)**: depende da US1; a integração com edição e exclusão (T062) depende da US4
- **US8 (Phase 10)**: depende da US3 e da US7
- **Polish (Phase 11)**: depende das histórias desejadas

### Story Completion Order

```text
Setup → Foundational → US5 → US1 → US2 → US3 → US6
                              │      └─────────┐
                              ├→ US4 ──→ US7 ──┴→ US8
```

### Within Each User Story

- Schemas e repository antes do service; service antes do router
- Tarefas no mesmo arquivo (`trabalhos/schemas.py`, `repository.py`, `service.py`, `router.py`) são sequenciais
- Encerrar cada história com Ruff, Mypy e os cenários dela no quickstart

### Parallel Opportunities

- Setup: T003, T004 e T005 juntas
- Foundational: T009 a T014 juntas após T008; T015 e T016 juntas; T022, T023 juntas; T027 em paralelo com T025–T026
- US5: T029 e T030 juntas
- US2: T039 (referência ABNT) em paralelo com T037–T038
- US7: T057 e T058 juntas
- Polish: T068 e T072 em paralelo
- Entre histórias: US4 e US2/US3 podem seguir em paralelo depois da US1, mas tocam os mesmos arquivos de `trabalhos/`, então exigem coordenação de merge

---

## Parallel Example: Foundational

```text
Task: "T009 Criar app/core/database.py"
Task: "T010 Criar app/core/exceptions.py"
Task: "T011 Criar app/core/security.py"
Task: "T012 Criar app/shared/base_model.py"
Task: "T013 Criar app/shared/base_schema.py"
Task: "T014 Criar app/shared/pagination.py"
```

## Parallel Example: User Story 5

```text
Task: "T029 [US5] Criar app/modules/classificacoes/schemas.py"
Task: "T030 [US5] Criar app/modules/classificacoes/repository.py"
```

## Parallel Example: User Story 7

```text
Task: "T057 [US7] Criar app/core/storage.py"
Task: "T058 [US7] Criar app/modules/produtos/schemas.py"
```

---

## Implementation Strategy

### MVP First (US5 mínima + US1 + US2)

1. Phase 1: Setup
2. Phase 2: Foundational
3. Phase 3: US5 (necessária para cadastrar orientadores)
4. Phase 4: US1 e Phase 5: US2
5. **PARAR E VALIDAR**: quickstart, cenários 1 a 7 e 19
6. Demonstrar a primeira versão utilizável

### Incremental Delivery

1. Setup + Foundational + US5 → listas gerenciáveis
2. US1 + US2 → MVP: cadastro, busca simples e página do trabalho
3. US3 → busca avançada e filtros
4. US4 → painel e manutenção
5. US6 → temáticas, mapa e início
6. US7 → produtos e arquivos
7. US8 → busca de produtos
8. Polish → portões, quickstart completo e SC-004

---

## Notes

- [P] = arquivos diferentes, sem dependência pendente
- [USn] liga a tarefa à história da spec, para rastreabilidade
- Testes: apenas T074 e T075 (caminho feliz de adição, edição e exclusão); cada checkpoint é validado também com os portões de qualidade e o quickstart
- T073 a T076 foram acrescentadas depois da numeração original e ficam na fase da história que testam
- Fazer commit ao fim de cada tarefa ou grupo lógico
- Evitar: tarefas vagas, conflitos no mesmo arquivo, dependências entre histórias que quebrem a independência
