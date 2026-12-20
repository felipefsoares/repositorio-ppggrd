# Implementation Plan: Catálogo da Produção Acadêmica do PPGGRD/UFPA

**Branch**: `001-catalogo-producao-academica` | **Date**: 2026-12-17 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/001-catalogo-producao-academica/spec.md`

## Summary

API RESTful que guarda o catálogo do Programa, publica a busca e a consulta de trabalhos e produtos e oferece a área
restrita de cadastro. Será feita em FastAPI assíncrono, com PostgreSQL 16 como único banco, em quatro módulos de
domínio (`contas`, `classificacoes`, `trabalhos`, `produtos`) e três serviços Docker (`api`, `db`, `pgadmin`). A busca
usa os recursos de texto do próprio PostgreSQL; os arquivos dos produtos ficam em um volume.

## Technical Context

**Language/Version**: Python 3.12

**Primary Dependencies**: FastAPI, Pydantic v2, pydantic-settings, SQLAlchemy 2.0 (`>=2.0,<2.1`), asyncpg, Alembic;
complementares: uvicorn, PyJWT, pwdlib (Argon2), python-multipart ([R16](research.md))

**Storage**: PostgreSQL 16 (`postgres:16-alpine`); volume Docker para os arquivos enviados

**Testing**: `pytest` + `pytest-asyncio` + `httpx.AsyncClient` (transporte ASGI), no grupo `dev`. Poucos testes, só de
caminho feliz, para adição, edição e exclusão (classificações e trabalhos), validando contrato (corpo conforme o schema
de resposta), status HTTP e estado do banco. Além deles, Ruff, Mypy e o roteiro manual do [quickstart](quickstart.md)

**Target Platform**: containers Linux; desenvolvimento em qualquer sistema com Docker

**Project Type**: web service (somente a API; as telas são de outro projeto)

**Performance Goals**: 95% das buscas em até 2 s, com 1.000 trabalhos e 50 visitantes simultâneos (SC-004)

**Constraints**: API stateless; arquivos de até 200 MB; mudanças visíveis ao público em até 5 s (SC-003)

**Scale/Scope**: cerca de 1.000 trabalhos, equipe pequena, 26 endpoints, 12 tabelas

## Constitution Check

*GATE: verificado antes da Fase 0 e refeito após a Fase 1. Resultado: aprovado, sem desvios.*

| Princípio | Como o plano atende | Situação |
|-----------|---------------------|----------|
| I. Camadas por domínio | Quatro módulos, cada um só com os cinco arquivos e `__init__.py`; código comum em `core` e `shared` | Conforme |
| II. Responsabilidades | Routers delegam; Services sem objetos HTTP; Repositories só com `select()` e CRUD | Conforme |
| III. Contratos | Schemas Create, Update e Response separados; nenhum modelo do banco retornado | Conforme |
| IV. Persistência | `AsyncSession` com asyncpg; esquema só por Alembic; commit somente no Service | Conforme |
| V. Erros | Exceções de domínio convertidas só em `core/exceptions.py`, em RFC 7807 | Conforme |
| VI. Docker e ambiente | Tudo em containers; `uv`; variáveis lidas só em `core/config.py` | Conforme |
| VII. Segurança e tipagem | JWT em tudo, menos nos endpoints do FR-002; Argon2; Ruff e Mypy estrito; testes só de caminho feliz (adição, edição, exclusão) com pytest e cliente HTTP assíncrono | Conforme |

- O serviço `pgadmin` é acrescentado aos dois que a constituição exige, sem substituir nenhum.
- Não há endpoint de saúde: o FR-002 não o inclui entre os públicos ([R17](research.md)).

## Project Structure

### Documentation (this feature)

```text
specs/001-catalogo-producao-academica/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── api.md
│   └── cli.md
└── tasks.md             # criado por /speckit-tasks
```

### Source Code (repository root)

```text
.
├── Dockerfile
├── docker-compose.yml
├── .dockerignore
├── .env.example
├── .gitattributes                 # fim de linha LF
├── .gitignore                     # inclui .env
├── pyproject.toml
├── uv.lock
├── alembic.ini
├── alembic/
│   ├── env.py                     # execução assíncrona
│   ├── script.py.mako
│   └── versions/
│       ├── 0001_esquema_inicial.py
│       └── 0002_listas_iniciais.py
├── tests/
│   ├── conftest.py                # cliente HTTP, sessão do banco, conta de teste e token
│   └── modules/
│       ├── classificacoes/test_classificacoes.py
│       └── trabalhos/test_trabalhos.py
└── app/
    ├── main.py                    # aplicação, CORS, routers e handlers
    ├── core/
    │   ├── config.py
    │   ├── database.py
    │   ├── security.py            # JWT e hash de senha
    │   ├── exceptions.py          # exceções base e Problem Details
    │   └── storage.py             # arquivos no volume
    ├── shared/
    │   ├── base_model.py          # Base, convenção de nomes, chave UUID
    │   ├── base_schema.py         # BaseModel com from_attributes
    │   ├── busca.py               # critérios, filtros e normalização de termos
    │   ├── pagination.py
    │   ├── referencia.py          # ABNT NBR 6023
    │   ├── dependencies.py        # sessão e conta autenticada
    │   └── cli.py                 # comandos de contas
    └── modules/
        ├── contas/
        ├── classificacoes/
        ├── trabalhos/
        └── produtos/              # cada um: router, schemas, models, repository, service
