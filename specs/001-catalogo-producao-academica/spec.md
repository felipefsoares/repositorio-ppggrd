# Feature Specification: Catálogo da Produção Acadêmica do PPGGRD/UFPA

**Feature Branch**: `001-catalogo-producao-academica`

**Created**: 2026-12-17

**Status**: Draft

**Input**: User description: "Segue anexo o arquivo de requisitos. São 31 requisitos em cinco áreas. A coluna
Origem indica a seção da tese ou a figura do protótipo de onde cada um foi extraído (ignorar a figura e
verificar diretamente o protótipo html também em anexo)."

**Fontes**: documento de requisitos (RF-01 a RF-31, RNF-01 a RNF-12) e protótipo navegável em
`docs/prototipo-ppggrd.html`. Em caso de divergência vale o documento de requisitos; o protótipo completa o que
o documento não detalha. Os dados do protótipo são fictícios.

**Escopo**: o serviço que guarda o catálogo, aplica as regras e fornece os dados e as operações de que as telas
precisam. A construção das telas (layout, menus, acessibilidade visual) não faz parte desta especificação.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Cadastrar e publicar um trabalho (Priority: P1)

Uma pessoa da equipe do Programa entra na área restrita, preenche os dados de um trabalho acadêmico, escolhe a
classificação nas listas do Programa e salva. O trabalho passa a constar do catálogo público imediatamente.

**Why this priority**: sem trabalhos cadastrados não há catálogo; todas as outras histórias dependem deste
conteúdo.

**Independent Test**: com as listas de classificação iniciais carregadas, entrar com uma conta válida, cadastrar
um trabalho completo e confirmar que ele pode ser consultado sem autenticação.

**Acceptance Scenarios**:

1. **Given** uma conta ativa, **When** a pessoa informa e-mail e senha corretos, **Then** obtém acesso à área
   restrita e pode ver seu nome, e-mail, perfil e permissões.
2. **Given** e-mail ou senha incorretos, **When** a pessoa tenta entrar, **Then** o acesso é negado com uma
   mensagem única, que não revela qual dos dois está errado.
3. **Given** uma pessoa não autenticada, **When** tenta cadastrar, editar, ocultar ou excluir algo, **Then** a
   operação é recusada e nada é alterado.
4. **Given** uma pessoa autenticada, **When** salva um trabalho com todos os campos obrigatórios válidos,
   **Then** ele é publicado e fica visível no catálogo, sem rascunho nem revisão.
5. **Given** um cadastro com ano "225" e link sem `https://`, **When** a pessoa tenta salvar, **Then** nada é
   gravado e todos os campos com problema são apontados de uma só vez, cada um com sua mensagem.
6. **Given** um local de estudo com coordenadas, **When** o trabalho é salvo sem coordenadas próprias, **Then**
   ele recebe as coordenadas do local.
7. **Given** uma conta inativa, **When** a pessoa informa e-mail e senha corretos, **Then** o acesso é negado.

---

### User Story 2 - Encontrar e consultar um trabalho (Priority: P1)

Um visitante digita um termo, vê os trabalhos encontrados e abre um deles para ler os dados bibliográficos, a
explicação em linguagem acessível, a referência para citação e o link do texto completo.

**Why this priority**: é a razão de existir do produto: dar visibilidade à produção do Programa. Com a História
1, forma a primeira versão utilizável.

**Independent Test**: com alguns trabalhos cadastrados, buscar um termo sem autenticação, conferir total, ordem
e paginação e abrir um resultado.

**Acceptance Scenarios**:

1. **Given** trabalhos que contêm "Inundação" no título ou no resumo, **When** o visitante busca "inundacao",
   **Then** recebe esses trabalhos, o total encontrado e o termo pesquisado.
2. **Given** uma busca com mais de uma página de resultados, **When** o visitante avança de página, **Then** vê
   os itens seguintes, sem repetição nem omissão, na mesma ordenação.
3. **Given** uma busca sem ordenação escolhida, **When** os resultados são apresentados, **Then** os mais
   recentes vêm primeiro.
4. **Given** um trabalho publicado, **When** o visitante o abre, **Then** vê os dados bibliográficos, os textos
   em linguagem acessível preenchidos, a fonte, a referência e o link do texto completo.
