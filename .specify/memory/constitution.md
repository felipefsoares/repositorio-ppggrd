<!--
SYNC IMPACT REPORT (temporário: remover antes do commit)

Versão: template sem versão → 1.0.0 (primeira ratificação) → 1.1.0 (testes simples permitidos)

Emenda 1.1.0: Princípio VII passa a exigir poucos testes pytest de caminho feliz (adição, edição e
exclusão) com cliente HTTP assíncrono, validando contrato, status e banco; `pytest` entra na stack
e nos portões de qualidade; seção de estrutura define `tests/`.

Princípios modificados: nenhum (criação inicial)

Seções adicionadas:
- I. Arquitetura em Camadas Modularizada por Domínio
- II. Separação de Responsabilidades (INEGOCIÁVEL)
- III. Contratos e Serialização Explícitos
- IV. Persistência Assíncrona e Migrations
- V. Tratamento de Erros Centralizado
- VI. Docker-First e Configuração por Ambiente
- VII. Segurança, Tipagem e Velocidade de Entrega
- Stack Tecnológica e Estrutura do Projeto
- Fluxo de Desenvolvimento e Portões de Qualidade
- Governance

Seções removidas: nenhuma

Interpretações para revisão humana:
- Testes: a versão 1.0.0 não os exigia; a 1.1.0 os permite em escopo mínimo (caminho feliz de
  adição, edição e exclusão), seguindo a estrutura de tests/.
- JWT: exigido na área restrita; endpoints públicos do catálogo são declarados explicitamente,
  pois os requisitos do produto preveem busca pública (RF-01, RF-20, RNF-11).
- Migrations: alembic.ini e alembic/ ficam na raiz (a entrada não definia o local).

TODOs pendentes: nenhum
-->

# Produção PPGGRD API Constitution

Esta constituição rege a API RESTful do catálogo de produção acadêmica do PPGGRD/UFPA.
Os termos DEVE, NÃO DEVE, PROIBIDO e PODE têm sentido normativo: DEVE, NÃO DEVE e PROIBIDO são
obrigações verificáveis; PODE indica uma opção permitida.

## Core Principles

### I. Arquitetura em Camadas Modularizada por Domínio

- O código da aplicação DEVE residir em `app/`, organizado em `app/core/`, `app/shared/`,
  `app/modules/<dominio>/` e `app/main.py`.
- Cada módulo em `app/modules/<dominio>/` DEVE conter estritamente `router.py`, `schemas.py`,
  `models.py`, `repository.py` e `service.py`. O único arquivo adicional permitido é
  `__init__.py`.
- As dependências DEVEM seguir um só sentido: Router → Service → Repository → Model.
- Código usado por mais de um domínio DEVE ficar em `app/shared/`; infraestrutura transversal
  DEVE ficar em `app/core/`.

**Justificativa**: uma estrutura previsível torna cada domínio localizável e alterável sem efeitos
colaterais nos demais.

### II. Separação de Responsabilidades (INEGOCIÁVEL)

- **Routers** DEVEM apenas validar a entrada via Pydantic, injetar dependências com `Depends` e
  delegar ao Service. É PROIBIDO conter lógica de negócio ou queries SQL.
- **Services** DEVEM conter toda a regra de negócio e sinalizar falhas com exceções de domínio
  próprias. É PROIBIDO importar objetos HTTP do FastAPI (`Request`, `Response`, `HTTPException`).
- **Repositories** DEVEM executar apenas operações CRUD e queries com SQLAlchemy 2.0, usando a
  sintaxe `select()`. É PROIBIDO aplicar regras de negócio ou usar a API legada `session.query()`.

Este princípio não admite exceções, nem mesmo justificadas em plano.

**Justificativa**: regra de negócio isolada de HTTP e de SQL pode ser lida, reutilizada e alterada
em um único lugar.

### III. Contratos e Serialização Explícitos

- Todo schema DEVE usar Pydantic v2 (`BaseModel`) com
  `model_config = ConfigDict(from_attributes=True)`.
- Cada recurso DEVE ter schemas separados por finalidade: criação (`<Recurso>Create`), atualização
  (`<Recurso>Update`) e leitura (`<Recurso>Response`, ex.: `UserResponse`). Schemas de operações
  que o recurso não oferece NÃO DEVEM ser criados.
