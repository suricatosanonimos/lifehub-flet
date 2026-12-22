# Auditoria do LifeHub em Flet

Data: 22/12/2026 · Escopo: leitura estática de `~/workspace/lifehub-flet/` e
do LifeHub Flutter traduzido em `~/workspace/lifehub-i18n/repo/`, mais
documentação pública do Flet/extensões. Nenhum código foi editado e nenhum
teste/build foi executado nesta auditoria (somente leitura); os sintomas de
aparelho foram analisados a partir do código, sem reprodução em aparelho —
onde a causa não é provável só pelo código, isso está dito explicitamente.

## Resumo executivo

O app é pequeno e coerente (~2.400 linhas de código do app + ~370 de testes),
com uma única dependência (`flet==1.1.4`) e SQLite da biblioteca padrão. Os
cinco sintomas relatados têm causa identificável no código:

| Sintoma | Causa provável (resumo) | Confiança |
|---|---|---|
| Flashcard vira bloco cinza gigante em branco | Erro de layout do Flutter em release (caixa cinza = `ErrorWidget`): `Row(wrap=True)` com filho `expand=True` e colunas aninhadas sem `tight`/altura definida dentro de coluna com scroll | Média — precisa de logcat/screenshot para fechar |
| Erro vermelho persiste em Tarefas com texto digitado | `_erro_campo()` grava `campo.error` e nada no app limpa o erro ao digitar (não há `on_change` em nenhum campo) | Alta — é determinístico no código |
| Cabeçalho encostando na barra de status | Não há `SafeArea` nem `AppBar`; só `page.padding = 16`, insuficiente no Android edge-to-edge | Alta |
| Pomodoro fixo em 25 min | `DURACAO = {"foco": 25*60, "pausa": 5*60}` hardcoded, sem seletor nem configuração salva | Alta — é o comportamento programado |
| Navegação inferior com 8 itens | As 8 abas vão todas para a `NavigationBar` (Material 3 recomenda 3–5); o rail lateral só aparece ≥840dp ou deitado ≥700dp, então tablet em pé (~800dp) também fica com 8 itens embaixo | Alta |

Notificações com som e com o app fechado são viáveis no Flet 1.1.4
empacotado: hoje existe extensão oficial `flet-notifications` na mesma
versão 1.1.4 (detalhes na seção 4). A biblioteca comunitária
`flet-android-notifications` funciona, mas entrou em modo de manutenção e
exige patch de build no workflow — não é mais a primeira escolha.

---

## 1) Estrutura atual do app Flet

### 1.1 Arquivos

```
lifehub-flet/
├── main.py                        16 linhas — atalho p/ rodar da raiz (web, porta 8550)
├── pyproject.toml                         — metadados + config do flet build
├── requirements.txt                       — flet[all]==1.1.4
├── README.md
├── .devcontainer/devcontainer.json        — Codespace (porta 8550, cria .venv)
├── .github/workflows/
│   ├── build-apk.yml                      — testes + flet build apk + artefato
│   └── testes.yml                         — só testes (push/PR)
├── src/
│   ├── main.py                   159 linhas — entrada, navegação, tema, lembretes
│   └── app/
│       ├── views.py            1.484 linhas — as 8 telas + componentes (monólito)
│       ├── db.py                 358 linhas — SQLite (classe Banco)
│       ├── ia.py                 152 linhas — Gemini/GPT via urllib + chat c/ ferramentas
│       ├── tema.py                78 linhas — paleta Material 3 claro/escuro
│       ├── tools.py               59 linhas — registro de 8 ferramentas p/ IA
│       ├── layout.py              56 linhas — regras responsivas (funções puras)
│       ├── notificacoes.py        46 linhas — parse de lembrete (só isso)
│       └── __init__.py             0 linhas
└── tests/  test_db.py · test_ia_tools.py · test_layout.py · test_views.py
```

Observações estruturais:

- `views.py` concentra 62% do código do app: componentes (`cabecalho`,
  `cartao`, `estado_vazio`, `campo_texto`, `notificar`,
  `confirmar_exclusao`) e as 8 telas. Funciona, mas qualquer correção de UX
  passa por esse arquivo; separar por tela (`views/tarefas.py` etc.) é
  refactor seguro quando houver uma segunda rodada de features.
- Não há `src/assets/` (sem ícone/splash próprios — o APK sai com o padrão
  do template do Flet), nem pasta `docs/` até esta auditoria.
- O README descreve 6 funcionalidades e não menciona Objetivos, tema,
  notificações nem configurações — ficou para trás em relação ao código.

### 1.2 Telas e navegação (`src/main.py`)

8 abas fixas em `ABAS` (linhas 13–22): Início, Tarefas, Objetivos, Notas,
Flashcards, Calendário, Pomodoro, IA. A função `mostrar(indice)`
(linhas 95–115) reconstrói a tela do zero a cada troca de aba e a cada
"atualizar" — consequências:

- Estado local se perde ao trocar de aba: índice do flashcard, mês do
  calendário, texto digitado em formulários, conversa da IA e, o mais
  sério, o Pomodoro em andamento (ver 2.4).
- Índices numéricos hardcoded espalhados (`ir_para(6)` para Pomodoro,
  `ir_para(7)` para IA em `views.py:306-311`, destinos dos cartões do
  Início em `views.py:256-267`): reordenar `ABAS` quebra atalhos em
  silêncio. Um `Enum`/dict nome→índice eliminaria a classe de erro.