```

**Structure Decision**: a estrutura obrigatória da constituição, com arquivos a mais apenas em `core` e `shared`.
Entre domínios, os Services dependem em um só sentido: `trabalhos` → `produtos` → `classificacoes`. Nas consultas, o
Repository de `produtos` reutiliza as condições de busca do Repository de `trabalhos`, que só importa os modelos de
`produtos`. Não há importação circular.

## 1. Infraestrutura Docker

```yaml
name: ppggrd

services:
  api:
    build: .
    command: uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload --reload-dir app
    env_file: .env
    environment:
      ARQUIVOS_DIR: /dados/arquivos
      WATCHFILES_FORCE_POLLING: "true"
    ports:
      - "${API_PORT:-8000}:8000"
    volumes:
      - .:/code
      - arquivos:/dados/arquivos
    depends_on:
      db:
        condition: service_healthy
    networks: [ppggrd]

  db:
    image: postgres:16-alpine
    environment:
      POSTGRES_USER: ${POSTGRES_USER}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
      POSTGRES_DB: ${POSTGRES_DB}
    volumes:
      - pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -h 127.0.0.1 -U $$POSTGRES_USER -d $$POSTGRES_DB"]
      interval: 5s
      timeout: 5s
      retries: 10
    networks: [ppggrd]

  pgadmin:
    image: dpage/pgadmin4:latest
    environment:
      PGADMIN_DEFAULT_EMAIL: ${PGADMIN_DEFAULT_EMAIL}
      PGADMIN_DEFAULT_PASSWORD: ${PGADMIN_DEFAULT_PASSWORD}
    ports:
      - "127.0.0.1:${PGADMIN_PORT:-5050}:80"
    configs:
      - source: pgadmin_servers
        target: /pgadmin4/servers.json
    volumes:
      - pgadmin:/var/lib/pgadmin
    depends_on:
      db:
        condition: service_healthy
    networks: [ppggrd]

configs:
  pgadmin_servers:
    content: |
      {"Servers": {"1": {"Name": "PPGGRD", "Group": "Servers", "Host": "db", "Port": 5432,
       "MaintenanceDB": "${POSTGRES_DB}", "Username": "${POSTGRES_USER}", "SSLMode": "prefer"}}}

volumes:
  pgdata:
  arquivos:
  pgadmin:

networks:
  ppggrd:
```

- O `db` não publica porta. O pgAdmin só atende na própria máquina.
- **Dockerfile**: `python:3.12-slim`, binário `uv` copiado da imagem oficial, `UV_PROJECT_ENVIRONMENT=/opt/venv`,
  `uv sync --frozen` com o grupo `dev` (Ruff e Mypy precisam rodar no container).
- **Primeiro `uv.lock`**: gerado sem Python no host, com a imagem oficial do `uv` e o projeto montado.
- **`.env.example`**: todas as variáveis, sem valores reais.

| Variável | Uso |
|----------|-----|
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Banco |
| `DATABASE_URL` | `postgresql+asyncpg://usuario:senha@db:5432/banco` |
| `JWT_SECRET` | Obrigatória, mínimo de 32 caracteres; sem ela a API não inicia |
| `JWT_EXPIRA_MINUTOS` | Padrão 480 |
| `CORS_ORIGINS` | Endereços do WebApp |
| `PGADMIN_DEFAULT_EMAIL`, `PGADMIN_DEFAULT_PASSWORD` | Acesso ao pgAdmin |
| `API_PORT`, `PGADMIN_PORT` | Padrão 8000 e 5050 |