5. **Given** um trabalho aberto, **When** o visitante escolhe a temática, o local ou a orientação, **Then** vê a
   lista de trabalhos com a mesma classificação, em quantidade igual à anunciada.
6. **Given** um trabalho oculto, **When** o visitante busca por ele ou usa seu endereço direto, **Then** ele não
   é encontrado.

---

### User Story 3 - Refinar a busca (Priority: P2)

Um pesquisador combina vários termos em campos diferentes com E, OU e NÃO, limita por período e classificação e
ajusta o resultado com filtros que mostram quantos trabalhos há em cada opção.

**Why this priority**: torna o catálogo útil para pesquisa à medida que cresce, mas a busca simples já entrega
valor antes disso.

**Independent Test**: com trabalhos de anos, tipos e temáticas variados, executar combinações conhecidas e
comparar resultados e contagens com o esperado.

**Acceptance Scenarios**:

1. **Given** os pares "Todos os campos: inundação" E "Palavras-chave: ribeirinhos", **When** a busca é feita,
   **Then** só aparecem trabalhos que atendem aos dois.
2. **Given** os pares "Título: cheia" NÃO "Local de estudo: Marabá", **When** a busca é feita, **Then** nenhum
   resultado tem Marabá como local.
3. **Given** um período de 2023 a 2025, **When** a busca é feita, **Then** só aparecem trabalhos desses anos,
   incluindo os extremos.
4. **Given** um resultado filtrado, **When** o visitante marca dois tipos de produção e uma temática, **Then**
   vê trabalhos de qualquer dos dois tipos que também tenham a temática.
5. **Given** a contagem 4 ao lado de uma opção de filtro, **When** só essa opção é aplicada, **Then** o resultado
   tem exatamente 4 trabalhos.
6. **Given** critérios e filtros aplicados, **When** o visitante os limpa, **Then** volta a ver todos os
   trabalhos publicados.

---

### User Story 4 - Manter os trabalhos cadastrados (Priority: P2)

A equipe acompanha o catálogo em um painel: vê os números gerais, procura trabalhos, corrige dados, oculta ou
volta a mostrar e exclui definitivamente quando necessário.

**Why this priority**: mantém o catálogo correto ao longo do tempo, mas só faz sentido após os primeiros
cadastros.

**Independent Test**: com trabalhos já cadastrados, editar, ocultar, mostrar e excluir, conferindo a cada passo o
efeito no catálogo público.

**Acceptance Scenarios**:

1. **Given** um trabalho publicado, **When** a equipe o oculta, **Then** ele e seus produtos somem de buscas,
   contagens, temáticas e mapa, mas continuam no painel.
2. **Given** um trabalho oculto, **When** a equipe o mostra de novo, **Then** ele volta ao catálogo sem perda de
   dados.
3. **Given** um trabalho existente, **When** a equipe salva uma edição válida, **Then** os novos dados aparecem
   no catálogo, a data de atualização muda e a visibilidade permanece a mesma.
4. **Given** um trabalho com produtos, **When** a equipe o exclui, **Then** o trabalho, os produtos e os arquivos
   são removidos definitivamente.
5. **Given** o painel, **When** a equipe pesquisa por título ou autoria e filtra por "Ocultos", **Then** vê apenas
   os trabalhos ocultos correspondentes.
6. **Given** trabalhos sem coordenadas, **When** a equipe abre o painel, **Then** eles aparecem como pendências.

---

### User Story 5 - Gerenciar as listas de classificação (Priority: P2)

A equipe inclui, renomeia e exclui tipos de produção, temáticas, linhas de pesquisa, locais de estudo, tipos de
produto e orientadores, sem depender de mudança no sistema.

**Why this priority**: garante classificação padronizada e expansão do catálogo; as listas iniciais permitem
começar sem esta história.

**Independent Test**: incluir um valor em cada lista, usá-lo em um cadastro, renomeá-lo e tentar excluí-lo.

**Acceptance Scenarios**:

1. **Given** uma nova temática incluída, **When** a equipe cadastra um trabalho, **Then** a temática está
   disponível para escolha.