Layout responsivo (`app/layout.py`): rail lateral quando largura ≥ 840dp
ou deitado com ≥ 700dp (`usar_rail`, linhas 31–41); conteúdo com largura
máxima de 1.100dp; grades de 2 colunas ≥ 700dp via `ResponsiveRow`.
Tablet em pé (~800dp, MatePad SE) usa barra inferior com os 8 itens e
conteúdo de 768dp — é o pior dos dois mundos (ver 2.5).

Orientação: as 4 orientações são liberadas em runtime
(`main.py:47-60`) e não há trava no `pyproject.toml` (há até teste
garantindo isso, `tests/test_layout.py`).

Tema: claro/escuro/sistema salvo no SQLite (`app/tema.py`), aplicado em
`main.py:36-42` e trocável na aba IA (`views.py:1273-1290`) — ou seja,
configurações do app moram dentro da aba IA, junto com API key e o
interruptor de notificações. Funciona, mas mistura "assistente" com
"configurações"; se a navegação for enxugada (2.5), vale uma tela
"Mais/Configurações" própria.

### 1.3 Banco SQLite (`src/app/db.py`)

Arquivo `lifehub.db` em `FLET_APP_STORAGE_DATA` (pasta privada do app no
Android) ou na pasta atual em dev (`caminho_banco`, linhas 14–17).
6 tabelas criadas com `CREATE TABLE IF NOT EXISTS` + migrações ad-hoc via
`PRAGMA table_info` (linhas 27–98):

| Tabela | Colunas | Uso |
|---|---|---|
| `tarefas` | id, titulo, feita, criada_em, tempo_focado_segundos, lembrete, notificado | lista + Pomodoro + lembrete |
| `notas` | id, titulo, conteudo, atualizada_em | CRUD simples |
| `flashcards` | id, pergunta, resposta, acertos, erros, criado_em | revisão, ordenado por erros |
| `objetivos` | id, titulo, prazo (curto/medio/longo), concluido, criado_em | 3 seções |
| `eventos` | id, titulo, dia, hora, notificado | calendário |
| `config` | chave, valor | tema, notificações, provedor e **API key da IA em texto puro** |

Pontos de atenção:

- **Sem `PRAGMA user_version` nem versionamento de migração**: o esquema
  evolui por "se a coluna não existe, adiciona". Serve para adicionar
  coluna; não serve para renomear/remover/transformar dados. Antes de
  crescer (hábitos, sessões de foco), adotar `user_version` com passos
  numerados.
- **Uma única conexão compartilhada entre threads**
  (`check_same_thread=False`, linha 23) sem lock: thread de lembretes
  (`main.py:141-155`, a cada 30s), thread do Pomodoro
  (`views.py:1133-1169`, grava foco a cada 30s e lê tarefas a cada
  segundo em `desenhar()`, linhas 1122–1125) e thread da UI escrevem no
  mesmo objeto `sqlite3`. O módulo serializa chamadas individuais, mas
  sequências ler-modificar-escrever podem se intercalar. Um
  `threading.Lock` em volta dos métodos de escrita (ou conexão por
  thread) fecha isso barato.
- **Sem backup/exportação**: desinstalar o app ou limpar dados apaga
  tudo, incluindo a API key. O LifeHub original tem backup JSON
  criptografado; aqui, exportar/importar JSON com a biblioteca padrão é
  o item de maior valor/esforço da seção 3.
- Sem chaves estrangeiras, índices ou `WAL` — irrelevante no volume
  atual (centenas de linhas), mas `tempo_focado_segundos` agregado na
  tarefa impede estatísticas por dia (não há histórico de sessões).
- `lembretes_vencidos()` (linhas 275–311): todo evento passado ainda não
  notificado (dia ≤ hoje, hora padrão 09:00) e toda tarefa com lembrete
  vencido disparam de uma vez ao abrir o app — quem ficar dias sem abrir
  recebe uma enxurrada de SnackBars, e `marcar_notificado` grava mesmo
  que o aviso não tenha sido visto (SnackBar some em 3,5s,
  `views.py:46`). Com notificação nativa agendada (seção 4), essa
  lógica muda de "polling + marcar" para "agendar/cancelar".

### 1.4 IA (`app/ia.py`, `app/tools.py`)

- Chamadas HTTPS com `urllib` (sem dependência extra): Gemini
  (`gemini-2.0-flash`, chave na query string da URL — linha 60-63, risco
  de vazar em log de proxy/servidor; o header `x-goog-api-key` evita) e
  GPT (`gpt-4o-mini`, Bearer). Modelos hardcoded.
- **Chamadas síncronas no handler da UI** (`views.py:1409-1444`): gerar
  flashcards/conversar bloqueia a interface por até 60s (timeout),
  só com uma `ProgressBar` que nem anima direito enquanto a thread está
  presa. Mover para thread/`page.run_task` com retorno via `page.update`.
- Chat com ferramentas: protocolo caseiro em JSON sobre o prompt
  (máx. 4 chamadas), 8 ferramentas em `tools.py` (criar/listar tarefa,
  nota, flashcard, evento, objetivo). Não é MCP de verdade, mas o
  registro está desenhado para virar.
