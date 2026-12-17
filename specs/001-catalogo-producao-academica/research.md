# Research: Catálogo da Produção Acadêmica do PPGGRD/UFPA

**Data**: 2026-12-17 | **Plano**: [plan.md](plan.md) | **Spec**: [spec.md](spec.md)

As decisões marcadas com **[testado]** foram conferidas em containers descartáveis (`postgres:16-alpine` e
`python:3.12-slim`, 2 CPUs, 1 GB). Nenhum item ficou como NEEDS CLARIFICATION.

## R1. Módulos de domínio

- **Decisão**: quatro módulos: `contas`, `classificacoes`, `trabalhos` e `produtos`. Temáticas com contagem, mapa,
  página inicial e painel ficam em `trabalhos`, porque são consultas sobre trabalhos.
- **Motivo**: cada módulo tem tabelas próprias e usa de fato os cinco arquivos exigidos pela constituição. Um módulo
  `catalogo` ou `busca` não teria `models.py`.
- **Alternativas**: módulo único (arquivos grandes demais); um módulo por lista (seis cópias do mesmo código).

## R2. Busca textual **[testado]**

- **Decisão**: busca textual nativa do PostgreSQL, com colunas `busca` do tipo `tsvector` geradas pelo banco
  (`GENERATED ALWAYS ... STORED`) em trabalhos, produtos e nas listas pesquisáveis. O texto passa por uma função SQL
  `normalizar_busca`, que põe em minúsculas, remove acentos (`unaccent`) e troca o final "ões" por "ão". Depois é
  aplicada a configuração `portuguese`.
- **Motivo**: o radical em português, sozinho, separa "inundação" de "inundações", e a busca por "inundação" não
  acharia a temática "Inundações e cheias". Com a normalização, as quatro formas (com e sem acento, singular e
  plural) produzem o mesmo radical.
- **Todas as palavras**: cada palavra é uma condição. Em "todos os campos", uma palavra pode estar no título e outra
  no local. Palavras sem valor de busca ("de", "para") são descartadas; um termo só com elas equivale a termo vazio.
- **Nomes de listas**: são consultados por junção, não copiados para o trabalho. Renomear uma temática ou um
  orientador vale na busca imediatamente, sem reindexar.
- **Campos**: um único vetor com pesos: A título, B palavras-chave, C autoria, D resumo. A busca por campo usa
  `busca @@ q AND ts_filter(busca, '{a}') @@ q`; a primeira parte aproveita o índice.
- **Alternativas**: `ILIKE` (sem relevância nem plural); gatilhos ou reindexação pelo Service (mais código e risco de
  dado velho); Elasticsearch (viola "banco único").

Cuidado: `array_to_string` não é aceito em coluna gerada, por não ser imutável. A sobrecarga
`normalizar_busca(text[])` resolve.

## R3. Desempenho da busca (SC-004) **[testado em parte]**

Medição com 1.000 trabalhos, 250 palavras por resumo e vetor médio de 2,8 KB:

| Consulta | Tempo no banco |
|----------|----------------|
| Dois termos presentes em quase todos os trabalhos (pior caso) | 29 ms |
| Termo presente em 35 trabalhos, com índice GIN | 0,7 ms |
| O mesmo termo, sem o índice | 25 ms |
| Contagens dos filtros, em uma só consulta | 16 ms |

- **Decisão**: índice GIN em `trabalhos.busca`; contagens dos filtros em uma única consulta, sobre um conjunto
  materializado de trabalhos encontrados.
- **Risco aberto**: com 50 clientes disparando sem nenhuma pausa, no pior caso e com 2 CPUs, o percentil 95 foi de
  4,4 s na lista e 2,0 s nos filtros. Esse teste é mais severo que o SC-004, pois visitantes leem entre uma busca e
  outra, mas **não comprova** a meta. A capacidade medida (23 listas por segundo) equivale a uma busca a cada 2 s por
  visitante, sem contar as contagens. A confirmação, com a API no caminho, está no [quickstart](quickstart.md).
- **Se a meta falhar**: dar mais CPU ao banco e, depois, reduzir o peso do resumo no vetor.

## R4. Ordenação e nomes únicos **[testado]**