2. **Given** um item usado por algum trabalho, inclusive oculto, **When** a equipe tenta excluí-lo, **Then** a
   exclusão é recusada com a quantidade de usos.
3. **Given** um item renomeado, **When** um trabalho que o usa é consultado, **Then** aparece o novo nome.
4. **Given** um nome que já existe na lista, **When** a equipe tenta incluí-lo com outra combinação de maiúsculas
   ou espaços nas pontas, **Then** a inclusão é recusada.

---

### User Story 6 - Explorar por temática e por mapa (Priority: P3)

Um gestor público ou cidadão percorre as temáticas de riscos e desastres ou escolhe um município no mapa para ver
o que já foi pesquisado sobre ele.

**Why this priority**: amplia o alcance para quem não sabe o que buscar, mas depende de volume de conteúdo e de
coordenadas cadastradas.

**Independent Test**: com trabalhos em várias temáticas e locais, conferir contagens, pontos do mapa e listas
correspondentes.

**Acceptance Scenarios**:

1. **Given** trabalhos publicados, **When** o visitante abre as temáticas, **Then** vê cada uma com sua
   quantidade de trabalhos e, ao escolher uma, a lista tem essa mesma quantidade.
2. **Given** trabalhos com coordenadas, **When** o visitante abre o mapa, **Then** recebe, para cada local, nome,
   posição, quantidade de trabalhos e temática mais frequente.
3. **Given** um local no mapa, **When** o visitante o seleciona, **Then** vê os trabalhos daquele local.
4. **Given** um trabalho sem coordenadas, **When** o visitante consulta o mapa, **Then** o trabalho não é contado
   ali, mas continua disponível na busca.

---

### User Story 7 - Anexar e oferecer produtos (Priority: P3)

A equipe anexa a um trabalho os resultados práticos da pesquisa (sistema, aplicativo, programa, PDF ou outro
arquivo ou link). O visitante abre a página do produto, entende para que serve e o acessa ou baixa.

**Why this priority**: leva o resultado da pesquisa a quem pode usá-lo, mas é complementar ao trabalho.

**Independent Test**: anexar um produto de cada tipo a um trabalho e, sem autenticação, abrir cada um e executar
sua ação principal.

**Acceptance Scenarios**:

1. **Given** o cadastro ou a edição de um trabalho, **When** a equipe anexa vários produtos e salva, **Then** o
   trabalho lista todos e cada um tem página própria.
2. **Given** um sistema web com link `http://`, **When** a equipe tenta salvar, **Then** o link é recusado e nada
   é gravado.
3. **Given** um programa executável sem versão ou sem plataforma, **When** a equipe tenta salvar, **Then** os
   campos ausentes são apontados.
4. **Given** um PDF de 60 MB, **When** a equipe tenta salvar, **Then** o arquivo é recusado com a indicação do
   limite de 50 MB e nada é gravado.
5. **Given** um trabalho visível com um produto em arquivo, **When** a gravação termina, **Then** o produto já pode
   ser consultado e baixado pelo público.
6. **Given** um programa executável, **When** o visitante abre a página, **Then** vê tamanho, requisitos, versão e
   código de conferência e consegue baixá-lo, sem nenhuma indicação de que o arquivo foi verificado contra vírus.

---

### User Story 8 - Buscar produtos diretamente (Priority: P3)

Um visitante procura um aplicativo, sistema ou documento sem precisar saber de qual trabalho ele veio.

**Why this priority**: depende de haver produtos anexados (História 7) e da busca avançada (História 3).

**Independent Test**: com produtos de tipos diferentes, buscar somente produtos por nome e por tipo e abrir um
resultado.

**Acceptance Scenarios**:

1. **Given** a opção "somente produtos", **When** o visitante busca por um termo do nome ou da descrição, **Then**
   recebe produtos, cada um com tipo, descrição e trabalho de origem.
2. **Given** a opção "trabalhos e produtos", **When** a busca é feita, **Then** o visitante recebe os totais de
   trabalhos e de produtos separadamente.
3. **Given** o filtro "com produto anexado", **When** ele é aplicado, **Then** só aparecem trabalhos com ao menos
   um produto disponível ao público, com a quantidade indicada.