- Sem histórico de conversa (cada pergunta é isolada) e a resposta
  substitui o balão anterior.

### 1.5 Testes

24 testes `unittest` em 4 arquivos, rodando no CI em todo push/PR e
antes do build do APK:

- `test_db.py` (7): CRUD das tabelas, tema, lembretes, objetivos.
- `test_ia_tools.py` (7): catálogo/execução das ferramentas e chat com
  `perguntar` mockado — nenhuma chamada real de API.
- `test_layout.py` (6): regras de rail/largura/colunas e ausência de
  trava de orientação no pyproject.
- `test_views.py` (4): constrói as 8 telas com página falsa
  (1280×800) e garante `show_dialog`/`pop_dialog` em vez de
  `page.open/close`.

Lacunas relevantes para os sintomas desta auditoria: nenhum teste de
interação (tocar Virar, digitar após erro, iniciar/pausar Pomodoro),
nenhum teste em tamanho de celular (360×640), nenhum teste de
`main.py`/navegação e nenhum teste de layout real — construir o controle
em Python não detecta erro de layout do Flutter, que só aparece
renderizando. É exatamente por isso que o bloco cinza do flashcard
passou verde no CI.

### 1.6 Dependências, pyproject e build Android

- `pyproject.toml`: `flet==1.1.4` como única dependência de runtime,
  `requires-python = ">=3.10"`, `[tool.flet]` com org
  `br.com.suricatosanonimos`, produto "LifeHub", `[tool.flet.app] path = "src"`.
  Sem permissões Android declaradas, sem ícone/splash, sem
  `build_number`/versão de build — todo APK sai como versão 0.2.0 e
  build padrão do template, o que dificulta saber qual APK está no
  aparelho e atualizar por cima preservando dados.
- `requirements.txt`: `flet[all]==1.1.4` — diverge do pyproject (o
  `[all]` traz CLI/desktop/web para o ambiente de CI/dev; o
  empacotamento usa as dependências do pyproject). A divergência é
  inofensiva hoje, mas é o tipo de coisa que morde ao adicionar uma
  extensão: ela precisa entrar **nos dois** lugares (pyproject para
  empacotar, requirements para o CI instalar/importar nos testes).
- `requires-python = ">=3.10"` aberto: segundo a documentação do
  `flet build`, a versão de Python empacotada é a maior suportada que
  satisfaz o especificador — ou seja, o APK pode sair com Python mais
  novo que o 3.12 testado no CI, sem ninguém perceber. Fixar
  (`>=3.12,<3.13`) ou passar `--python-version` no workflow torna o
  build reproduzível. (Também importa para notificações:
  `flet-android-notifications` exige Python ≥ 3.11.)
- Workflows: `build-apk.yml` (push na main + manual) instala
  requirements, roda testes, `flet build apk --yes --verbose` e sobe
  `build/apk/*.apk` como artefato `lifehub-flet-apk`. Sem cache de
  Flutter/pub, sem assinatura de release configurada (vale a assinatura
  padrão do template — trocar de assinatura depois impede atualizar por
  cima sem desinstalar, perdendo o banco), sem AAB/split por ABI (APK
  universal, maior). `testes.yml` duplica a etapa de testes em push/PR.

---

## 2) Bugs prováveis a partir dos sintomas

### 2.1 Flashcard vira bloco cinza gigante em branco

Onde: `src/app/views.py`, `tela_flashcards()` (linhas 686–873),
principalmente `desenhar()` (756–869).

Leitura do sintoma: "bloco cinza em branco" é a assinatura clássica de
erro de layout/renderização do Flutter em build release — em debug
aparece a tela vermelha com a exceção; em release, a subárvore que
falhou é substituída por uma caixa cinza vazia (documentação oficial do
Flutter, "Common errors": tela cinza em release = exceção não tratada
ou erro de renderização). Não há nenhuma cor cinza definida para o
cartão no código (gradiente roxo `#7C3AED→#5B21B6`, verde ao virar), o
que reforça que o bloco não é o cartão pintado errado, e sim o
`ErrorWidget` ocupando o espaço dele — "gigante" porque o erro herda o
espaço que a subárvore tentou ocupar.

Suspeitos, em ordem:

1. **`Row(wrap=True)` com filho `expand=True`** (linhas 785–798): a
   linha "Cartão X de Y + espaçador + chips de acertos/erros" usa
   `wrap=True` e um `ft.Container(expand=True)` como espaçador
   (linha 789). No Flutter, `wrap` vira `Wrap`, e filho flex
   (`Expanded`) dentro de `Wrap` é inválido — gera erro de
   ParentData/constraints. É a combinação mais "ilegal" da tela.
   (Objetivos tem o mesmo padrão: campo `expand=True` dentro de
   `Row(wrap=True)`, linhas 546–552 — se a tela de Objetivos também
   mostrar bloco cinza no aparelho, está confirmado.)
2. **Colunas aninhadas sem `tight` dentro de coluna com scroll**:
   `tela()` (linhas 173–175) é `Column(scroll=AUTO)`; dentro dela,
   `area = ft.Column(spacing=14)` (linha 754, `tight=False` por padrão
   = ocupar toda a altura disponível) e, dentro do cartão, outra
   `Column` sem `tight` (linhas 809–825). Em contexto de scroll a
   altura é ilimitada; coluna que quer "toda a altura" em altura
   ilimitada é o erro clássico de unbounded height.