- **Decisão**: ordenar textos com a collation ICU `pt-BR-x-icu` e garantir nome único com índice sobre
  `lower(nome COLLATE "pt-BR-x-icu")`. Espaços nas pontas são removidos no schema.
- **Motivo**: a imagem Alpine ordena por bytes. Sem isso, o resultado foi "Erosão, Zona, abrigo, Água, Ética"; com
  ICU, "abrigo, Água, Erosão, Ética, Zona".

## R5. Critérios da busca avançada

- **Decisão**: `GET` com o parâmetro repetível `criterio=<operador>:<campo>:<termo>`, por exemplo
  `criterio=e:todos:inundação&criterio=nao:local:Marabá`. `q=texto` é atalho para `e:todos:texto`.
- **Motivo**: o endereço da busca pode ser compartilhado e cada critério pode ser retirado separadamente.
- **Avaliação**: da esquerda para a direita, sem precedência: `a E b OU c` é `(a E b) OU c`. `NÃO` significa "e não".
  Pares vazios são descartados. No primeiro par restante, `e` e `ou` são ignorados, mas `nao` continua negando.
- **Alternativa**: `POST /busca` com JSON (perde o endereço compartilhável).

## R6. Filtros, contagens e SC-005

- Tipo, temática, linha e local são os mesmos parâmetros na busca avançada e nos filtros laterais. `ano_inicial` e
  `ano_final` pertencem à busca; `ano` pertence ao filtro.
- A contagem de um grupo aplica a busca e os demais grupos, mas não o próprio grupo (FR-028).
- No grupo "produto anexado", "com produto" e os tipos de produto se somam, como nos demais grupos.
- Na busca de produtos, as contagens são de produtos, para coincidir com a lista que elas abrem.
- O mapa só conta trabalhos com coordenadas. A lista aberta a partir dele usa `com_coordenadas=true`; sem isso, as
  quantidades poderiam divergir.
- A lista pública não mostra a quantidade de usos, porque ela inclui trabalhos ocultos (FR-013).

## R7. Busca de produtos

- **Decisão**: `GET /trabalhos` e `GET /produtos` aceitam os mesmos critérios e filtros, e cada um devolve seu total.
  "Trabalhos e produtos" são as duas chamadas.
- Na busca de produtos, "todos os campos" e "produto" olham nome e descrição do produto. Os demais campos olham o
  trabalho de origem. Assim, buscar "inundação" não traz produtos que apenas pertencem a um trabalho sobre o tema.

## R8. Arquivos enviados

- **Decisão**: envio em duas etapas. `POST /admin/arquivos` valida e guarda o arquivo e devolve um identificador. O
  trabalho é salvo depois, em JSON, com seus produtos apontando para esses identificadores.
- **Motivo**: o trabalho e todos os produtos são gravados em uma única transação, com erros por campo. Um erro de
  texto não obriga a reenviar 200 MB.
- **Conteúdo**: em volume Docker, com o UUID como nome; no PostgreSQL ficam nome original, formato, tamanho e SHA-256.
  Guardar 200 MB no banco encareceria memória e backup.
- **Validação**: extensão e tamanho conforme a finalidade. PDF e imagens também têm a assinatura inicial conferida,
  pois são exibidos no navegador. Os demais são sempre baixados como anexo, com `X-Content-Type-Options: nosniff`.
- **Exclusão**: primeiro o commit, depois a remoção do disco. Assim, uma falha nunca deixa registro sem arquivo.
- **Arquivos sem uso**: cada envio remove os que estão há mais de 24 horas sem produto e os que sobraram no disco.
  Dispensa agendador.

## R9. Todos os erros de uma vez (FR-010) **[testado]**

- **Decisão**: todas as regras que não dependem do banco ficam nos schemas. Regras entre campos usam
  `field_validator` com `info.data`, no último campo envolvido. Um `model_validator(mode="after")` não roda quando
  outro campo falha, e o erro só apareceria na segunda tentativa.
- **Produtos**: união discriminada pelo campo `regra`, com um schema por regra. Campos ausentes do produto aparecem
  junto com os do trabalho. O Service confere se `regra` corresponde ao tipo escolhido.
- **Limite conhecido**: erros que dependem do banco (item excluído por outra pessoa durante o preenchimento, arquivo
  expirado) são apontados todos juntos, mas em uma segunda resposta.
