# Contrato: API HTTP

Prefixo: `/api/v1`. Corpo em JSON, exceto envio e download de arquivos. O contrato executável é o OpenAPI gerado em
`/docs` e `/openapi.json`; cada endpoint declara resumo, descrição, schema de resposta e erros possíveis.

Campos e regras de cada recurso: [data-model.md](../data-model.md).

## Endpoints públicos

São os únicos sem JWT (FR-002). Nenhum considera trabalhos ocultos ou seus produtos.

| Método e caminho | Função | Resposta | Requisitos |
|------------------|--------|----------|------------|
| `POST /auth/login` | Entrar com `email` e `senha` | 200 `TokenResponse` | FR-001, FR-003 |
| `GET /inicio` | Totais de trabalhos, dissertações e locais; trabalhos recentes | 200 `InicioResponse` | FR-040 |
| `GET /trabalhos` | Buscar trabalhos | 200 `PaginaBusca[TrabalhoResumoResponse]` | FR-022 a FR-031 |
| `GET /trabalhos/filtros` | Opções de filtro com contagem | 200 `FiltrosResponse` | FR-027, FR-028 |
| `GET /trabalhos/{id}` | Página do trabalho | 200 `TrabalhoResponse` | FR-032 a FR-036, FR-049 |
| `GET /trabalhos/{id}/arquivo` | PDF do trabalho; `?exibir=true` abre no navegador; aceita `Range` | 200 ou 206, `application/pdf` | FR-007 |
| `GET /tematicas` | Todas as temáticas com contagem, inclusive zero | 200 `list[TematicaContagemResponse]` | FR-037 |
| `GET /mapa` | Locais com posição, quantidade e temática mais frequente | 200 `list[LocalMapaResponse]` | FR-038 |
| `GET /listas/{lista}` | Valores de uma lista (`id`, `nome`) | 200 `list[ItemPublicoResponse]` | FR-002 |
| `GET /produtos` | Buscar produtos | 200 `PaginaBusca[ProdutoResumoResponse]` | FR-050 |
| `GET /produtos/filtros` | Opções de filtro, contando produtos | 200 `FiltrosResponse` | FR-050 |
| `GET /produtos/{id}` | Página do produto | 200 `ProdutoResponse` | FR-047, FR-048 |
| `GET /produtos/{id}/arquivo` | Baixar; `?exibir=true` abre PDF no navegador | 200 ou 206, binário | FR-047 |
| `GET /produtos/{id}/imagens/{imagem_id}` | Imagem do produto | 200, binário | FR-047 |

`{lista}`: `tipos-producao`, `tematicas`, `linhas-pesquisa`, `locais`, `tipos-produto` ou `orientadores`.

## Endpoints restritos

Exigem `Authorization: Bearer <token>` de conta ativa.

| Método e caminho | Função | Resposta | Requisitos |
|------------------|--------|----------|------------|
| `GET /auth/me` | Nome, e-mail, perfil e permissões | 200 `ContaResponse` | FR-004 |
| `GET /admin/painel` | Totais de publicados, ocultos e sem coordenadas | 200 `PainelResponse` | FR-016 |
| `GET /admin/trabalhos` | Listar: `q` (título ou autoria), `situacao`, `sem_coordenadas`, paginação | 200 `Pagina[TrabalhoAdminResumoResponse]` | FR-015, FR-016 |
| `POST /admin/trabalhos` | Cadastrar e publicar | 201 `TrabalhoAdminResponse` + `Location` | FR-006 a FR-012 |
| `GET /admin/trabalhos/{id}` | Dados para edição | 200 `TrabalhoAdminResponse` | FR-006 |
| `PUT /admin/trabalhos/{id}` | Salvar edição completa | 200 `TrabalhoAdminResponse` | FR-006, FR-041 |
| `PATCH /admin/trabalhos/{id}/visibilidade` | `{"visivel": false}` | 200 `TrabalhoAdminResponse` | FR-012 |
| `DELETE /admin/trabalhos/{id}` | Excluir com produtos e arquivos | 204 | FR-014 |
| `GET /admin/listas/{lista}` | Itens com usos, coordenadas e regra | 200 `list[ItemResponse]` | FR-018, FR-020 |
| `POST /admin/listas/{lista}` | Incluir item | 201 `ItemResponse` | FR-018, FR-019 |
| `PUT /admin/listas/{lista}/{id}` | Renomear; em locais, também coordenadas | 200 `ItemResponse` | FR-018, FR-019 |
| `DELETE /admin/listas/{lista}/{id}` | Excluir item sem uso | 204 | FR-020 |
| `POST /admin/arquivos` | Enviar (`multipart`: `finalidade`, `arquivo`) | 201 `ArquivoResponse` | FR-043, FR-046 |

O PDF do trabalho é enviado aqui primeiro, com `finalidade=documento_pdf`; o `id` devolvido vai em `arquivo_id` no
cadastro do trabalho. Um arquivo que não for associado a um trabalho ou produto em 24 horas é removido.

## Parâmetros de busca

Valem para `/trabalhos` e `/produtos`, e para os respectivos `/filtros` (sem ordem nem paginação).

| Parâmetro | Repetível | Descrição |
|-----------|-----------|-----------|
| `q` | Não | Texto livre; equivale ao primeiro `criterio`, `e:todos:<q>` |
| `criterio` | Sim | `<operador>:<campo>:<termo>` |
| `ano_inicial`, `ano_final` | Não | Período, com os extremos |
| `ano`, `tipo_producao_id`, `tematica_id`, `linha_pesquisa_id`, `orientador_id`, `local_id` | Sim | Filtros |
| `com_produto` | Não | `true`: só trabalhos com produto |
| `tipo_produto_id` | Sim | Filtro por tipo de produto |
| `com_coordenadas` | Não | `true`: lista aberta a partir do mapa |
| `ordem` | Não | `recentes` (padrão), `relevancia`, `titulo` |
| `pagina`, `tamanho` | Não | Padrão 1 e 10; máximo de 100 por página |