3. **Cartão sem altura nem alinhamento** (linhas 801–830): o
   `Container` do cartão não tem `height`, `aspect_ratio` nem
   `alignment`; a altura depende só do conteúdo + padding vertical de
   36. Combinado com o item 2, o cartão pode esticar para a altura da
   viewport com o texto colado no topo — "gigante em branco" mesmo sem
   erro fatal. O `ink=not virado` com gradiente (linhas 826–829) é
   outro candidato a comportamento estranho de pintura (ink precisa de
   `Material` ancestral; o Flet costuma prover, mas gradiente + ink é
   combinação pouco testada).
4. `ft.Chip(label=ft.Text(...), bgcolor=ft.Colors.GREEN_50/RED_50)`
   (linhas 790–795) e `ProgressBar(color=cor)` com cor em hex
   (linhas 799–800): APIs válidas no 1.1.4, mas são os únicos usos de
   `Chip` no app — entram na lista de bisseção.

Bugs funcionais vizinhos, certos pelo código:

- **Responder volta sempre ao primeiro cartão**: `responder()`
  (linhas 766–775) incrementa `estado["indice"]` e chama
  `atualizar()`, que reconstrói a tela inteira — `estado` novo com
  `indice=0`. Como a lista é ordenada por erros desc
  (`db.py:177`), o usuário fica preso revisando o cartão com mais
  erros. O correto é redesenhar só a área (`desenhar(); page.update()`)
  com a lista recarregada, sem reconstruir a tela.
- `cartoes` é um retrato tirado na abertura da tela (linha 687);
  contadores de acertos/erros exibidos ficam velhos após responder.

Correção sugerida (não aplicada): tirar o espaçador `expand` da linha
com `wrap` (usar `alignment=SPACE_BETWEEN` ou texto com `expand` sem
wrap), `tight=True` em `area` e na coluna interna do cartão, altura
mínima fixa no cartão (ex.: `height=280` ou `aspect_ratio`) com
`alignment=CENTER` e `bgcolor` sólido de reserva atrás do gradiente.
Para fechar o diagnóstico: rodar o APK com `adb logcat` (a exceção do
Flutter aparece no log mesmo em release) ou screenshot indicando se
cabeçalho/botões sobrevivem e só o cartão fica cinza (subárvore do
cartão) ou se a área inteira some (linha dos chips/`area`).

### 2.2 Erro de validação vermelho persistente em Tarefas

Onde: `src/app/views.py:178-181` (`_erro_campo`), `campo_texto`
(163–166) e `tela_tarefas` (320–440).

Causa certa: `_erro_campo()` faz `campo.error = mensagem` e **nada no
app inteiro volta `error` para `None`**. Não há um único `on_change` em
campo de texto (os únicos `on_change` são checkboxes e o interruptor de
notificações). Então: tocar "Adicionar" com o campo vazio pinta o erro;
digitar o texto não limpa; o vermelho só some se o envio der certo
(a tela é reconstruída com campo novo) — exatamente o sintoma.

O mesmo defeito existe em todos os formulários que usam `_erro_campo`:
Objetivos (linha 458), Notas (570), Flashcards (699/702), Calendário
(978) e IA (1411/1428), incluindo o campo de lembrete de Tarefas
(linha 337), cujo erro de formato também persiste após corrigir.

Correção sugerida: em `campo_texto()`, instalar um `on_change` padrão
que limpa `error` quando há texto (respeitando um `on_change` próprio
se passado), e limpar os erros no início de cada `adicionar/salvar`.
Nota: `campo.error` é a propriedade correta no Flet 1.1.4
(`error_text` é o nome legado) — o problema não é a API, é o ciclo de
vida. Bônus: `autofocus=True` no campo de tarefa (linha 324) reabre o
teclado a cada reconstrução da tela, inclusive após excluir/concluir
uma tarefa.

### 2.3 Cabeçalho encostando na barra de status

Onde: `src/main.py:40` (`page.padding = 16`) e montagem da página
(linhas 125–134); cabeçalhos em `views.py:104-118` e hero do Início
(linhas 227–252).

Causa: não há `ft.SafeArea` nem `page.appbar` em lugar nenhum. No
Android atual (edge-to-edge, template Flutter recente), o conteúdo é
desenhado **embaixo** da barra de status; o único respiro é o padding
fixo de 16dp da página, menor que a altura típica da barra de status
(~24–32dp, mais com câmera/notch). Resultado: selo + título colados ou
parcialmente sob os ícones do sistema. No navegador/Codespace não
aparece, por isso passou despercebido.

Correção sugerida: envolver a `Row` principal em
`ft.SafeArea(expand=True, content=...)` (a documentação do Flet
recomenda `SafeArea` justamente para isso), mantendo o padding de
16dp como respiro interno. Não resolver com `padding` superior fixo
maior: quebra em paisagem/tablet e não acompanha notch. Atenção ao
lado inferior: a `NavigationBar` já trata a própria área; o
`SafeArea` completo pode somar respiro duplo embaixo — avaliar
`avoid_intrusions_bottom=False` se ficar espaço sobrando.

### 2.4 Pomodoro fixo em 25 minutos

Onde: `src/app/views.py:1085-1262`, `DURACAO` na linha 1090.