### Edge Cases

- Busca sem termo: devolve todos os trabalhos publicados, respeitando os filtros.
- Busca sem resultados: devolve total zero, sem erro.
- Página além da última: devolve lista vazia com o total correto.
- Ano inicial maior que o final: a busca é recusada com mensagem clara.
- Par campo + termo com termo vazio: é ignorado.
- Primeiro par da busca: não tem operador; os demais são avaliados na ordem em que aparecem.
- Apenas uma das coordenadas informada, ou valor fora da faixa válida: o cadastro é recusado.
- Temática secundária igual à principal ou repetida: o cadastro é recusado.
- Alteração das coordenadas de um local: vale para novos cadastros; os trabalhos existentes mantêm as suas.
- Autor sem orientação (ex.: artigo): a orientação continua obrigatória, conforme o protótipo.
- Arquivo com formato ou tamanho não permitido: é recusado com o limite aplicável.
- Substituição do arquivo de um produto publicado: o novo arquivo passa a ser oferecido e o antigo é removido.
- Trabalho oculto ou excluído com produto já divulgado: o endereço do produto deixa de funcionar.
- Mesma pessoa como orientação e coorientação: o cadastro é recusado.
- Conta desativada com acesso ainda válido: as operações da área restrita passam a ser recusadas.
- Duas pessoas editando o mesmo trabalho: prevalece a última gravação.
- Acesso expirado durante o preenchimento: a gravação é recusada e é pedido novo acesso.

## Requirements *(mandatory)*

### Functional Requirements

Entre parênteses está o requisito de origem. "Público" indica o que dispensa autenticação.

**Acesso (História 1)**

- **FR-001**: O sistema MUST exigir autenticação por e-mail e senha em toda operação da área restrita (RF-20,
  RNF-11).
- **FR-002**: O sistema MUST permitir sem autenticação apenas: entrar, buscar e consultar trabalhos e produtos
  visíveis, baixar seus arquivos, ver números do catálogo, temáticas e mapa, e obter os valores das listas
  usados nos filtros.
- **FR-003**: O acesso MUST expirar após um período definido, exigindo nova autenticação.
- **FR-004**: A pessoa autenticada MUST poder consultar nome, e-mail, perfil e permissões da própria conta.
- **FR-005**: Contas MUST ser criadas, ativadas, desativadas e ter a senha redefinida somente pelo responsável
  técnico, por comando executado no ambiente do sistema. Não há autocadastro nem recuperação de senha pela pessoa.
- **FR-051**: Cada conta MUST ter um perfil, administrador ou equipe, e uma situação, ativa ou inativa, definidos
  por comando. Contas inativas MUST ter o acesso recusado. Nesta versão, os dois perfis têm as mesmas permissões;
  a distinção permite acrescentar depois a gestão de contas por administradores sem recadastrar ninguém.

**Cadastro e manutenção de trabalhos (Histórias 1 e 4)**

- **FR-006**: A equipe MUST poder cadastrar, editar e excluir trabalhos com todos os campos do modelo de dados, a
  qualquer momento e sem limite de quantidade (RF-21, RF-26).
- **FR-007**: O sistema MUST exigir título, autoria (um ou mais nomes), orientação, ano, tipo de produção, linha
  de pesquisa, temática principal, palavras-chave, local de estudo, resumo, link do texto completo e o arquivo PDF do trabalho (RF-23). O PDF é enviado antes, em PDF de até 50 MB, e
  oferecido ao público para leitura e download.
- **FR-008**: Coorientação, temáticas secundárias, coordenadas e os quatro textos em linguagem acessível (problema,
  objetivos, principais resultados e relevância) MUST ser opcionais.
- **FR-009**: O sistema MUST validar: ano entre 2016 e o ano corrente; 3 a 6 palavras-chave; resumo de até 300
  palavras; link iniciado por `https://`; latitude de -90 a 90 e longitude de -180 a 180 (RF-23).
- **FR-010**: Quando houver erros, o sistema MUST recusar a gravação inteira e informar todos os campos inválidos,
  cada um com sua mensagem (RF-23).