- Operadores: `e`, `ou`, `nao`. Campos: `todos`, `titulo`, `autoria`, `orientacao`, `palavras_chave`, `resumo`,
  `local`, `produto`. O termo pode conter `:`.
- Valores repetidos do mesmo filtro se somam; filtros diferentes restringem.
- `relevancia` sem termo positivo equivale a `recentes`.
- Nos produtos, `titulo` ordena pelo nome do produto.

## Formatos principais

**`PaginaBusca`**

```json
{
  "itens": [],
  "total": 12,
  "pagina": 1,
  "tamanho": 10,
  "criterios": [{"operador": "e", "campo": "todos", "termo": "inundação"}],
  "filtros": {"ano_inicial": 2023, "tematica_id": ["0b0e…"]}
}
```

**`FiltrosResponse`**: grupos `ano`, `tipo_producao`, `tematica`, `linha_pesquisa`, `orientador`, `local` e
`tipo_produto`, cada um com `[{"valor", "rotulo", "quantidade"}]`, mais `com_produto` (quantidade). Aparecem as
opções com ao menos um resultado e as já selecionadas.

**`TrabalhoCreate`**

```json
{
  "titulo": "Percepção de risco de inundação em Abaetetuba (PA)",
  "autores": ["Helena Exemplo Moraes"],
  "ano": 2025,
  "orientador_id": "uuid",
  "coorientador_id": null,
  "tipo_producao_id": "uuid",
  "linha_pesquisa_id": "uuid",
  "tematica_principal_id": "uuid",
  "tematicas_secundarias_ids": [],
  "palavras_chave": ["percepção de risco", "inundação", "ribeirinhos"],
  "local_id": "uuid",
  "latitude": null,
  "longitude": null,
  "resumo": "…",
  "link_texto_completo": "https://repositorio.ufpa.br/handle/exemplo",
  "arquivo_id": "uuid",
  "problema": null, "objetivos": null, "resultados": null, "relevancia": null,
  "produtos": [{
    "regra": "documento_pdf",
    "tipo_produto_id": "uuid",
    "nome": "Guia da família ribeirinha",
    "descricao": "Cartilha com os sinais de cheia.",
    "arquivo_id": "uuid",
    "versao": null, "licenca": "CC BY 4.0", "data": "2025-03-01",
    "instrucoes": ["Clique em Ver PDF."],
    "imagens": [{"arquivo_id": "uuid", "texto_alternativo": "Capa da cartilha"}]
  }]
}
```

**`TrabalhoUpdate`**: igual, com `id` opcional em cada produto. Produto com `id` é atualizado, sem `id` é criado, e o
que não vier na lista é removido com seus arquivos.

**`TrabalhoResponse`** acrescenta aos dados: nomes das classificações, `fonte` (Programa, autoria, link, datas),
`referencia`, `produtos`, `semelhantes` (quantidade por temática principal, local e orientação, incluindo o próprio
trabalho, para coincidir com a lista) e `relacionados` (até 3, sem o próprio trabalho).

**`referencia`**: `{"texto": "MORAES, Helena Exemplo. …", "destaque": "Percepção de risco…"}`. `destaque` é o trecho
que a tela põe em itálico.

**`ProdutoResponse.acoes`**

| Regra | `tipo` das ações |
|-------|------------------|
| sistema_web | `acessar_sistema` |
| aplicativo_movel | `abrir_loja`, com `loja`: Google Play ou App Store |
| programa_executavel | `baixar_programa` |
| documento_pdf | `ver_pdf`, `baixar_pdf` |
| outro | `abrir_link`, `baixar_arquivo`, conforme o preenchido |

Cada ação traz `url`: o link externo ou o caminho relativo na API. `arquivo` traz `nome`, `formato` e
`tamanho_bytes`; `sha256` só aparece em programas. Nenhum campo menciona verificação de vírus (FR-045).

## Erros

Todos em `application/problem+json` (RFC 7807).

```json
{
  "type": "/problemas/validacao",
  "title": "Dados inválidos",
  "status": 422,
  "detail": "Corrija os campos indicados.",
  "instance": "/api/v1/admin/trabalhos",
  "erros": [
    {"campo": "ano", "mensagem": "Informe um ano entre 2016 e 2026."},
    {"campo": "produtos.0.versao", "mensagem": "Campo obrigatório."}
  ]
}
```

| Status | `type` | Quando |
|--------|--------|--------|
| 401 | `/problemas/nao-autenticado` | Sem token, token inválido ou expirado, conta inativa, login recusado |
| 404 | `/problemas/nao-encontrado` | Não existe ou, nos endpoints públicos, está oculto |
| 409 | `/problemas/nome-duplicado` | Nome já existente na lista |
| 409 | `/problemas/item-em-uso` | Exclusão de item em uso; traz `usos` |
| 413 | `/problemas/arquivo-muito-grande` | Arquivo acima do limite; traz `limite_bytes` |
| 422 | `/problemas/validacao` | Dados inválidos; traz `erros` |
| 500 | `/problemas/erro-interno` | Falha não prevista, sem detalhes internos |

- Login recusado tem sempre a mesma mensagem: e-mail errado, senha errada ou conta inativa.
- Respostas 401 incluem `WWW-Authenticate: Bearer`.
- Trabalho oculto e trabalho inexistente produzem a mesma resposta 404.