Não é bug, é ausência de recurso: `{"foco": 25*60, "pausa": 5*60}`
hardcoded, relógio inicial `"25:00"` (linha 1100), subtítulo fixo
(linha 1201) e atalho "Focar 25 min" no Início (linha 306). Não há
seletor de duração nem chave em `config`. O LifeHub original tem
presets de 25/45/60, duração personalizada (1–1440 min), cronômetro
livre e ruído branco (`features/focus/`).

Problemas vizinhos do Pomodoro atual, mais graves que a duração fixa:

- **Sair da aba mata o timer visual e pode duplicar timers**: o estado
  é local da tela; trocar de aba reconstrói tudo. A thread antiga
  continua rodando sobre controles desconectados, chamando
  `page.update()` a cada segundo (linhas 1143–1148) e gravando foco;
  voltar à aba cria um segundo timer zerado. Pausar/zerar têm corrida
  com a thread (ela só percebe `rodando=False` no próximo segundo).
- **Contagem por decremento** (`restante -= 1` a cada `sleep(1)`):
  acumula deriva e, com o app em segundo plano/tela apagada, o Android
  pode congelar o processo — o timer atrasa ou nunca termina, e o
  aviso de fim é só um SnackBar (sem som, sem notificação nativa).
  O desenho certo é guardar o instante-alvo (`deadline`) e derivar o
  restante dele; com notificação agendada (seção 4), o fim avisa mesmo
  com o app fechado.
- `desenhar()` consulta `listar_tarefas()` inteira a cada segundo
  (linhas 1122–1125) só para mostrar o total focado.
- Ao terminar a fase, não inicia a próxima automaticamente (só troca o
  rótulo do botão) e não há ciclos (ex.: pausa longa a cada 4 focos).

Correção sugerida: chips de preset (15/25/45/60) + personalizado,
pausa configurável (5/10/15), persistir em `config`
(`pomodoro_foco_min`/`pomodoro_pausa_min`), travar troca de duração
com o timer rodando (ou aplicar ao zerar), estado do timer fora da
tela (objeto no `main.py` passado para a view) com `deadline`, e
agendar a notificação de fim ao iniciar.

### 2.5 Navegação inferior com 8 itens

Onde: `src/main.py:13-22` (`ABAS`), `NavigationBar` linhas 117–124,
regra do rail em `app/layout.py:31-41`.

Causa: as 8 abas vão integralmente para a barra inferior sempre que o
rail não está ativo — celular em pé e tablet em pé (~800dp < 840dp).
Material 3 especifica 3–5 destinos para navigation bar; com 8, cada
item tem ~45dp num celular de 360dp (abaixo do alvo de toque
recomendado de 48dp) e rótulos como "Flashcards", "Calendário" e
"Pomodoro" truncam. O LifeHub original resolve isso com 4 páginas +
botão central de criar = 5 destinos, e os ~40 módulos vivem dentro da
aba "Dados" (`lib/app/home_screen.dart`).

Correção sugerida (sem perder telas): barra inferior com 5 destinos —
por exemplo Início, Tarefas, Calendário, Estudos (Flashcards +
Pomodoro como segmentos internos) e Mais (Objetivos, Notas, IA,
Configurações) — mantendo o rail com as 8 no tablet deitado/tela
larga, onde há espaço. Alternativa mínima: baixar o limiar do rail
para ≥700dp (tablet em pé ganha rail) e usar
`label_behavior` para mostrar rótulo só do item selecionado no
celular; melhora, mas 8 alvos continuam apertados. A primeira opção
também resolve o "configurações dentro da aba IA" (1.2).

---

## 3) O que o LifeHub original tem e falta no Flet

O original (`~/workspace/lifehub-i18n/repo/`, Flutter + Drift/SQLite,
212 arquivos Dart em `lib/`, ~50 tabelas, 150 arquivos de teste) é um
"Life OS" com ~40 módulos em `lib/features/`: tarefas, projetos,
listas, hábitos, calendário/eventos, grade de aulas/cursos, metas,
foco, revisão semanal/mensal, caixa de entrada, planejamento noturno,
automações, finanças, viagens, casa/garantias, medicamentos/cartão de
emergência, leitura, filmes/séries, humor/relacionamentos,
aniversários, encomendas, clima, biblioteca/notas com anexos,
conhecimento offline (primeiros socorros etc.), busca global, backup
JSON criptografado, arquivados/lixeira, notificações nativas
(`flutter_local_notifications` + `workmanager`) e widgets Android.

Copiar isso inteiro para o Flet seria inchar o app e brigar com a
plataforma. O recorte abaixo separa o que cabe no desenho atual
(SQLite local, stdlib, sem dependência nova, sem aba nova) do que não
cabe.

### 3.1 Cabe sem inchar (recomendado, em ordem de valor/esforço)