- **FR-011**: Orientação e coorientação MUST ser escolhidas da lista gerenciada de orientadores, e não podem ser a
  mesma pessoa. O filtro por orientação MUST considerar apenas a orientação, não a coorientação.
- **FR-012**: O sistema MUST publicar o trabalho ao cadastrá-lo e permitir ocultá-lo ou mostrá-lo depois (RF-24).
- **FR-013**: Trabalhos ocultos e seus produtos MUST ficar fora de toda consulta, contagem e endereço público
  (RF-24).
- **FR-014**: A exclusão MUST ser definitiva e abranger os produtos e arquivos do trabalho (RF-21).
- **FR-015**: A equipe MUST poder listar, com paginação, todos os trabalhos, pesquisar por título ou autoria e
  filtrar por visíveis ou ocultos (RF-25).
- **FR-016**: O painel MUST informar as quantidades de trabalhos publicados, ocultos e sem coordenadas, e listar
  os trabalhos sem coordenadas como pendências.
- **FR-017**: O sistema MUST registrar as datas de cadastro e da última atualização de cada trabalho.

**Listas de classificação (História 5)**

- **FR-018**: A equipe MUST poder incluir, renomear e excluir itens de seis listas: tipos de produção, temáticas,
  linhas de pesquisa, locais de estudo, tipos de produto e orientadores (RF-22, RF-27, RNF-10).
- **FR-019**: Cada item MUST ter nome único na sua lista, sem diferenciar maiúsculas de minúsculas. Locais MUST
  aceitar também latitude e longitude, opcionais e sempre em par.
- **FR-020**: O sistema MUST recusar a exclusão de item em uso, informando a quantidade de usos, e mostrar essa
  quantidade na lista (RF-22).
- **FR-021**: Tipos de produto incluídos pela equipe MUST seguir as regras de "outro arquivo ou link".

**Busca e resultados (Histórias 2 e 3)**

- **FR-022**: O visitante MUST poder buscar por texto livre, sem diferenciar maiúsculas nem acentos; todas as
  palavras do termo devem ser encontradas (RF-01).
- **FR-023**: A busca em "todos os campos" MUST abranger título, autoria, orientação, coorientação,
  palavras-chave, resumo, temáticas, local e nome e descrição dos produtos disponíveis.
- **FR-024**: A busca avançada MUST aceitar vários pares campo + termo combinados por E, OU e NÃO, com os campos:
  todos, título, autoria, orientação, palavras-chave, resumo, local de estudo e produto (RF-02, RF-03, RF-29).
- **FR-025**: A busca MUST poder ser limitada por ano inicial e final, tipos de produção, temática, linha de
  pesquisa e local de estudo (RF-04, RF-05).
- **FR-026**: O resultado MUST informar o total encontrado e os critérios aplicados, para que possam ser exibidos,
  refinados, removidos um a um ou limpos (RF-06, RF-11).
- **FR-027**: O visitante MUST poder filtrar por ano, tipo de produção, temática, linha de pesquisa, orientação,
  local e produto anexado, vendo a quantidade de trabalhos em cada opção (RF-07, RF-31).
- **FR-028**: Opções do mesmo grupo de filtro MUST somar resultados; grupos diferentes MUST restringi-los. A
  contagem de um grupo MUST considerar a busca e os filtros dos demais grupos.
- **FR-029**: Filtros e contagens por temática MUST considerar a principal e as secundárias.
- **FR-030**: Os resultados MUST poder ser ordenados por mais recentes (padrão), relevância ou título de A a Z, e
  MUST ser paginados, com 10 itens por página como padrão (RF-08, RF-10).
- **FR-031**: Cada resultado MUST trazer tipo, ano, título, autoria, orientação, temática principal, local,
  quantidade de produtos disponíveis e referência para a página do trabalho (RF-09, RF-31).

**Página do trabalho (História 2)**

- **FR-032**: Cada trabalho MUST ter um endereço próprio e permanente (RF-12).
- **FR-033**: A consulta MUST trazer todos os dados bibliográficos, os textos em linguagem acessível preenchidos, o
  local como área ou território, as coordenadas e o link do texto completo (RF-13, RF-14, RF-15).