- **Idioma**: as mensagens padrão do Pydantic são em inglês. O handler as converte para português pelo tipo do erro e
  nunca devolve o valor recebido, que pode ser uma senha.

## R10. Sessão e transação **[testado]**

- **Decisão**: o Service é o único dono da transação e chama `commit()` ao final de cada caso de uso. A dependência só
  abre e fecha a sessão; fechar sem commit descarta as mudanças.
- `Depends(get_session, scope="function")` fecha a sessão antes do envio da resposta. Sem isso, cada download de
  200 MB prenderia uma conexão do banco até terminar.

## R11. Autenticação

- **Decisão**: JWT HS256 com `PyJWT`, válido por 8 horas (configurável), e hash Argon2 com `pwdlib`.
- A conta é relida do banco a cada operação restrita. Desativá-la tem efeito imediato, sem sessão no servidor.
- Para e-mail inexistente, uma senha fictícia é conferida, para que o tempo de resposta não revele quais contas
  existem. O cálculo do hash roda fora do event loop.
- **Alternativas**: `passlib` (sem manutenção); refresh token (não pedido).

## R12. Contas por comando (FR-005)

- **Decisão**: `docker compose exec api python -m app.shared.cli <comando>`, com `argparse`. A senha é pedida no
  terminal e nunca passada como argumento.
- **Motivo do local**: a constituição só admite `core`, `shared`, `modules` e `main.py` em `app/`. O comando chama o
  Service de contas, como faria um router.

## R13. Comportamento por tipo, sem depender do nome

- **Decisão**: `tipos_produto.regra` e `tipos_producao.natureza` são valores internos. Itens iniciais recebem o valor
  correspondente; itens incluídos pela equipe recebem `outro`.
- **Motivo**: renomear "Dissertação" ou "Documento PDF" não pode quebrar a referência, o total de dissertações nem a
  validação. **Consequência**: se a equipe excluir um item inicial e o recriar, ele passa a seguir as regras de
  `outro`.

## R14. Referência ABNT (FR-035)

- Dissertação, conforme o protótipo: `SOBRENOME, Nome. Título. Ano. Dissertação (Mestrado Profissional em Gestão de
  Riscos e Desastres Naturais na Amazônia) – Instituto de Geociências, Universidade Federal do Pará, Belém, Ano.`
- Demais tipos: `SOBRENOME, Nome. Título. Ano. Tipo. Disponível em: <link>. Acesso em: <data>.`
- Produto: `SOBRENOME, Nome. Nome do produto. Versão X. Belém: PPGGRD/UFPA, Ano. Tipo.` O endereço público é
  acrescentado pelo WebApp, único que o conhece. Sem data do produto, vale o ano do trabalho.
- Até três autores separados por ponto e vírgula; a partir de quatro, o primeiro e "et al.". Filho, Júnior, Neto e
  Sobrinho acompanham o sobrenome.

## R15. Docker e dependências

- **Hot-reload**: com `WATCHFILES_FORCE_POLLING=true`, porque mudanças feitas no Windows não geram eventos dentro do
  container.
- **Portas**: configuráveis por `.env`. A porta 8000 está ocupada na máquina de desenvolvimento atual (Traefik), e a
  5432 também. Por isso `db` não publica porta: o acesso é pelo pgAdmin, na rede interna.
- **`pg_isready` com `-h 127.0.0.1`**: evita um falso "pronto" durante a inicialização, quando o servidor temporário
  só atende por socket.
- **Ambiente virtual em `/opt/venv`**: fora do diretório montado, para não ser encoberto pelo código do host.
- **SQLAlchemy fixado em `>=2.0,<2.1`**: a instalação sem limite trouxe a 2.1, e a constituição exige a 2.0.
- **`pgadmin4:latest`**: atende ao pedido. A imagem não é reproduzível, mas é só ferramenta de administração.

## R16. Bibliotecas complementares

| Biblioteca | Necessidade |
|------------|-------------|
| `uvicorn[standard]` | Servidor ASGI e hot-reload |
| `pyjwt` | Token JWT |
| `pwdlib[argon2]` | Hash de senha |
| `python-multipart` | Envio de arquivos |

## R17. Verificação de saúde

- **Decisão**: não criar endpoint de saúde. O FR-002 lista tudo o que é público e não o inclui. O healthcheck pedido é
  o do banco.
