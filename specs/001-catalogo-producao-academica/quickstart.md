# Quickstart: validação do catálogo

Roteiro manual para confirmar a feature depois de implementada. A constituição dispensa testes automatizados.
Contratos: [api.md](contracts/api.md) e [cli.md](contracts/cli.md).

**Pré-requisito**: Docker com Docker Compose 2.23.1 ou mais recente. Python e PostgreSQL não são necessários no host.

## 1. Subir o ambiente

1. Copie `.env.example` para `.env` e preencha `POSTGRES_PASSWORD`, `JWT_SECRET` e `PGADMIN_DEFAULT_PASSWORD`. A
   senha do banco também aparece em `DATABASE_URL`. Se a porta 8000 ou 5050 estiver ocupada, mude `API_PORT` ou
   `PGADMIN_PORT`.
2. Execute:

```text
docker compose up -d --build
docker compose exec api alembic upgrade head
docker compose exec api python -m app.shared.cli criar-conta --nome "Equipe" --email equipe@example.com --perfil equipe
```

| Conferir | Esperado |
|----------|----------|
| `docker compose ps` | `db` como `healthy`; `api` e `pgadmin` em execução |
| `http://localhost:8000/docs` | Documentação com os endpoints do contrato |
| `http://localhost:5050` | pgAdmin com o servidor "PPGGRD" cadastrado; ao informar a senha do banco, as tabelas aparecem |
| Salvar um arquivo em `app/` | `docker compose logs api` mostra o recarregamento |
| `docker compose down` e `up -d` | Os dados continuam |

## 2. Portões de qualidade

```text
docker compose exec api ruff check .
docker compose exec api ruff format --check .
docker compose exec api mypy app
docker compose exec api alembic check
```

Todos devem terminar sem erros.

## 3. Cenários

Em `/docs`, use **Authorize** com o token de `POST /auth/login`. Os cenários "público" são feitos sem token.

| # | História | Passos | Esperado |
|---|----------|--------|----------|
| 1 | 1 | Entrar com senha errada e com e-mail inexistente | 401 com a mesma mensagem nos dois casos |
| 2 | 1 | `POST /admin/trabalhos` sem token | 401; nada gravado |
| 3 | 5 | Incluir um orientador e, de novo, com outra caixa e espaços nas pontas | 201; depois 409 |
| 4 | 1 | Cadastrar com ano 225, link `http://`, orientação igual à coorientação e um programa sem versão | 422 com os quatro campos em uma só resposta, em português |
| 5 | 1 | Cadastrar um trabalho válido em Abaetetuba, sem coordenadas | 201 com as coordenadas do local; `GET /trabalhos/{id}` público funciona |
| 6 | 2 | Público: buscar `inundacao`, `Inundação` e `inundações` | O mesmo total nas três |
| 7 | 2 | Público: pedir uma página além da última | Lista vazia com o total correto |
| 8 | 3 | `criterio=e:titulo:cheia&criterio=nao:local:Marabá` | Nenhum resultado em Marabá |
| 9 | 3 | Comparar cada contagem de `/trabalhos/filtros` com a busca usando só aquela opção | Quantidades iguais |
| 10 | 3 | `ano_inicial=2025&ano_final=2023` | 422 com mensagem clara |
| 11 | 4 | Ocultar o trabalho | 404 público no trabalho, no produto e no arquivo; fora de `/inicio`, `/tematicas`, `/mapa` e filtros; presente no painel |
| 12 | 4 | Mostrar, editar e conferir as datas | Volta completo; só a edição muda `atualizado_em` |
| 13 | 5 | Excluir uma temática em uso e depois renomeá-la | 409 com `usos`; o novo nome aparece no trabalho e na busca |
| 14 | 6 | Comparar o mapa com `/trabalhos?local_id=…&com_coordenadas=true` | Quantidades iguais |
| 15 | 7 | Enviar um PDF de 60 MB | 413 com o limite de 50 MB |
| 16 | 7 | Anexar um produto de cada tipo e baixar o executável | Ações conforme o tipo; o SHA-256 do arquivo baixado é igual ao informado |
| 17 | 8 | `GET /produtos?q=` com palavra do nome | Produto com tipo, descrição e trabalho de origem |
| 18 | 4 | Excluir o trabalho | 404 público; arquivos removidos do volume |
| 19 | 1 | Desativar a conta e repetir uma operação com o token antigo | 401 |

## 4. Desempenho (SC-004)

O plano deixa esta meta como risco aberto ([research.md, R3](research.md)). Antes de publicar, em um banco de
homologação com 1.000 trabalhos:

1. Simule 50 visitantes, cada um buscando, chamando `/filtros` e aguardando alguns segundos entre as buscas.
2. Use termos comuns e raros, sem rodar mais nada na máquina.
3. Meta: 95% das buscas em até 2 segundos.

Os dados de carga não devem ir para o banco de produção.