## 2. Persistência e conexão

- **`core/config.py`**: classe `Settings(BaseSettings)`, único ponto que lê variáveis. Segredos como `SecretStr`.
- **`core/database.py`**: `create_async_engine(DATABASE_URL, pool_pre_ping=True)`,
  `async_sessionmaker(expire_on_commit=False)` e `get_session`, que abre e fecha a sessão sem commit.
- **`shared/dependencies.py`**: `SessionDep`, com `Depends(get_session, scope="function")`, e `ContaAtualDep`, que
  valida o token, relê a conta e recusa contas inativas.
- **Transação**: um `commit()` por caso de uso, no Service. Quando `TrabalhoService` grava produtos, usa métodos de
  `ProdutoService` que não fazem commit.
- **Relacionamentos**: carregados com `selectinload` ou `joinedload`; carga implícita falha em modo assíncrono, então
  os relacionamentos usam `lazy="raise"`.

## 3. Migrations e modelagem

- Tabelas, tipos, restrições e carga inicial: [data-model.md](data-model.md).
- **`alembic/env.py`**: `async_engine_from_config` e `connection.run_sync`, com a URL vinda de `core/config.py` e os
  modelos dos quatro módulos importados.
- `Base.metadata` usa convenção de nomes para restrições, o que permite alterá-las em migrations futuras.

```text
docker compose exec api alembic revision --autogenerate -m "esquema inicial"
docker compose exec api alembic upgrade head
docker compose exec api alembic check
```

A migration gerada é revista antes de aplicar: a extensão `unaccent` e as funções `normalizar_busca` vêm antes das
tabelas e são escritas à mão.

## 4. Implementação em camadas

### `contas`

| Camada | Conteúdo |
|--------|----------|
| schemas | `TokenCreate`, `TokenResponse`, `ContaCreate`, `ContaResponse` |
| repository | Buscar por id e por e-mail; incluir |
| service | Autenticar com resposta única, permissões, criar, ativar, desativar, alterar perfil, redefinir senha |
| router | `/auth/login`, `/auth/me` |

### `classificacoes`

| Camada | Conteúdo |
|--------|----------|
| schemas | `ItemCreate`, `ItemUpdate`, `ItemPublicoResponse`, `ItemResponse` |
| repository | CRUD genérico pelo modelo da lista; contagem de usos por lista |
| service | Relaciona lista e modelo; nome único; coordenadas só em locais; recusa de exclusão com a quantidade de usos |
| router | `router` (`/listas`) e `router_admin` (`/admin/listas`) |

### `produtos`

| Camada | Conteúdo |
|--------|----------|
| schemas | Um `Create` e um `Update` por regra, em união discriminada; `ProdutoResumoResponse`, `ProdutoResponse`, `ArquivoResponse` |
| repository | Busca e contagens de produtos de trabalhos visíveis; consulta; arquivos e arquivos sem uso |
| service | Receber arquivo (formato, tamanho, assinatura, SHA-256); conferir tipo e arquivo; sincronizar produtos do trabalho; montar ações e referência; limpar arquivos sem uso |
| router | `router` (`/produtos`) e `router_admin` (`/admin/arquivos`) |

### `trabalhos`

| Camada | Conteúdo |
|--------|----------|
| schemas | `TrabalhoCreate`, `TrabalhoUpdate`, `VisibilidadeUpdate`, respostas de resumo, página, área restrita, início, temáticas, mapa, filtros e painel |
| repository | Condições de busca, lista, contagens, semelhantes, relacionados, temáticas, mapa, totais; CRUD |
| service | Conferir referências, herdar coordenadas, montar e combinar critérios, cadastrar, editar, ocultar, mostrar, excluir, montar a página do trabalho |
| router | `router` (`/trabalhos`, `/inicio`, `/tematicas`, `/mapa`) e `router_admin` (`/admin/trabalhos`, `/admin/painel`) |

### Regras comuns

- **Proteção**: todo `router_admin` é criado com a dependência de conta autenticada. Um endpoint novo nasce protegido.
- **Visibilidade**: toda consulta pública parte de uma única condição `visivel` no Repository, usada também em
  produtos, arquivos e contagens.