- É PROIBIDO retornar modelos do SQLAlchemy diretamente nos endpoints. Toda resposta com corpo DEVE
  ser convertida para um schema de resposta específico.
- Schemas de resposta NÃO DEVEM expor senhas, hashes, tokens internos ou outros segredos. O token
  emitido pelo endpoint de autenticação é a única exceção.

**Justificativa**: contratos explícitos desacoplam a API do banco e evitam vazamento acidental de
campos.

### IV. Persistência Assíncrona e Migrations

- O banco DEVE ser PostgreSQL, acessado exclusivamente por operações assíncronas (`AsyncSession`
  com driver `asyncpg`).
- Toda mudança de esquema DEVE ser feita por migration Alembic versionada. É PROIBIDO usar
  `Base.metadata.create_all()` ou alterar o esquema manualmente.
- É PROIBIDO SQL raw sem parametrização, incluindo concatenação ou interpolação de valores em
  queries.
- O controle de transação (commit/rollback) DEVE ser atômico por caso de uso e gerenciado na camada
  de Service ou via dependência de sessão, nunca pelas duas no mesmo fluxo. Repositories NÃO DEVEM
  executar commit nem rollback.

**Justificativa**: transações com um único dono evitam gravações parciais, e migrations
versionadas tornam o esquema reproduzível em qualquer ambiente.

### V. Tratamento de Erros Centralizado

- As exceções de domínio DEVEM herdar de uma exceção base definida em `app/core/exceptions.py`.
- A conversão de exceções em respostas HTTP DEVE ocorrer somente em `app/core/exceptions.py`, por
  handlers registrados com `@app.exception_handler` ou mecanismo equivalente do FastAPI.
- Toda resposta de erro, incluindo erros de validação e erros não tratados, DEVE seguir a RFC 7807
  (Problem Details), com `Content-Type: application/problem+json` e os campos `type`, `title`,
  `status`, `detail` e `instance`.
- É PROIBIDO usar blocos `try/except` genéricos (`except:` ou `except Exception`) nos routers.
- Respostas de erro NÃO DEVEM expor stack traces, SQL ou detalhes internos.

**Justificativa**: um único ponto de conversão garante erros uniformes para o cliente e mantém as
demais camadas livres de HTTP.

### VI. Docker-First e Configuração por Ambiente

- A raiz DEVE conter `Dockerfile` e `docker-compose.yml`, este orquestrando os serviços `api` e
  `db` (PostgreSQL).
- Aplicação, migrations, linting, checagem de tipos e eventuais testes DEVEM rodar dentro dos
  containers via Docker Compose (`docker compose exec api ...`). Nenhum passo DEVE exigir Python ou
  PostgreSQL instalados no host.
- As dependências DEVEM ser gerenciadas com `uv`, declaradas em `pyproject.toml` e fixadas em
  `uv.lock`.
- A configuração DEVE vir exclusivamente de variáveis de ambiente (`DATABASE_URL` etc.), lidas via
  `pydantic-settings` em `app/core/config.py`. É PROIBIDO ler variáveis de ambiente em outro módulo
  da aplicação.
- O projeto DEVE ser agnóstico ao sistema operacional do host. É PROIBIDO ter caminhos locais ou
  credenciais hardcoded. Arquivos `.env` com valores reais NÃO DEVEM ser versionados.

**Justificativa**: o mesmo container e a mesma configuração externa eliminam diferenças entre
máquinas e ambientes.

### VII. Segurança, Tipagem e Velocidade de Entrega

- A API DEVE ser 100% stateless. É PROIBIDO manter sessão de usuário no servidor.
- A autenticação DEVE usar Bearer JWT, com a lógica de token e de senha em `app/core/security.py`.
- Todo endpoint DEVE exigir JWT, exceto os de consulta pública do catálogo, o de autenticação e os
  de verificação de saúde. Cada endpoint público DEVE ser identificado como tal na especificação.
- Senhas DEVEM ser armazenadas somente como hash com algoritmo próprio para senhas.
- Type hints são obrigatórios em 100% das funções e métodos, nos parâmetros e no retorno.
- O código DEVE passar no Ruff (linting e formatação) e no Mypy sem erros.
- Testes automatizados DEVEM ser poucos e simples: `pytest` com cliente HTTP assíncrono
  (`httpx.AsyncClient` sobre a aplicação ASGI), validando contrato (corpo conforme o schema de
  resposta), status HTTP e estado do banco. Cobrem apenas o caminho feliz de adição, edição e
  exclusão. Testes de erro, de borda, de desempenho, unitários isolados e e2e NÃO DEVEM ser
  gerados nem incluídos em planos e tarefas, salvo pedido explícito do responsável pelo projeto.