- **FR-034**: A consulta MUST identificar a fonte: Programa, autoria, link oficial e datas de cadastro e
  atualização (RNF-07).
- **FR-035**: O sistema MUST fornecer a referência do trabalho no padrão ABNT NBR 6023, com os dados disponíveis.
- **FR-036**: A consulta MUST trazer a quantidade de trabalhos com a mesma temática, o mesmo local e a mesma
  orientação, permitir listá-los e sugerir até 3 outros trabalhos da mesma temática (RF-16).

**Início, temáticas e mapa (História 6)**

- **FR-037**: O sistema MUST fornecer todas as temáticas com a quantidade de trabalhos visíveis, levando à lista
  correspondente (RF-17).
- **FR-038**: O sistema MUST fornecer, para cada local com trabalhos visíveis e com coordenadas, nome, posição,
  quantidade e temática mais frequente (RF-18).
- **FR-039**: O visitante MUST poder listar os trabalhos de um local selecionado no mapa (RF-19).
- **FR-040**: O sistema MUST fornecer para a página inicial os totais de trabalhos, de dissertações e de locais
  estudados, e os trabalhos mais recentes.

**Produtos anexados (Histórias 7 e 8)**

- **FR-041**: A equipe MUST poder anexar, alterar e remover produtos no cadastro e na edição do trabalho (RF-27).
- **FR-042**: Todo produto MUST ter nome, tipo e descrição; licença, data, instruções de uso e imagens são
  opcionais. A versão é opcional, exceto para programa executável.
- **FR-043**: O sistema MUST validar cada produto conforme o tipo (RF-28):

  | Tipo | Exigido | Limites do arquivo |
  |------|---------|--------------------|
  | Sistema web | Link `https://` | Não se aplica |
  | Aplicativo móvel | Link `https://` da Google Play ou da App Store; plataforma | Não se aplica |
  | Programa executável | Arquivo; plataforma; versão | .exe, .msi, .zip, .dmg ou .AppImage, até 200 MB |
  | Documento PDF | Arquivo | .pdf, até 50 MB |
  | Outro arquivo ou link | Link `https://` ou arquivo | Qualquer formato, até 200 MB |

- **FR-044**: Produtos MUST ficar disponíveis ao público assim que o trabalho visível é gravado, depois de validados
  o formato e o tamanho do arquivo (RF-28).
- **FR-045**: O sistema MUST NOT indicar que um arquivo foi verificado contra vírus, pois essa verificação está fora
  do escopo desta versão.
- **FR-046**: Imagens de produto MUST ter texto alternativo.
- **FR-047**: Cada produto MUST ter endereço próprio e fornecer nome, tipo, descrição, trabalho de origem, autoria,
  data, versão, licença, plataforma, instruções, imagens, referência para citação e os dados da ação principal
  conforme o tipo: acessar sistema, abrir na loja, baixar programa, ver ou baixar PDF, abrir link ou baixar
  arquivo (RF-30).
- **FR-048**: Arquivos para download MUST informar nome, formato e tamanho; programas executáveis MUST informar
  também um código de conferência do arquivo (RF-30).
- **FR-049**: A página do trabalho MUST listar seus produtos disponíveis, com referência para cada um (RF-31).
- **FR-050**: A busca MUST permitir escolher entre trabalhos e produtos, somente trabalhos ou somente produtos, e
  filtrar por tipo de produto. Na busca de produtos, período e classificação são os do trabalho de origem (RF-29).

### Key Entities *(include if feature involves data)*

- **Trabalho acadêmico**: produção do Programa. Reúne dados bibliográficos, classificação, coordenadas, textos em
  linguagem acessível, visibilidade e datas. Tem um tipo de produção, uma linha de pesquisa, um local, um
  orientador, um coorientador opcional, uma temática principal, várias secundárias e vários produtos.
- **Produto**: resultado prático de um único trabalho. Tem tipo, descrição, link ou arquivo, plataforma, versão,
  data, licença, instruções e imagens.
- **Arquivo do produto**: conteúdo enviado, com nome, formato, tamanho e código de conferência.
- **Tipo de produção, Temática, Linha de pesquisa, Tipo de produto, Orientador**: itens de listas gerenciadas, com
  nome único.
