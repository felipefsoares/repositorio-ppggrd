# PPGGRD — API do Catálogo de Produção Acadêmica

API (FastAPI + PostgreSQL) do WebApp de Produção Acadêmica do PPGGRD/UFPA. Todo o ambiente roda em
containers Docker; não é preciso instalar Python, `uv` nem PostgreSQL na máquina.

## Pré-requisitos

- Docker com Docker Compose v2 (`docker compose version`).

## Subir a aplicação

1. **Criar o `.env`** a partir do modelo e preencher os valores:

   ```bash
   cp .env.example .env
   ```

   | Variável | O que colocar |
   |---|---|
   | `POSTGRES_PASSWORD` | Senha do banco. Use a mesma senha no lugar de `SENHA` em `DATABASE_URL`. |
   | `JWT_SECRET` | Obrigatória, com no mínimo 32 caracteres; sem ela a API não inicia. |
   | `PGADMIN_DEFAULT_EMAIL` / `PGADMIN_DEFAULT_PASSWORD` | Login do pgAdmin. |
   | `API_PORT` / `PGADMIN_PORT` | Portas no host (padrão `8000` e `5050`). Mude se estiverem ocupadas. |

   Para gerar um `JWT_SECRET`:

   ```bash
   docker run --rm python:3.12-slim python -c "import secrets; print(secrets.token_hex(32))"
   ```

   O `.env` nunca deve ser versionado (já está no `.gitignore`).

2. **Construir as imagens e subir os containers:**

   ```bash
   docker compose up -d --build
   ```

   Isso cria três serviços: `api`, `db` (PostgreSQL 16) e `pgadmin`. O primeiro build baixa as
   dependências e pode demorar. Para conferir:

   ```bash
   docker compose ps
   docker compose logs -f api
   ```

3. **Aplicar as migrations do banco:**

   ```bash
   docker compose exec api alembic upgrade head
   ```

   Para confirmar que o banco e os modelos estão alinhados: `docker compose exec api alembic check`.

4. **Criar a conta de administrador** (o comando pede a senha duas vezes):

   ```bash
   docker compose exec api python -m app.shared.cli criar-conta --nome "Felipe" --email felipe@email.com --perfil administrador
   ```

   Perfis aceitos: `administrador` e `equipe`. Os demais comandos de conta (`ativar-conta`,
   `desativar-conta`, `alterar-perfil`, `redefinir-senha`) estão em
   [specs/001-catalogo-producao-academica/contracts/cli.md](specs/001-catalogo-producao-academica/contracts/cli.md).

5. **Acessar a API:**

   | O quê | URL |
   |---|---|
   | Documentação interativa (Swagger) | http://localhost:8000/docs |
   | OpenAPI JSON | http://localhost:8000/openapi.json |

   Para autenticar no Swagger, faça `POST /api/v1/auth/login` com `email` e `senha`, copie o
   `access_token` e use o botão **Authorize**.

Para parar: `docker compose down` (mantém os dados). Para apagar também os dados do banco, dos
arquivos e do pgAdmin: `docker compose down -v`.

## pgAdmin

O pgAdmin sobe junto com os demais serviços (passo 2) e já vem com o servidor **PPGGRD** cadastrado
(host `db`, porta `5432`).

1. Abra http://localhost:5050. Ele é publicado só em `127.0.0.1`, então abre apenas na própria
   máquina.
2. Entre com `PGADMIN_DEFAULT_EMAIL` e `PGADMIN_DEFAULT_PASSWORD`, do `.env`.
3. No painel à esquerda, abra **Servers → PPGGRD**. Quando pedir a senha, use `POSTGRES_PASSWORD`,
   do `.env`.

O banco não é publicado no host. Para acessá-lo pelo terminal, sem o pgAdmin:

```bash
docker compose exec db psql -U ppggrd -d ppggrd
```

(Ajuste o usuário e o banco se tiver mudado `POSTGRES_USER` e `POSTGRES_DB`.)

## Testes automatizados

Os testes rodam dentro do container `api`, que já tem o pytest instalado, e precisam que os
containers estejam no ar (passo 2) e as migrations aplicadas (passo 3):

```bash
docker compose exec api pytest
```

Variações úteis:

```bash
docker compose exec api pytest -v                              # lista cada teste
docker compose exec api pytest tests/modules/classificacoes    # só um módulo
docker compose exec api pytest -k orientador                   # filtra por nome
docker compose exec api pytest -x                              # para no primeiro erro
```

> Os testes usam o mesmo banco do `docker compose` (não há banco separado). As fixtures criam
> contas `teste-<uuid>@example.com` e as removem ao final, mas os testes de classificações incluem e
> excluem itens das listas.

### Qualidade de código

```bash
docker compose exec api ruff check .          # lint
docker compose exec api ruff format --check . # formatação
docker compose exec api mypy app              # tipos
docker compose exec api alembic check         # migrations em dia com os modelos
```

## Documentação

| Documento | Caminho |
|---|---|
| Requisitos (Word) | [docs/Documento de requisitos – WebApp de Produção Acadêmica do PPGGRD UFPA.docx](docs/Documento%20de%20requisitos%20%E2%80%93%20WebApp%20de%20Produ%C3%A7%C3%A3o%20Acad%C3%AAmica%20do%20PPGGRD%20UFPA.docx) |
| Requisitos (PDF) | [docs/Documento de requisitos – WebApp de Produção Acadêmica do PPGGRD UFPA.pdf](docs/Documento%20de%20requisitos%20%E2%80%93%20WebApp%20de%20Produ%C3%A7%C3%A3o%20Acad%C3%AAmica%20do%20PPGGRD%20UFPA.pdf) |
| Protótipo navegável | [docs/prototipo-ppggrd.html](docs/prototipo-ppggrd.html) |
| Especificação | [specs/001-catalogo-producao-academica/spec.md](specs/001-catalogo-producao-academica/spec.md) |
| Plano de implementação | [specs/001-catalogo-producao-academica/plan.md](specs/001-catalogo-producao-academica/plan.md) |
| Tarefas | [specs/001-catalogo-producao-academica/tasks.md](specs/001-catalogo-producao-academica/tasks.md) |
| Modelo de dados | [specs/001-catalogo-producao-academica/data-model.md](specs/001-catalogo-producao-academica/data-model.md) |
| Pesquisa e decisões | [specs/001-catalogo-producao-academica/research.md](specs/001-catalogo-producao-academica/research.md) |
| Quickstart | [specs/001-catalogo-producao-academica/quickstart.md](specs/001-catalogo-producao-academica/quickstart.md) |
| Contrato da API | [specs/001-catalogo-producao-academica/contracts/api.md](specs/001-catalogo-producao-academica/contracts/api.md) |
| Contrato do CLI de contas | [specs/001-catalogo-producao-academica/contracts/cli.md](specs/001-catalogo-producao-academica/contracts/cli.md) |
| Constituição do projeto | [.specify/memory/constitution.md](.specify/memory/constitution.md) |

## Estrutura

```
app/          código da API (módulos: classificacoes, contas, produtos, trabalhos)
alembic/      migrations do banco
tests/        testes automatizados (pytest)
specs/        especificação, plano e tarefas da feature
docs/         requisitos e protótipo
```