- **Validação**: regras sem banco nos schemas; regras com banco no Service, que reúne todos os erros antes de lançar
  `ValidacaoError` ([R9](research.md)).
- **Edição**: a linha do trabalho é bloqueada (`SELECT ... FOR UPDATE`), para que duas gravações simultâneas não se
  misturem; vale a última.
- **Arquivos**: leitura e gravação fora do event loop. O Service recebe nome e fluxo de bytes, não o objeto do FastAPI.
- **Paginação**: a ordenação sempre termina em `id`. Quando a página vem vazia, o total é obtido em consulta própria.
- **OpenAPI**: cada endpoint declara `summary`, `description`, `response_model`, status e erros em
  `application/problem+json`.

## 5. Testes automatizados (escopo mínimo)

- **Ferramentas**: `pytest`, `pytest-asyncio` e `httpx` no grupo `dev`; `[tool.pytest.ini_options]` com
  `asyncio_mode = "auto"` e escopo de loop `session` (o engine assíncrono não pode trocar de loop entre testes).
- **Cliente**: `httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://test")`, sem servidor no ar.
- **Banco**: o mesmo PostgreSQL do container, já migrado (`alembic upgrade head`). Os testes usam a `AsyncSession` do
  próprio `core/database.py` só para **conferir** o estado após cada chamada. Cada teste cria dados com nome único
  (sufixo `uuid4`) e remove o que criou ao final; nenhum depende de ordem ou de dados além da migration `0002`.
- **Conta e token**: a fixture `conta_token` cria uma conta de teste pelo `ContaService`, obtém o token por
  `POST /api/v1/auth/login` e remove a conta no fim.
- **O que cada teste verifica**: (1) status esperado (201, 200, 204); (2) corpo conforme o schema de resposta
  (`Schema.model_validate(resposta.json())`) e `Content-Type` `application/json`; (3) linha no banco após adicionar,
  alterada após editar, ausente após excluir.
- **Casos (apenas caminho feliz)**:

| Arquivo | Teste | Fluxo |
|---------|-------|-------|
| `test_classificacoes.py` | `test_ciclo_orientador` | `POST /admin/listas/orientadores` (201) → `PUT` renomeia (200) → `DELETE` (204) |
| `test_trabalhos.py` | `test_ciclo_trabalho` | `POST /admin/trabalhos` (201, com listas da migration `0002` e um orientador criado no teste) → `PUT /admin/trabalhos/{id}` muda o título (200, `atualizado_em` avança) → `DELETE` (204) |

- **Fora do escopo**: erros (401, 404, 409, 422), regras de borda, busca, filtros, arquivos, desempenho e testes
  unitários isolados. Seguem cobertos pelo roteiro do quickstart.
- **Execução**: `docker compose exec api pytest`.

## Ordem de implementação

1. Docker, configuração, banco, erros, Alembic e Ruff/Mypy.
2. Todos os modelos, `0001_esquema_inicial` e `0002_listas_iniciais`.
3. `contas`, com JWT e comandos.
4. `classificacoes` completo: sem orientador cadastrado não há como cadastrar trabalhos. Antecipa a História 5.
5. Cadastro e consulta de trabalhos e busca simples (Histórias 1 e 2): **primeira versão utilizável**.
6. Busca avançada e filtros (História 3); painel e manutenção (História 4).
7. Temáticas, mapa e início (História 6).
8. Arquivos e produtos (História 7); busca de produtos (História 8).
9. Portões de qualidade (incluindo `pytest`), roteiro do [quickstart](quickstart.md) e medição do SC-004.

Os testes entram junto das histórias: infraestrutura de testes após `contas` (passo 3), teste de classificações após o
passo 4 e teste de trabalhos após a edição e exclusão da História 4 (passo 6).

## Riscos

| Risco | Tratamento |
|-------|------------|
| SC-004 ainda não comprovado: o teste sem pausas passou de 2 s no pior caso ([R3](research.md)) | Medir com a API no passo 9 e, se preciso, dar mais CPU ao banco |
| Executáveis sem verificação de vírus, por decisão da spec | Servidos só como download, com SHA-256; a equipe responde pela procedência |
| Nomes reais dos orientadores ainda não fornecidos | Inclusão pela área restrita |
| `pgadmin4:latest` pode mudar entre instalações | Aceito por ser ferramenta de apoio |

## Complexity Tracking

Nenhum desvio da constituição a justificar.