- **Local de estudo**: item de lista gerenciada, em geral município e UF, com coordenadas opcionais.
- **Conta da equipe**: pessoa autorizada na área restrita, com nome, e-mail, senha, perfil
  (administrador ou equipe) e situação (ativa ou inativa).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Os 31 requisitos funcionais do documento são atendidos no que cabe ao serviço, verificados um a um,
  exceto a verificação de vírus do RF-28, adiada.
- **SC-002**: Uma pessoa da equipe cadastra e publica um trabalho sem produtos em até 10 minutos, com os dados em
  mãos.
- **SC-003**: Um trabalho cadastrado, ocultado ou editado reflete a mudança no catálogo público em até 5 segundos.
- **SC-004**: Com 1.000 trabalhos cadastrados e 50 visitantes simultâneos, 95% das buscas mostram resultados em até
  2 segundos.
- **SC-005**: Em 100% dos casos verificados, a quantidade anunciada em filtros, temáticas e mapa é igual à da lista
  aberta a partir dela.
- **SC-006**: Nenhum trabalho oculto, produto de trabalho oculto ou operação da área restrita é acessível sem
  autenticação.
- **SC-007**: A equipe inclui um novo item de classificação e o usa em um cadastro sem ajuda técnica.
- **SC-008**: Em teste com visitantes, 90% encontram e abrem um trabalho sobre um tema dado na primeira tentativa.

## Assumptions

**Escopo**

- O serviço é consumido por um WebApp desenvolvido à parte. RNF-01 a RNF-05 e RNF-08 são responsabilidade dele;
  aqui se garantem os dados necessários.
- Botões de compartilhar, texto de "buscas frequentes", ano de início do mestrado e vínculo com a página oficial
  (RNF-09) são conteúdo das telas.
- A verificação das histórias e o RNF-12 são manuais, pois a constituição do projeto dispensa testes automatizados.

**Divergências entre as fontes e decisão adotada**

- A descrição do produto é obrigatória no documento e opcional no protótipo: adotada como obrigatória.
- A versão é opcional na tabela do documento, mas o RF-28 a pede para executável: obrigatória só nesse tipo.
- O link do texto completo é opcional (decisão posterior): se informado, deve iniciar por `https://`. Sem ele, a
  referência de trabalhos que não são dissertação omite "Disponível em" e "Acesso em".
- O protótipo mostra orientadores em uma seleção, mas o RF-22 não os inclui nas listas: foi criada uma sexta lista,
  "Orientadores", que as telas ainda precisam prever.
- O RF-07 não cita linha de pesquisa, mas as decisões de 16/12/2026 a incluem nos filtros: foi incluída.

**Padrões adotados**

- As listas começam com os valores do protótipo: 5 tipos de produção, 8 temáticas, 2 linhas de pesquisa, 8
  municípios com coordenadas e 5 tipos de produto, para revisão da equipe.
- Os orientadores do protótipo são fictícios. O Programa fornece os nomes reais para a carga inicial; sem ao menos
  um, não é possível cadastrar trabalhos.
- No mapa, o ponto usa as coordenadas do local; se ele não tiver, usa as do trabalho mais recente daquele local.
- Cada produto aceita até 5 imagens PNG, JPEG ou WebP, de até 5 MB cada.
- O modelo de dados não tem periódico, evento ou livro; a referência de artigos, capítulos e trabalhos em evento
  sai sem esses elementos.
- Não há importação em massa; os trabalhos existentes são cadastrados um a um.
- A proteção contra tentativas repetidas de acesso fica a cargo da hospedagem.

**Melhorias futuras, fora do escopo desta versão**

- Verificação de vírus dos arquivos enviados (parte do RF-28). Até lá, a equipe responde pela procedência dos
  arquivos, sobretudo dos executáveis, e as telas não devem exibir o aviso "Arquivo verificado" do protótipo.
- Gestão de contas pelo administrador dentro do sistema, com permissões diferentes por perfil.
- Recuperação de senha pela própria pessoa. Até lá, "Esqueci minha senha" deve orientar a procurar o responsável
  técnico.