| Recurso (original) | Situação no Flet | Como caberia | Esforço |
|---|---|---|---|
| **Backup exportar/importar JSON** | Não existe; desinstalar apaga tudo | Serializar as 6 tabelas com `json` da stdlib; compartilhar/baixar via serviços do Flet (`Share`/`FilePicker`); importar com validação e confirmação; **excluir a API key** do arquivo | P |
| **Hábitos com check-in, meta e sequência (streak)** | Não existe (`features/habit/`: meta diária/semanal, `streak()`, progresso semanal, lembrete) | 2 tabelas (`habitos`, `habito_registros` com data+valor); seção dentro de Objetivos ou cartão no Início com check do dia — **sem aba nova**; lembrete reaproveita a notificação agendada | M |
| **Estatísticas/resumo da semana** | Início mostra só contadores do momento | Exige registrar histórico: `concluida_em` em tarefas e tabela `sessoes_foco` (início, minutos, tarefa) em vez de só somar na tarefa; gráficos de barra simples com `Container`/`ProgressBar`, sem biblioteca de chart. Mostra: tarefas concluídas 7 dias, minutos de foco 7 dias, acertos de flashcards, streaks | M |
| **Flashcards com repetição espaçada (SRS) e baralhos** | Só acertos/erros, ordem por erros | Colunas `baralho`, `intervalo_dias`, `proxima_revisao`; "Errei" volta amanhã, "Acertei" dobra o intervalo (SM-2 simplificado); filtro por baralho; embaralhar e editar cartão. É o que transforma revisão em estudo de verdade | P–M |
| **Foco configurável + histórico** | 25/5 fixo (2.4) | Presets/personalizado + `sessoes_foco` (alimenta estatísticas); cronômetro livre é trivial depois do `deadline` | P |
| **Tarefas: editar, prioridade, prazo** | Só criar/concluir/excluir; lembrete é texto livre `22/12 14:30` | Diálogo de edição reaproveitando o de notas; colunas `prioridade`, `prazo`; seletores de data/hora do Flet (`DatePicker`/`TimePicker`) no lugar do texto livre, mantendo o parse atual como atalho | P–M |
| **Busca global** | Não existe | Um campo no Início (ou diálogo) com `LIKE` em tarefas/notas/flashcards/eventos/objetivos; tocar leva à aba | P |
| **Objetivos com progresso e marcos** | Só título + prazo + concluído (original tem marcos e progresso associado) | Coluna `progresso` (0–100) com slider, ou marcos simples como checklist em tabela filha | P |
| **Notas: fixar, etiquetas, markdown** | Título + texto puro | Colunas `fixada`, `etiquetas` (texto separado por vírgula); renderizar com `ft.Markdown` na leitura | P |
| **Caixa de entrada / captura rápida** | Não existe | Um campo "anotar rápido" no Início que cai em Notas com etiqueta `inbox` para triar depois — sem módulo novo | P |
| **Revisão semanal guiada** | Não existe (`features/review/`) | Cartão no Início aos domingos com os números da semana (depende das estatísticas) + campo de texto salvo como nota | P (após estatísticas) |
| **Calendário: visão semanal e recorrência** | Só mês + eventos avulsos | Recorrência simples (`repete`: diario/semanal/mensal) expandida na leitura; semana como lista de 7 dias. ICS importar/exportar é texto puro, viável depois | M |

### 3.2 Não cabe sem inchar (ou não cabe no Flet empacotado)

- **Finanças, grade de aulas/cursos, medicamentos, viagens, casa e
  garantias, leitura/mídia, humor/relacionamentos, encomendas,
  credenciais, primeiros socorros/conhecimento offline, clima com
  localização**: cada um é um módulo inteiro no original, com tabelas,
  telas e regras próprias. Adicionar qualquer um como "aba" piora o
  problema da navegação (2.5) e dilui o foco estudo/produtividade que
  o app Flet tem hoje. Se um dia entrar, que seja um de cada vez, com
  demanda real — e credenciais, nunca sem criptografia de verdade.
- **Anexos de arquivo/imagem nas notas, OCR, widgets na tela inicial,
  captura por compartilhamento (share intent), automações em segundo
  plano**: dependem de integração nativa Android que o Flet não expõe
  de forma suportada no empacotamento atual; exigiriam extensão
  própria ou template customizado. Fora de escopo.
- **Ruído branco no Pomodoro** (original tem): precisa de reprodução
  de áudio — o núcleo do Flet 1.1.4 não tem serviço de áudio (há
  `HapticFeedback` e `Wakelock`); seria outra extensão (`flet-audio`)
  + arquivos de som no APK. Possível, mas é dependência nova só para
  isso; o som de fim de foco se resolve com notificação (seção 4).
- **Backup criptografado** (Argon2id + AES-GCM no original): sem
  dependência de criptografia no projeto, o JSON puro da 3.1 já cobre
  o risco principal (perder os dados); criptografar fica para quando
  houver dependência justificada.

---

## 4) Notificações com som no Flet 1.1.4 empacotado (Android)

### 4.1 Estado atual

Hoje não há notificação do sistema: `notificar()` (`views.py:32-54`) é
um `SnackBar` dentro do app, e os lembretes dependem de uma thread que
acorda a cada 30s enquanto o app está aberto (`main.py:136-155`).
App fechado, minimizado por muito tempo ou tela apagada = nenhum
aviso, nenhum som. O próprio `app/notificacoes.py` (linhas 1–11) já
documenta isso e antecipa a extensão.

### 4.2 Opções

**A. `flet-notifications` (oficial, recomendado).** Extensão oficial do
Flet sobre `flutter_local_notifications`, documentada em
flet.dev/docs/services/notifications, com release **1.1.4** no PyPI —
mesma numeração do Flet usado aqui. Pelo que a documentação afirma:

