# Data Model: Catálogo da Produção Acadêmica do PPGGRD/UFPA

**Plano**: [plan.md](plan.md) | **Decisões**: [research.md](research.md)

Convenções: modelos com `Mapped` e `mapped_column`; chave `id UUID` com `gen_random_uuid()`; datas em
`TIMESTAMP WITH TIME ZONE`; enums nativos do PostgreSQL; chaves estrangeiras `RESTRICT`, salvo indicação.
Colunas são obrigatórias, exceto as marcadas "opcional".

```mermaid
erDiagram
    TIPOS_PRODUCAO ||--o{ TRABALHOS : classifica
    LINHAS_PESQUISA ||--o{ TRABALHOS : classifica
    LOCAIS_ESTUDO ||--o{ TRABALHOS : localiza
    ORIENTADORES ||--o{ TRABALHOS : orienta
    ORIENTADORES |o--o{ TRABALHOS : coorienta
    TEMATICAS ||--o{ TRABALHOS : "principal de"
    TEMATICAS ||--o{ TRABALHO_TEMATICAS : secundaria
    TRABALHOS ||--o{ TRABALHO_TEMATICAS : possui
    TRABALHOS ||--o{ PRODUTOS : origina
    TIPOS_PRODUTO ||--o{ PRODUTOS : classifica
    ARQUIVOS |o--o| PRODUTOS : conteudo
    PRODUTOS ||--o{ PRODUTO_IMAGENS : ilustra
    ARQUIVOS ||--o| PRODUTO_IMAGENS : conteudo
```

## Módulo `contas`

### `contas`

| Coluna | Tipo | Regras |
|--------|------|--------|
| id | UUID | PK |
| nome | VARCHAR(150) | |
| email | VARCHAR(254) | Único; gravado em minúsculas |
| senha_hash | TEXT | Argon2; nunca exposto |
| perfil | ENUM `perfil_conta` | `administrador`, `equipe` |
| ativa | BOOLEAN | Padrão `true` |
| criado_em | TIMESTAMPTZ | `now()` |

As permissões não são gravadas: nesta versão são as mesmas para os dois perfis e ficam no Service.

## Módulo `classificacoes`

Seis tabelas com a mesma base: `tipos_producao`, `tematicas`, `linhas_pesquisa`, `locais_estudo`, `tipos_produto` e
`orientadores`.

| Coluna | Tipo | Regras |
|--------|------|--------|
| id | UUID | PK |
| nome | VARCHAR(200) | Não vazio; único por `lower(nome COLLATE "pt-BR-x-icu")` |

| Tabela | Colunas adicionais |
|--------|--------------------|
| `tematicas`, `locais_estudo`, `orientadores` | `busca TSVECTOR` gerada a partir do nome |
| `locais_estudo` | `latitude`, `longitude` NUMERIC(9,6), opcionais e sempre em par |
| `tipos_producao` | `natureza` ENUM: `dissertacao`, `outro` (padrão) |
| `tipos_produto` | `regra` ENUM: `sistema_web`, `aplicativo_movel`, `programa_executavel`, `documento_pdf`, `outro` (padrão) |

`natureza` e `regra` não podem ser alteradas pela API.

**Exclusão**: recusada se houver uso, inclusive em trabalhos ocultos. O Service conta os usos; a chave `RESTRICT`
protege contra uso simultâneo. Para orientadores contam orientação e coorientação; para temáticas, principal e
secundárias; para tipos de produto, os produtos.

## Módulo `trabalhos`

### `trabalhos`

| Coluna | Tipo | Regras |
|--------|------|--------|
| id | UUID | PK; é o endereço permanente |
| titulo | VARCHAR(500) | |
| autores | TEXT[] | Ao menos 1; ordem preservada |
| ano | SMALLINT | 2016 até o ano corrente (fuso `America/Belem`). No banco, só o mínimo |
| palavras_chave | TEXT[] | 3 a 6, sem repetição |
| resumo | TEXT | Até 300 palavras |
| link_texto_completo | TEXT | Opcional; se informado, inicia por `https://` |
| arquivo_id | UUID | FK para `arquivos`, única; PDF do trabalho (finalidade `documento_pdf`). Obrigatório na API; opcional no banco, por trabalhos anteriores ao campo (`0003_pdf_do_trabalho`) |
| tipo_producao_id, linha_pesquisa_id, local_id, orientador_id, tematica_principal_id | UUID | FK |
| coorientador_id | UUID | FK, opcional; diferente de `orientador_id` |
| latitude, longitude | NUMERIC(9,6) | Opcionais, em par; -90 a 90 e -180 a 180 |
| problema, objetivos, resultados, relevancia | TEXT | Opcionais |
| visivel | BOOLEAN | Padrão `true` |
| criado_em | TIMESTAMPTZ | `now()` |
| atualizado_em | TIMESTAMPTZ | Definida pelo Service a cada edição, inclusive se só os produtos mudarem |
| busca | TSVECTOR | Gerada; pesos A título, B palavras-chave, C autoria, D resumo |

**Índices**: GIN em `busca`; B-tree em cada chave estrangeira.

**`CHECK` no banco**: ano mínimo, quantidades de autores e palavras-chave, coordenadas em par e na faixa,
coorientação diferente da orientação, link `https://`.

### `trabalho_tematicas`

| Coluna | Tipo | Regras |
|--------|------|--------|
| trabalho_id | UUID | PK, FK `ON DELETE CASCADE` |
| tematica_id | UUID | PK, FK; indexada |