- A solução mais simples que cumpra esta constituição DEVE ser preferida. Abstrações sem uso
  imediato são PROIBIDAS.

**Justificativa**: o projeto é pequeno e prioriza velocidade. Poucos testes de caminho feliz
protegem as operações de escrita; a tipagem estrita e a análise estática continuam sendo a
principal verificação automática e por isso não são opcionais.

## Stack Tecnológica e Estrutura do Projeto

| Área | Tecnologia obrigatória |
|------|------------------------|
| Linguagem | Python 3.12+ |
| Framework HTTP | FastAPI |
| Validação e configuração | Pydantic v2 e pydantic-settings |
| ORM e driver | SQLAlchemy 2.0 assíncrono e asyncpg |
| Banco de dados | PostgreSQL |
| Migrations | Alembic |
| Dependências | uv (`pyproject.toml`) |
| Qualidade | Ruff e Mypy |
| Testes | pytest, pytest-asyncio e httpx (grupo `dev`) |
| Execução | Docker e Docker Compose |

Substituir um item desta tabela exige emenda. Bibliotecas complementares PODEM ser adicionadas
quando o plano da feature registrar a necessidade.

A estrutura obrigatória é:

```text
.
├── Dockerfile
├── docker-compose.yml
├── pyproject.toml
├── uv.lock
├── alembic.ini
├── alembic/
│   └── versions/
└── app/
    ├── main.py
    ├── core/
    │   ├── config.py
    │   ├── database.py
    │   ├── security.py
    │   └── exceptions.py
    ├── shared/
    │   ├── base_model.py
    │   └── pagination.py
    └── modules/
        └── <dominio>/
            ├── router.py
            ├── schemas.py
            ├── models.py
            ├── repository.py
            └── service.py
```

Os testes ficam em `tests/`, com `tests/conftest.py` (cliente HTTP, sessão do banco e conta de
teste) e um arquivo `tests/modules/<dominio>/test_<dominio>.py` por domínio testado, e DEVEM rodar
com `docker compose exec api pytest`. Cada teste cria os próprios dados com nomes únicos e remove
o que criou; nenhum teste depende da ordem de execução nem de dados prévios além da migration.

## Fluxo de Desenvolvimento e Portões de Qualidade

1. Toda feature DEVE seguir o fluxo do Spec Kit: especificação, plano, tarefas e implementação.
2. O plano DEVE registrar a verificação de conformidade com cada princípio antes da implementação.
3. Uma mudança só é considerada concluída quando todos estes portões passam:
   - `docker compose exec api ruff check .`
   - `docker compose exec api ruff format --check .`
   - `docker compose exec api mypy app`
   - `docker compose exec api pytest`
   - `docker compose exec api alembic upgrade head`, quando houver mudança de esquema
   - verificação manual dos endpoints alterados com a API em execução no container
4. Supressões (`# noqa`, `# type: ignore`) DEVEM indicar a regra específica e o motivo na mesma
   linha.

## Governance

- **Precedência**: esta constituição prevalece sobre qualquer outra prática, plano ou convenção do
  projeto. Em caso de conflito, o outro artefato DEVE ser corrigido.
- **Emendas**: toda emenda DEVE ser feita neste arquivo, com motivo registrado no commit, aprovação
  do responsável pelo projeto e, quando afetar código existente, plano de migração.
- **Versionamento**: a versão segue o versionamento semântico. MAJOR para remoção ou redefinição
  incompatível de princípios ou governança; MINOR para novo princípio, nova seção ou ampliação
  material; PATCH para esclarecimentos e correções sem efeito normativo.
- **Conformidade**: todo plano e toda revisão de código DEVEM verificar a aderência a esta
  constituição. Código em desacordo NÃO DEVE ser integrado.
- **Exceções**: com exceção do Princípio II, um desvio PODE ser aceito se o plano da feature
  registrar o motivo e a alternativa mais simples rejeitada, com aprovação do responsável pelo
  projeto. Desvios recorrentes DEVEM virar emenda.

**Version**: 1.1.0 | **Ratified**: 2026-12-17 | **Last Amended**: 2026-12-20