- A extensão injeta no manifest os receivers de agendamento/reboot e
  as permissões `POST_NOTIFICATIONS`, `VIBRATE` e
  `RECEIVE_BOOT_COMPLETED`, e o `flet build` liga o core library
  desugaring que o plugin exige, via configurações de build da própria
  extensão — ou seja, **sem patch manual de Gradle/manifest e sem
  passo extra no workflow**.
- API: `Notifications()` como serviço (não vai para `page.controls`),
  `request_permissions()`, `show()`, `schedule()` (data ou atraso,
  recorrência por componentes de calendário), `cancel()`,
  `get_pending()`, canais Android com importância e `play_sound`,
  ações/botões, foreground service.
- **Som**: canal com `importance=HIGH` e `play_sound=True` (padrão)
  toca o som de notificação do sistema e vibra, respeitando
  silencioso/Não Perturbe e o que o usuário mudar nas configurações
  do canal. Importância/som/vibração do canal são **imutáveis após a
  criação** — só o usuário altera depois; se um dia quiser mudar,
  precisa de um novo ID de canal. Som personalizado (arquivo próprio)
  não aparece na API documentada de canais — se um toque próprio for
  requisito, confirmar antes; para "avisar com som", o padrão basta.
- **Precisão**: o modo padrão é inexato (`INEXACT_ALLOW_WHILE_IDLE`) —
  o Android pode atrasar alguns minutos, sem permissão especial. Para
  horário cravado (Pomodoro, lembrete de prova), o modo exato exige
  declarar `SCHEDULE_EXACT_ALARM` e o usuário conceder nas
  configurações do sistema (Android 14+ nega por padrão);
  `request_exact_alarm_permission()` abre a tela certa e
  `can_schedule_exact_alarms()` confere. Desenho correto: tentar
  exato, cair para inexato se negado, nunca quebrar.
- Agendada, a notificação é entregue pelo sistema **com o app
  fechado** e sobrevive a reboot/atualização (receivers da extensão).
  O que não roda com o app fechado é o Python: toque/ação são
  entregues/reproduzidos quando o app abre.

**B. `flet-android-notifications` (comunitária).** Era a opção citada
no código. Versão atual 0.13.0, exige Python ≥3.11 e `flet>=1.1.2,<2`
(compatível com o 1.1.4), também sobre `flutter_local_notifications`,
com recursos até mais amplos (som personalizado via `res/raw`, ações
com resposta inline, foreground service detalhado). Porém: o próprio
projeto anuncia **modo de manutenção a partir de março/2027** e
recomenda a oficial para projetos novos; e o build exige patch —
`flet build apk`, depois `flet-android-notifications-patch
--project-root build/flutter`, depois rebuild (o README sugere
`flutter build apk --release` dentro de `build/flutter`, o que muda o
workflow: instalar Flutter, caminho do artefato muda, patch precisa
rodar de novo a cada regeneração do template). Só vale se a oficial
não cobrir um requisito concreto (ex.: som próprio).

**C. `plyer`/`pyjnius`/`android-notify`.** Não recomendado: o processo
Python do Flet empacotado é isolado das APIs Android; essas rotas
exigem patches manuais de Gradle/ProGuard/manifest no template
gerado, frágeis a cada atualização do Flet.

**D. Só dentro do app (complemento, não substituto).**
`ft.HapticFeedback` (núcleo do Flet) para vibrar e, se quiser um bipe
com o app aberto, uma extensão de áudio. Não acorda app fechado nem
tela apagada — não resolve lembrete/Pomodoro sozinho.

### 4.3 O que mudaria (opção A)

`pyproject.toml`:

```toml
[project]
dependencies = [
    "flet==1.1.4",
    "flet-notifications==1.1.4",
]

[tool.flet.android.permission]
"android.permission.SCHEDULE_EXACT_ALARM" = true
```

(`POST_NOTIFICATIONS`/`VIBRATE`/`RECEIVE_BOOT_COMPLETED` já vêm da
extensão; `SCHEDULE_EXACT_ALARM` só entra se quiser horário exato —
recomendado para Pomodoro/lembretes. Não declarar
`USE_FULL_SCREEN_INTENT` nem foreground service sem necessidade.)

`requirements.txt`: adicionar `flet-notifications==1.1.4` para o CI
instalar e os testes importarem. E fixar o Python (1.6) para o
empacotado ser o testado.

Workflow `build-apk.yml`: nenhum passo novo de patch. Vale adicionar
uma conferência barata de que o manifest gerado contém as permissões/
receivers (ex.: inspecionar o APK do artefato) na primeira build, e
manter os testes antes do build. Notificação de verdade **não se
testa em CI** — precisa de checklist em aparelho (4.5).

Código (desenho, sem editar agora):

1. Instanciar `Notifications` uma vez no `main.py`, guardar referência
   e passar para as telas que agendam (ou um módulo
   `app/notificacoes.py` de verdade, substituindo o atual).
2. Pedir permissão num gesto do usuário: ao ligar o interruptor de
   notificações (hoje em `views.py:1301-1305`) ou ao criar o primeiro
   lembrete — nunca na abertura fria do app. Se negada, explicar e
   oferecer `open_settings()`.
3. Criar canal único `lembretes` (nome "Lembretes", importância alta,
   som e vibração ligados) na inicialização — antes de qualquer
   agendamento, porque o Android descarta notificação para canal
   inexistente.