Guarda somente as secundárias. A principal não pode estar entre elas.

### Visibilidade

```mermaid
stateDiagram-v2
    [*] --> Visivel: cadastrar
    Visivel --> Oculto: ocultar
    Oculto --> Visivel: mostrar
    Visivel --> [*]: excluir
    Oculto --> [*]: excluir
```

Editar não muda a visibilidade. Ocultar e mostrar não mudam `atualizado_em`.

### Coordenadas

Ao cadastrar ou editar sem coordenadas, o trabalho recebe as do local, se houver. Mudar as coordenadas do local não
altera trabalhos existentes.

## Módulo `produtos`

### `arquivos`

| Coluna | Tipo | Regras |
|--------|------|--------|
| id | UUID | PK; também é o nome no volume |
| finalidade | ENUM `finalidade_arquivo` | `programa_executavel`, `documento_pdf`, `outro`, `imagem` |
| nome_original | VARCHAR(255) | Só o nome, sem caminho |
| formato | VARCHAR(20) | Extensão em minúsculas, sem ponto; pode ser vazia em `outro` |
| tipo_mime | VARCHAR(100) | Definido pelo servidor a partir do formato |
| tamanho_bytes | BIGINT | Maior que zero |
| sha256 | CHAR(64) | Código de conferência |
| criado_em | TIMESTAMPTZ | `now()` |

| Finalidade | Formatos | Limite | Assinatura conferida |
|------------|----------|--------|----------------------|
| programa_executavel | exe, msi, zip, dmg, appimage | 200 MB | Não |
| documento_pdf | pdf | 50 MB | Sim |
| outro | Qualquer | 200 MB | Não |
| imagem | png, jpg, jpeg, webp | 5 MB | Sim |

1 MB = 1.048.576 bytes.

### `produtos`

| Coluna | Tipo | Regras |
|--------|------|--------|
| id | UUID | PK; é o endereço permanente |
| trabalho_id | UUID | FK `ON DELETE CASCADE`; indexada |
| tipo_produto_id | UUID | FK; indexada |
| nome | VARCHAR(200) | |
| descricao | TEXT | |
| link | TEXT | Opcional; `https://` |
| arquivo_id | UUID | FK, única, opcional |
| plataforma, versao, licenca | VARCHAR(200) | Opcionais, salvo regra do tipo |
| data | DATE | Opcional |
| instrucoes | TEXT[] | Padrão vazio; um passo por item |
| ordem | SMALLINT | Posição no formulário |
| busca | TSVECTOR | Gerada de nome e descrição |

`CHECK` no banco: `link` ou `arquivo_id` preenchido; link `https://`.

| Regra | Obrigatórios | Não aceitos |
|-------|--------------|-------------|
| sistema_web | link | arquivo |
| aplicativo_movel | link em `play.google.com` ou `apps.apple.com`; plataforma | arquivo |
| programa_executavel | arquivo, plataforma, versão | link |
| documento_pdf | arquivo | link |
| outro | link ou arquivo (ou ambos) | — |

Não há coluna de situação: o produto é público quando seu trabalho é visível.

### `produto_imagens`

| Coluna | Tipo | Regras |
|--------|------|--------|
| id | UUID | PK |
| produto_id | UUID | FK `ON DELETE CASCADE`; indexada |
| arquivo_id | UUID | FK, única; finalidade `imagem` |
| texto_alternativo | VARCHAR(300) | Obrigatório |
| ordem | SMALLINT | Até 5 imagens por produto |

## Migrations

1. **`0001_esquema_inicial`**: extensão `unaccent`, funções `normalizar_busca(text)` e `normalizar_busca(text[])`,
   enums, tabelas, restrições e índices. Gerada com `--autogenerate` e revista à mão: extensão, funções e a ordem de
   criação não são detectadas pelo Alembic. O `downgrade` também remove os enums.
2. **`0002_listas_iniciais`**: valores abaixo.

| Lista | Valores |
|-------|---------|
| Tipos de produção | Dissertação (`dissertacao`); Artigo; Produto técnico/tecnológico; Capítulo de livro; Trabalho em evento |
| Temáticas | Inundações e cheias; Erosão e terras caídas; Secas e estiagens; Incêndios florestais e queimadas; Barragens e riscos tecnológicos; Vulnerabilidade e percepção de risco; Alerta e monitoramento; Políticas públicas e Defesa Civil |
| Linhas de pesquisa | Ameaças Naturais no Ambiente Amazônico; Vulnerabilidade de Populações em Áreas de Risco |
| Tipos de produto | Sistema web; Aplicativo móvel; Programa executável; Documento PDF; Outro arquivo ou link (cada um com sua regra) |
| Orientadores | Nenhum: o Programa fornece os nomes, incluídos pela área restrita |

| Local | Latitude | Longitude |
|-------|----------|-----------|
| Belém (PA) | -1.4558 | -48.4902 |
| Barcarena (PA) | -1.5058 | -48.6258 |
| Abaetetuba (PA) | -1.7218 | -48.8788 |
| Breves (PA) | -1.6822 | -50.4791 |
| Marabá (PA) | -5.3686 | -49.1178 |
| Altamira (PA) | -3.2033 | -52.2064 |
| Santarém (PA) | -2.4385 | -54.6996 |
| Oriximiná (PA) | -1.7656 | -55.8661 |