4. Agendar na criação: tarefa com lembrete e evento com hora ganham
   `schedule()`; Pomodoro agenda o fim ao iniciar e cancela ao
   pausar/zerar. Cancelar/reagendar ao excluir/concluir/editar.
   IDs estáveis derivados do registro (ex.: tarefa `100000+id`,
   evento `200000+id`, Pomodoro fixo `300001`) para cancelar sem
   guardar mapa.
5. Reconciliar na abertura: `get_pending()` × banco — reagendar o que
   falta (ex.: permissão concedida depois), cancelar órfãos, e
   aposentar o polling de 30s ou mantê-lo só como reserva para
   web/desktop, sem duplicar aviso (o `notificado` atual precisa virar
   estado de agendamento, senão o SnackBar e a notificação disparam
   juntos).
6. Proteger web/desktop: em navegador o agendamento não é suportado
   pela extensão; o caminho atual (SnackBar) continua como reserva,
   decidido por `page.web`/`page.platform`.

### 4.4 Limites reais (vale para qualquer opção)

- **Permissão negada = silêncio.** Android 13+ exige
  `POST_NOTIFICATIONS` concedida; se o usuário negar duas vezes, só
  reativa nas configurações do sistema. O app precisa funcionar bem
  sem ela e dizer isso claramente.
- **Exato é concessão, não direito.** Sem `SCHEDULE_EXACT_ALARM`
  concedido, o aviso pode atrasar minutos (modo inexato) — aceitável
  para lembrete de tarefa, ruim para fim de Pomodoro. Huawei/EMUI
  (aparelho do usuário) ainda aplica economia de bateria agressiva:
  pode ser preciso orientar a liberar o app da otimização de bateria
  se os avisos atrasarem, como o próprio LifeHub original alerta no
  README sobre notificações/widgets.
- **Som não é garantido pelo app**: modo silencioso, Não Perturbe,
  volume de notificação e ajustes do canal pelo usuário mandam mais
  que o código. Canal criado errado (importância baixa/sem som) não
  se corrige por código — só com novo ID de canal ou o usuário
  ajustando nas configurações.
- **Force-stop cancela tudo** até o app ser aberto de novo (regra do
  Android). Reboot e atualização do app, não: os receivers restauram.
- **Atualizar por cima exige a mesma assinatura.** Se o APK novo sair
  com assinatura diferente do instalado, o Android exige desinstalar
  — perdendo banco e permissões. Definir assinatura de release
  estável (keystore guardada fora do repositório, segredo no CI) é
  pré-requisito prático antes de distribuir a versão com
  notificações.
- Toque na notificação abre o app e entrega o payload; ação em
  segundo plano não executa Python na hora (é reproduzida na próxima
  abertura). Para este app, toque que abre na aba certa já basta.

### 4.5 Checklist de validação em aparelho (quando implementar)

1. Instalar por cima do APK atual (mesma assinatura): dados e
   configurações preservados.
2. Ligar notificações → sistema pede permissão → conceder; criar
   tarefa com lembrete para +2 min, fechar o app (remover dos
   recentes), esperar: chega com som e vibração.
3. Repetir com a tela apagada e com o app em segundo plano.
4. Pomodoro curto de teste (quando houver duração configurável):
   iniciar, sair do app, aviso de fim no horário; pausar cancela o
   aviso.
5. Negar a permissão: app não quebra, avisa e oferece abrir
   configurações; conceder depois e conferir que lembretes futuros
   voltam a agendar (reconciliação).
6. Excluir/concluir tarefa com lembrete: notificação não chega.
7. Reiniciar o aparelho com lembrete futuro agendado: chega.
8. Conferir o canal em Configurações do Android: nome "Lembretes",
   importância alta, som ligado.

---

## 5) Ordem sugerida de correção

1. **P0 — sintomas**: limpar erro ao digitar (2.2), `SafeArea` (2.3),
   flashcard sem `wrap`+`expand`/colunas `tight`/altura definida e
   sem reconstruir a tela ao responder (2.1).
2. **P1 — navegação e Pomodoro**: barra com 5 destinos + rail completo
   (2.5); durações configuráveis com `deadline` e estado fora da tela
   (2.4).
3. **P1 — notificações nativas** com `flet-notifications` (4.3),
   junto com assinatura de release estável e versão/build do APK
   visíveis (1.6).
4. **P2 — valor**: backup JSON, hábitos com streak, sessões de foco +
   estatísticas da semana, SRS nos flashcards (3.1).
5. **Higiene contínua**: `user_version` nas migrações, lock no banco,
   IA fora da thread da UI, testes de interação em tamanho de celular
   e um teste que monte a tela de flashcards em 360×640.

## Fontes

- Documentação oficial de notificações do Flet:
  https://flet.dev/docs/services/notifications/
- `flet-notifications` 1.1.4 no PyPI:
  https://pypi.org/project/flet-notifications/1.1.4/
- `flet-android-notifications` (comunitária, manutenção a partir de
  mar/2027): https://github.com/alex-stoica/flet-android-notifications
- Publicação/build do Flet: https://flet.dev/docs/publish/
- Material 3, navigation bar (3–5 destinos):
  https://m3.material.io/components/navigation-bar/guidelines
- Flutter, erros comuns (tela cinza em release):
  https://docs.flutter.dev/testing/common-errors
