# LifeHub Flet — referências de UI/UX para a reforma

> Relatório prático, não genérico. Cada padrão diz **o que copiar**, **como adaptar ao
> Flet (com a limitação real)** e **prioridade** (P0 = fazer na reforma, P1 = logo depois,
> P2 = só se sobrar fôlego). Nenhum código do app foi alterado para produzir este documento.
>
> Contexto: app Flet (Python, `flet==1.1.4`) de produtividade/estudos em pt-BR, SQLite local,
> celular e tablet Android (MatePad SE ~10,4"), vertical e horizontal. Estado lido em
> 22/12/2026 de `src/main.py`, `src/app/{tema,layout,views,db,notificacoes}.py` e `README.md`.

## 1. Diagnóstico do estado atual (o que a reforma precisa corrigir)

| # | Fato atual | Problema de UX | Referência que resolve |
|---|---|---|---|
| 1 | **8 abas** na barra inferior: Início, Tarefas, Objetivos, Notas, Flashcards, Calendário, Pomodoro, IA (`src/main.py: ABAS`) | Material 3 recomenda **3–5 destinos** na barra inferior; com 8, rótulos apertam/colidem no celular e o polegar não memoriza posição | TickTick (módulos ligáveis), M3 |
| 2 | Rail lateral já existe (`layout.usar_rail`: ≥840dp ou deitado ≥700dp), mas repete as mesmas 8 abas com `label_type=ALL` | Rail é para 3–7 destinos; no tablet deitado sobra largura que deveria virar **lista + detalhe**, não só conteúdo centralizado até 1100dp | Things 3 no iPad (sidebar + lista), Notion |
| 3 | Tema escuro azul-marinho/verde-petróleo (`#0B1220`, primária `#2DD4BF`) | Não é o dark pedido (VS Code Dark+ neutro); verde-petróleo + âmbar competem com cores de matéria/prioridade | VS Code Dark+ (§4) |
| 4 | Flashcards: lista única, pergunta/resposta, acertei/errei com contadores. Sem baralho, sem matéria, sem data de revisão | Sem fila do dia, o usuário revisa o que já sabe e esquece o resto; contador acerto/erro não agenda nada | Anki (baralhos + SRS), Quizlet (conjuntos/pastas) |
| 5 | Pomodoro fixo 25+5 associável a tarefa | Sem presets, sem pausa longa, sem meta diária, sem histórico visível | TickTick/Focus To-Do, Forest |
| 6 | Objetivos só com prazo curto/médio/longo e checkbox | Sem progresso numérico, sem valor-alvo (finanças), sem anel/barra — concluir é binário | Things (anel de projeto), Duolingo (barra sempre andando) |
| 7 | Lembrete digitado como texto `14:30` / `22/12 14:30` (`notificacoes.parse_lembrete`) | Digitar hora em teclado numérico é lento e erra; sem roda, sem atalhos "amanhã 9h" | iPhone (roda), Things (When/deadline separados) |
| 8 | Notificação só dentro do app aberto (SnackBar, verificador a cada 30s), sem som/vibração | Pomodoro que termina sem som não avisa quem está olhando o caderno | Forest/Focus To-Do (alarme), Duolingo (feedback sonoro) |
| 9 | Já existem bons componentes: `cartao`, `cabecalho`, `estado_vazio`, `notificar` (SnackBar flutuante), confirmação de exclusão | Não reescrever do zero: a reforma é **re-tematizar e recompor** esses componentes | — |

**Regra de ouro da reforma:** copiar o *comportamento*, não a *pele*. Nada de mascote,
corações, ligas ou árvore que morre — o LifeHub é ferramenta pessoal de estudo, não rede social.

---

## 2. As 10 decisões (resumo executivo)

1. **Barra inferior com 5 destinos:** Hoje · Estudar · Foco · Notas · Mais. Objetivos,
   Calendário, Finanças e IA moram dentro de Hoje/Mais (ver §3). **P0**
2. **Rail lateral no tablet deitado** com os mesmos 5 + lista/detalhe em duas colunas
   (notas, baralhos, tarefas). **P0** (rail) / **P1** (duas colunas)
3. **Tema dark VS Code Dark+** como padrão do modo escuro: fundo `#1E1E1E`, superfície
   `#252526`, texto `#D4D4D4`, acento `#007ACC` — com ajustes de contraste (§4). **P0**
4. **Um acento só por tela.** Cor extra só com significado fixo: matéria, prioridade,
   acerto/erro, streak. Se tudo é colorido, nada é importante (lição do Things 3). **P0**
5. **Flashcards viram baralhos por matéria/idioma** com fila "revisar hoje: N" e 4 botões
   (De novo / Difícil / Bom / Fácil) mostrando o próximo intervalo. SRS simples tipo SM-2,
   não FSRS no começo. **P0**
6. **Pomodoro configurável por presets** (25/5, 50/10, 90/20, personalizado na roda),
   pausa longa a cada 4, meta diária e histórico da semana. **P0**
7. **Time picker em roda estilo iPhone** com dois `CupertinoPicker` (hora/minuto) em
   bottom sheet, + chips de atalho (Hoje 19h, Amanhã 9h, Sábado 10h). **P0**
8. **Templates de um toque** para nota, baralho, objetivo e semana de estudos — estado
   vazio nunca é beco sem saída (lição do Notion). **P1**
9. **Progresso sempre visível:** anel no objetivo, barra na meta de foco, streak de dias
   estudados no Hoje — sem punição (sem hearts, sem perder tudo). **P1**
10. **Som + vibração** no fim do Pomodoro e no lembrete, com interruptor e escolha de
    som; notificação com app fechado é fase separada (extensão nativa). **P0** (dentro do
    app) / **P2** (app fechado)

---

## 3. Arquitetura de navegação proposta

### 3.1 Barra inferior enxuta (celular e tablet em pé)

```text
┌──────────────────────────────────────────────┐
│  Hoje        Estudar      Foco    Notas  Mais │   ← 5 destinos, ícone + rótulo sempre
└──────────────────────────────────────────────┘
     │            │           │       │      └─ Objetivos · Finanças · Calendário · IA · Configurações
     │            │           │       └──────── lista de notas (matéria, busca, templates)
     │            │           └──────────────── Pomodoro + histórico + meta do dia
     │            └──────────────────────────── baralhos + fila de revisão + quiz
     └───────────────────────────────────────── resumo do dia: tarefas de hoje, revisões
                                                vencidas, próximo compromisso, streak,
                                                barra da meta de foco, botão + rápido
```

- **O que copiar:** do TickTick, a ideia de módulos que o usuário liga/desliga — aqui
  simplificada: 5 fixos + "Mais" como gaveta de módulos secundários. Do M3: 3–5 destinos,
  rótulo sempre visível, ícone preenchido no ativo e vazado no inativo.
- **Como adaptar ao Flet:** `ft.NavigationBar` com 5 `NavigationBarDestination`
  (`icon` vazado, `selected_icon` preenchido — hoje os dois são o mesmo ícone).
  Badge de contagem no destino Estudar ("12" revisões) e Hoje (tarefas vencidas) via
  `ft.Badge` envolvendo o ícone. "Mais" abre uma tela-lista (não um menu suspenso):
  linhas grandes com ícone, título e subtítulo com número (ex.: "Objetivos — 2 de 5
  concluídos"). Tarefas e Calendário **não somem**: Tarefas vira seção principal do Hoje
  + tela própria acessível pelo card; Calendário entra no Mais e como faixa da semana no Hoje.
- **Prioridade: P0.** É a mudança que mais destrava o resto; sem ela, cada módulo novo
  (finanças!) piora a barra.
- **Critério de pronto:** nenhuma tela a mais de 2 toques da barra; rótulos legíveis em
  360dp de largura; badge some quando a contagem é zero.

### 3.2 Rail lateral (tablet deitado / tela larga)

- **O que copiar:** Things 3 no iPad e Notion: sidebar fixa à esquerda, conteúdo à
  direita; em telas bem largas, **três zonas** (rail → lista → detalhe).
- **Como adaptar ao Flet:** manter `layout.usar_rail` (já correto: ≥840dp ou deitado
  ≥700dp), mas: (a) rail com os mesmos 5 destinos + no rodapé (`trailing`) Configurações
  e o interruptor de tema; (b) `leading` com o botão **+** (criar) — padrão M3 de FAB no
  topo do rail; (c) em Notas/Estudar/Tarefas, quando `largura >= 1000`, mostrar
  `Row[lista (320dp), VerticalDivider, detalhe (expand)]` em vez de trocar de tela.
  Limitação: o Flet não tem navegação com pilha própria aqui — a "tela de detalhe" é
  troca de conteúdo no mesmo `Container`, então o botão voltar do Android precisa ser
  tratado à mão (guardar pilha simples de telas em `estado` e interceptar; se não der,
  botão "← Voltar" visível no topo do detalhe, sempre).
- **Prioridade: P0** (rail enxuto) / **P1** (lista+detalhe).
- **Critério de pronto:** girar o tablet no meio de uma revisão de flashcards não perde
  o cartão atual nem a resposta digitada (estado fora da árvore de controles).

### 3.3 Botão + contextual ("Magic Plus" sem arrastar)

- **O que copiar:** Things 3: o "+" cria **naquele contexto** (na lista de hoje, cria
  para hoje; no projeto, cria no projeto). Arrastar o botão é o truque famoso — não copiar o arrastar.
- **Como adaptar ao Flet:** `page.floating_action_button` muda por aba: Hoje → menu
  rápido (Tarefa / Compromisso / Revisar agora); Estudar → Novo baralho / Novo cartão;
  Notas → Nova nota (com templates); Foco → sem FAB (a ação é o botão grande Iniciar).
  Menu rápido = `ft.BottomSheet` com 3–4 linhas grandes. Limitação: `Draggable`/
  `DragTarget` do Flet existem, mas arrastar FAB sobre lista rolável briga com o scroll
  no Android — custo alto, ganho baixo. Não fazer.
- **Prioridade: P0.**

### 3.4 Busca global

- **O que copiar:** Things (Quick Find: puxar para baixo busca tudo) e Notion (busca
  como porta de entrada). Num app com notas+baralhos+tarefas, achar é metade do uso.
- **Como adaptar ao Flet:** ícone de lupa no topo do Hoje e do Mais abrindo tela de
  busca com `ft.SearchBar`/`TextField` + resultados agrupados (Notas, Cartões, Tarefas,
  Objetivos) consultando o SQLite com `LIKE` — simples e suficiente no volume pessoal.
  Limitação: sem índice de texto completo (FTS5 daria, mas é P2); destacar o termo no
  resultado exige montar `Text` com `spans` — fazer só no título.
- **Prioridade: P1.**

---

## 4. Tema dark estilo VS Code Dark+

### 4.1 Tokens (copiar estes valores, não inventar outros)

| Papel | Hex | Uso no LifeHub |
|---|---|---|
| Fundo do app (editor) | `#1E1E1E` | `scaffold_bgcolor`, fundo das telas |
| Superfície / cartão / sidebar | `#252526` | cartões, barra inferior, rail, bottom sheets |
| Superfície elevada / hover | `#2D2D30` | cartão pressionado, item selecionado da lista |
| Campo de entrada | `#3C3C3C` | `TextField` preenchido, chips inativos |
| Borda | `#3E3E42` (forte) / `#2D2D2D` (suave) | contorno de cartão no lugar de sombra |
| Texto principal | `#D4D4D4` | títulos e corpo (contraste ~11:1 sobre `#1E1E1E`) |
| Texto secundário | `#9D9D9D` | subtítulo, metadados (o `#808080` "oficial" dá ~4,2:1 — só para texto grande; para 13–14px usar `#9D9D9D`) |
| Acento / seleção / foco | `#007ACC` | botão principal, aba ativa, anel de progresso, checkbox |
| Acento sobre fundo (texto/link) | `#3794FF` | link e texto azul pequeno (`#007ACC` como texto dá ~3,7:1 — insuficiente) |
| Seleção suave | `#264F78` | fundo do item selecionado, chip ativo |
| Sucesso / acerto | `#4EC9B0` (teal Dark+) ou `#89D185` | "Bom/Fácil", tarefa concluída, meta batida |
| Erro / atraso | `#F48771` | vencido, "De novo", excluir |
| Aviso / streak | `#DCDCAA` / `#CE9178` | streak, prioridade média, pausa do Pomodoro |
| Cores de matéria (sintaxe Dark+) | `#569CD6` azul, `#C586C0` roxo, `#4EC9B0` teal, `#CE9178` laranja, `#DCDCAA` amarelo, `#9CDCFE` ciano | uma cor por matéria/idioma, sempre a mesma em todo o app |

### 4.2 Como adaptar ao Flet

- Mapear para `ft.ColorScheme` em `tema.construir_tema(escuro=True)`:
  `surface=#1E1E1E`, `surface_container=#252526`, `surface_container_high=#2D2D30`,
  `on_surface=#D4D4D4`, `on_surface_variant=#9D9D9D`, `primary=#007ACC`,
  `on_primary=#FFFFFF` (branco sobre `#007ACC` ≈ 4,5:1, passa), `primary_container=#264F78`,
  `outline=#3E3E42`, `outline_variant=#2D2D2D`, `error=#F48771`.
- **Cartão sem sombra:** no Dark+, separação é por borda de 1px + degrau de fundo, não
  elevação. `CardTheme(elevation=0, shape=RoundedRectangleBorder(radius=12))` e borda
  via `Container(border=ft.Border.all(1, "#2D2D2D"))`. Raio 20 (atual) é "fofo demais"
  para a estética VS Code; 10–12 combina com o tema e ganha área útil.
- **Barra inferior/rail** em `#252526` com indicador de seleção `#264F78` (não pílula
  colorida clara) e ícone ativo em `#FFFFFF`/`#3794FF`.
- **Modo claro:** manter um claro correspondente (fundo `#FFFFFF`, superfície `#F3F3F3`,
  texto `#1E1E1E`, acento `#0078D4`) para quem usa de dia — mesma estrutura de tokens,
  só troca a tabela. Não manter o verde-petróleo atual em nenhum dos dois modos, senão
  são dois apps.
- Limitação: o Flet não expõe todos os papéis do M3 em todo controle; onde o tema não
  alcança (ex.: cor do `CupertinoPicker`, fundo do `SnackBar`), passar a cor do token
  explicitamente. Centralizar os hex **numa tabela de constantes** em `tema.py` e
  proibir hex solto em `views.py` (hoje há cores de paleta espalhadas via `paleta.*`).
- **Prioridade: P0.** É o pedido visual central e barato: uma tabela + `ColorScheme`.

### 4.3 Hierarquia visual e cartões (regras fixas)

- **O que copiar:** Things 3 — muito respiro, título grande e calmo, metadado pequeno e
  cinza, **uma** cor de acento; Notion — título da página é o maior texto da tela.
- **Escala tipográfica única:** título da tela 24–28 semibold · título de seção 13
  maiúsculas espaçadas em `#9D9D9D` · título do cartão 16 · corpo 14–15 · metadado 12–13.
  Nada de 26px + selo colorido de 46px em toda tela (cabeçalho atual): selo só no Hoje;
  nas outras telas, título + subtítulo enxutos, ganhando ~60dp de conteúdo.
- **Anatomia do cartão de lista** (tarefa/nota/baralho/objetivo): linha 1 = título (1–2
  linhas, reticências), linha 2 = metadados com ícones pequenos (data, matéria com
  pontinho colorido, progresso), direita = **um** elemento (checkbox, anel, chevron ou
  contagem). Altura mínima de toque 56dp; cartão inteiro clicável (`ink=True`, já existe).
- **Seções com cabeçalho pegajoso visual:** "Hoje", "Amanhã", "Esta semana", "Sem data"
  (Things/TickTick). No Flet, sem sticky header nativo confiável em `Column` rolável:
  cabeçalho de seção simples na lista; se usar `ListView`, idem. Aceitar e não travar nisso.
- **Prioridade: P0** (escala + anatomia), aplicada via componentes existentes.

---

## 5. Padrões por módulo

### 5.1 Hoje (home) — Things "Today" + TickTick "Today" + Duolingo (streak)

- **Copiar:** uma tela que responde "o que faço agora?": (1) saudação + data; (2) faixa
  da semana (7 dias, hoje destacado, pontinho em dia com compromisso/revisão);
  (3) **Continuar estudando**: card grande com "12 cartões vencidos — Inglês" e botão
  Revisar; (4) tarefas de hoje com checkbox; (5) próximo compromisso; (6) meta de foco
  do dia com barra (ex.: 50/90 min); (7) streak discreto (🔥 6 dias — ícone, não emoji,
  no produto final: `ft.Icons.LOCAL_FIRE_DEPARTMENT` em `#CE9178`).
- **Adaptar ao Flet:** tudo são consultas SQLite já existentes ou triviais (vencidos,
  tarefas do dia, próximos eventos, minutos focados hoje). Estado vazio do Hoje não é
  "nada aqui": é "Tudo em dia ✓ — revisar adiantado?" com botão (ver §5.4).
- **Prioridade: P0.** Sem Hoje forte, a barra de 5 não se sustenta.

### 5.2 Tarefas — Things (When × deadline) + TickTick (prioridade, subtarefa)

- **Copiar:** separar **quando vou fazer** (Hoje/Amanhã/Semana/Algum dia) de **prazo**
  (deadline com bandeira); prioridade por bandeira colorida (TickTick/Eisenhower sem a
  matriz inteira); subtarefas como checklist dentro da tarefa; concluir com um toque e
  **desfazer** no SnackBar em vez de diálogo de confirmação.
- **Adaptar ao Flet:** chips de "quando" no formulário (Hoje · Amanhã · Fim de semana ·
  Escolher data…) em vez de campo de texto; `ft.Dismissible` para deslizar: direita =
  concluir (fundo teal), esquerda = adiar para amanhã (fundo `#CE9178`) — excluir fica
  no menu ⋮ com confirmação (deslizar para excluir gera acidente). Limitação:
  `Dismissible` dentro de `Column` rolável funciona, mas cada item precisa de `key`
  estável; reordenar arrastando (`ReorderableListView`) briga com o `Dismissible` —
  escolher **um**: ficar com deslizar, ordenar por prioridade/data automaticamente.
  Matriz de Eisenhower completa: **não** (P2, se um dia) — bandeira de prioridade entrega 80%.
- **Prioridade: P0** (quando/prazo/chips/desfazer), **P1** (subtarefas).

### 5.3 Notas — Notion (templates, propriedades) sem o editor de blocos

- **Copiar:** nota com **propriedades** visíveis (matéria, etiquetas, fixada, atualizada
  em), lista em grade de cartões no tablet e lista no celular, templates que já nascem
  com estrutura, busca dentro das notas, título grande editável no topo da nota aberta.
- **Não copiar:** editor de blocos com `/` — no toque é desajeitado (o próprio Notion
  mobile troca `/` por barra de ferramentas) e no Flet exigiria um editor customizado
  enorme. Em vez disso: **Markdown leve** com barra de formatação sobre o teclado
  (Negrito, Título, Lista, Checkbox, Código) que insere a sintaxe no `TextField`, e
  alternância Editar/Visualizar com `ft.Markdown` (suporta tabelas e código com
  destaque — combina com o tema VS Code).
- **Adaptar ao Flet:** salvar automaticamente ao sair/pausar (sem botão Salvar);
  "fixar no topo" e arquivar em vez de só excluir; contador de palavras discreto.
  Limitação: `ft.Markdown` não é editável — por isso os dois modos; imagens dentro da
  nota ficam para P2 (exige gerenciar arquivos no aparelho).
- **Prioridade: P1** (propriedades/templates/autosave), **P2** (imagens).

### 5.4 Estados vazios e templates — Notion

- **Copiar:** página em branco nunca é beco: oferece templates e um primeiro passo.
  Estado vazio bom tem: ícone calmo, frase do benefício, **um** botão primário e,
  quando fizer sentido, 2–3 templates clicáveis.
- **Templates concretos para entregar prontos (pt-BR):**
  - *Nota:* "Resumo de aula" (O que caiu · Conceitos · Dúvidas · Revisar em),
    "Ficha de leitura", "Erros da prova" (Questão · Por que errei · Regra certa),
    "Vocabulário do dia".
  - *Baralho:* "Inglês — verbos irregulares (20)", "Espanhol — cumprimentos",
    "Matemática — fórmulas", "Biologia — organelas" (semeados, editáveis, apagáveis).
  - *Objetivo:* "Juntar R$ 1.000", "Ler 12 livros no ano", "Estudar 5h/semana".
  - *Semana:* "Semana de provas" (cria tarefas de revisão D-3/D-1 e blocos de foco).
- **Adaptar ao Flet:** evoluir o `estado_vazio` atual para aceitar lista de templates
  (chips/cartões pequenos abaixo do botão). Template = função que insere linhas no
  SQLite e abre o item criado — sem motor de templates genérico.
- **Prioridade: P1** (alto impacto no primeiro uso, custo baixo).

### 5.5 Flashcards: baralhos — Anki + Quizlet

- **Copiar:** unidade é o **baralho** (Anki) / conjunto (Quizlet), agrupado por
  matéria/idioma; cada baralho mostra três números que importam: **novos · aprendendo ·
  vencidos hoje** (Anki usa azul/vermelho/verde — aqui: `#3794FF` / `#F48771` / `#4EC9B0`);
  botão grande **Estudar** no baralho com vencidos; criar cartão rápido sem sair da
  revisão (frente/verso + matéria herdada do baralho); importar colando texto
  `frente;verso` por linha (Quizlet) — é como baralho de verdade nasce.
- **Adaptar ao Flet:** grade de cartões de baralho (2 colunas no tablet via
  `layout.colunas_grade`, 1 no celular) com pontinho da cor da matéria, anel de domínio
  (% de cartões maduros) e os três números. Tela do baralho: lista de cartões com busca,
  editar/excluir, "estudar só os difíceis". Limitação: sem sincronização nem baralhos
  compartilhados (é app pessoal local) — não prometer isso na UI.
- **Prioridade: P0.**

### 5.6 Flashcards: revisão e SRS — Anki (4 botões) + Quizlet (modos)

- **Copiar do Anki:** frente → tocar para virar → **4 botões com o intervalo escrito**
  (De novo `10 min` · Difícil `1 d` · Bom `3 d` · Fácil `7 d`); fila do dia mistura
  vencidos + teto de novos (padrão 10/dia, configurável); fim da fila celebra sem
  exagero: "Fila zerada 🎉 23 cartões em 6 min — amanhã: 14" (ícone, não emoji).
  **Copiar do Quizlet:** modo **Quiz** (múltipla escolha gerada dos versos do próprio
  baralho) e **Escrever** (digitar a resposta) como alternativas à revisão — bons para
  véspera de prova, sem afetar o SRS.
- **Algoritmo:** SM-2 simplificado e legível (intervalo × facilidade, facilidade
  1,3–2,8; De novo volta para 10 min e reduz facilidade). **Não** implementar FSRS agora:
  ele rende com centenas de revisões de histórico e parâmetros otimizados; sem isso, é
  complexidade sem ganho. Guardar histórico de revisões (data, nota) desde já para um
  dia migrar. Explicar na tela de ajuda: "Difícil = lembrei com esforço; se esqueceu, é De novo".
- **Adaptar ao Flet:** cartão grande central (altura ~45% da tela), toque vira com troca
  de conteúdo + leve animação de opacidade/escala via `animate_opacity`/`animate_scale`
  (flip 3D real não há — não fingir); botões de nota em grade 2×2 no celular e linha de
  4 no tablet, altura ≥56dp, cores fixas por botão; barra de progresso da sessão no topo
  (Duolingo); deslizar cartão para os lados como atalho opcional (esquerda De novo,
  direita Bom) via `GestureDetector.on_horizontal_drag_end` — atalho, nunca único caminho.
  Áudio de pronúncia (TTS) fica P2: depende de extensão/serviço externo.
- **Prioridade: P0** (revisão 4 botões + fila), **P1** (Quiz/Escrever).

### 5.7 Pomodoro configurável — TickTick/Focus To-Do + Forest

- **Copiar:** presets nomeados + personalizado; pausa curta/longa e ciclos até a pausa
  longa; **estimativa de pomodoros por tarefa** (Focus To-Do: "3 🍅" vira 3 pontinhos) e
  registro automático do tempo na tarefa (já existe `registrar_foco`); histórico
  dia/semana/mês com total e melhor dia; meta diária de foco com barra; do Forest, só a
  **coleção visual do esforço** — aqui, um jardim/grade de dias focados (heatmap tipo
  GitHub) em vez de árvore que morre ao sair do app (punir sair do app num tablet de
  estudo, onde trocar para o PDF é legítimo, é desenho errado para este usuário).
- **Configuração concreta:** foco 5–120 min, pausa 1–30, pausa longa 10–45, ciclos 2–8,
  início automático da pausa (ligado/desligado), som ao terminar, vibração, manter tela
  acesa. Presets: Clássico 25/5 · Estudo 50/10 · Profundo 90/20 · Revisão 15/3.
- **Adaptar ao Flet:** anel de progresso grande (`ft.ProgressRing` com `stroke_width`
  grosso ou desenho em `ft.Canvas` se quiser traço arredondado — começar com
  `ProgressRing`, trocar só se ficar feio), tempo em fonte grande tabular, tarefa
  associada como chip trocável sem parar o timer, botões Pausar/Encerrar/±5 min.
  Timer deve contar por **relógio** (hora-alvo salva), não por decremento a cada segundo,
  para sobreviver a troca de aba/minimizar; ao voltar, recalcula. Limitação: com o app
  morto pelo Android, nada roda — o fim do ciclo só avisa com app aberto (ver §5.11).
- **Prioridade: P0** (presets/config/anel/meta), **P1** (heatmap/histórico detalhado).

### 5.8 Calendário e roda de hora — iPhone + Things

- **Copiar:** faixa da semana no Hoje; mês com pontinhos por tipo (compromisso azul,
  prova vermelha, revisão teal); tocar no dia lista o dia embaixo (não troca de tela);
  criar compromisso com **roda de hora estilo iPhone** e atalhos.
- **A roda no Flet:** dois `ft.CupertinoPicker` lado a lado (hora 0–23, minuto de 5 em
  5) dentro de `ft.BottomSheet`, com `item_extent=40`, `magnification` leve e faixa de
  seleção `#264F78`; acima, chips "Hoje 19:00 · Amanhã 09:00 · Sábado 10:00 · Sem hora";
  abaixo, botão Confirmar grande. Para duração do Pomodoro, uma roda só de minutos.
  Alternativa pronta: `ft.CupertinoTimerPicker`/`CupertinoDatePicker` — testar primeiro;
  se o visual/idioma não agradar, os dois `CupertinoPicker` dão controle total de cor e
  formato 24h. Manter também entrada digitada como opção secundária (acessibilidade).
  Data: `ft.DatePicker` Material já resolve; não construir calendário de seleção à mão.
- **Prioridade: P0** (roda + chips, aposenta o campo de texto `14:30`), **P1** (pontinhos por tipo).

### 5.9 Objetivos e finanças com progresso — Things (anel) + Duolingo (barra)

- **Copiar:** objetivo com **valor atual / valor-alvo** e unidade (R$, livros, horas,
  kg, páginas), anel de progresso no cartão, marcos (25/50/75/100%), prazo com
  "faltam 23 dias · ritmo necessário: R$ 18/semana"; finanças como objetivo especial:
  saldo, entradas/saídas do mês, meta de guardar com barra — sem virar contabilidade.
- **Adaptar ao Flet:** `ft.ProgressBar`/`ProgressRing` na cor da categoria; registrar
  avanço em 2 toques (botão "+ Registrar" → roda/teclado numérico → salvar) e histórico
  de registros; formatar moeda pt-BR (`R$ 1.234,56`) com `locale` manual simples.
  Limitação: sem gráficos ricos nativos — barras semanais com `Container` de alturas
  proporcionais resolvem; não importar biblioteca de gráfico para isso.
- **Prioridade: P1** (objetivos com número), **P2** (finanças completas; começar pela
  meta de guardar dentro de Objetivos).

### 5.10 Organização por matérias/idiomas — Things (Áreas) + Quizlet (pastas)

- **Copiar:** **Área** como agrupador de vida (Estudos, Idiomas, Finanças, Pessoal) e
  **matéria** dentro dela (Matemática, Inglês, Biologia…), cada matéria com cor fixa da
  paleta Dark+ (§4.1) e ícone. A mesma matéria aparece em tarefa, nota, baralho e
  objetivo — é o fio que costura o app. Idioma é matéria com bandeira/código (EN, ES)
  e baralhos de vocabulário próprios.
- **Adaptar ao Flet:** tabela `materias(id, nome, cor, icone, area)` e `materia_id`
  opcional nas demais tabelas; filtro por matéria como fileira de chips rolável no topo
  de cada lista; tela "Matérias" no Mais para criar/editar cor. Não criar hierarquia
  infinita tipo Notion: **dois níveis e acabou** (Área → Matéria).
- **Prioridade: P0** (é pré-requisito de baralhos e filtros; fazer junto da migração do banco).

### 5.11 Notificações com som — Forest/Focus To-Do + Duolingo

- **Copiar:** fim de Pomodoro com som distinto + vibração; lembrete com som curto;
  acerto/erro no quiz com feedback sonoro opcional e **desligável** (Duolingo acerta no
  feedback, erra em não deixar calar); resumo da manhã opcional ("Hoje: 3 tarefas,
  12 revisões") em vez de lembretes pingando.
- **Adaptar ao Flet, em duas fases honestas:**
  1. **App aberto (P0):** extensão `flet-audio` (mesma versão do Flet, `page.services`)
     tocando arquivos locais curtos (`assets/sons/fim-pomodoro.mp3`, `lembrete.mp3`,
     `acerto.mp3`) + `ft.HapticFeedback().vibrate()`. Configurações: som ligado/desligado,
     vibração, volume, testar som. SnackBar continua como registro visual.
  2. **App fechado (P2):** exige extensão de notificação local nativa
     (`flutter_local_notifications` via extensão Flet) com permissões
     `POST_NOTIFICATIONS`/`SCHEDULE_EXACT_ALARM` e patch de build — já documentado em
     `notificacoes.py`. Não prometer na UI antes de existir; a tela de configurações deve
     dizer "avisos com o app aberto" enquanto for verdade.
- **Prioridade: P0** (fase 1), **P2** (fase 2).

### 5.12 Gamificação leve — Duolingo sem o veneno

- **Copiar:** streak de dias com qualquer estudo (revisão ou foco ≥10 min), XP simples
  (revisão = 2, pomodoro = 10, tarefa = 5) só como número acumulado e nível, meta diária
  ajustável (Leve/Normal/Intenso), celebração curta ao zerar a fila/bater a meta.
- **Não copiar:** corações/energia que bloqueiam estudar, ligas/competição, culpa por
  notificação, baús aleatórios. Num app pessoal, punição só ensina a desinstalar.
  Streak com **proteção**: 1 dia de folga por semana sem quebrar (streak freeze
  automático e gratuito).
- **Adaptar ao Flet:** contadores derivados do histórico (não tabela de XP separada que
  dessincroniza); exibição só no Hoje e no perfil do Mais — nada de barra de XP em toda tela.
- **Prioridade: P1.**

---

## 6. O que NÃO copiar (e por quê)

| Padrão | Origem | Por que não |
|---|---|---|
| Arrastar o "+" para inserir na posição | Things 3 | Briga com scroll no Flet/Android; "+" contextual entrega o benefício |
| Editor de blocos com `/` | Notion | Desajeitado no toque; Markdown + barra de formatação resolve |
| Bases de dados genéricas (tabela/board/galeria) | Notion | Flexibilidade vira página em branco; módulos fixos e bons vencem aqui |
| Árvore que morre ao sair do app | Forest | Trocar para o PDF/livro é estudo legítimo no tablet |
| Corações, ligas, ranking | Duolingo | Bloquear/competir não serve a app pessoal de estudo |
| FSRS já no lançamento | Anki | Sem histórico, não rende; SM-2 simples + guardar histórico |
| Matriz de Eisenhower completa | TickTick | Bandeira de prioridade entrega o essencial com 1 toque |
| 8+ abas / módulos infinitos | TickTick | Barra de 5 + Mais; módulo novo entra no Mais, não na barra |

## 7. Limitações do Flet que moldam o desenho (resumo para quem for codar)

1. **Sem flip 3D, sem sticky header confiável, sem gráfico rico nativo** — desenhar com
   opacidade/escala, cabeçalhos simples e barras de `Container`.
2. **Gestos:** `Dismissible` e `GestureDetector` existem e são bons; reordenar
   arrastando + deslizar na mesma lista, não. Um gesto por lista.
3. **Áudio/vibração** são serviços/extensão (`flet-audio`, `ft.HapticFeedback`), versão
   travada junto do Flet — incluir no `pyproject.toml` e testar no APK, não só no navegador.
4. **Notificação com app fechado não existe** sem extensão nativa + permissões + patch
   de build. Tratar como projeto separado (P2).
5. **Estado fora da árvore:** girar a tela reconstrói layout; sessão de revisão, timer e
   rascunho de nota vivem em objetos de estado + SQLite, nunca só nos controles.
6. **Listas longas:** preferir `ListView` a `Column` rolável quando passar de ~50 itens
   (notas/cartões); paginar a lista de cartões do baralho.
7. **Tema não alcança tudo:** Cupertino pickers, SnackBar e badges pedem cor explícita —
   sempre vinda da tabela de tokens (§4.1).

## 8. Roadmap sugerido da reforma

| Fase | Entrega | Prioridade | Esforço |
|---|---|---|---|
| 1 | Tokens VS Code Dark+ (+ claro correspondente), escala tipográfica, cartão com borda | P0 | P |
| 2 | Barra de 5 + tela Mais + rail enxuto + FAB contextual + badges | P0 | M |
| 3 | Matérias/áreas + migração do banco (baralhos, SRS, histórico de revisões/foco) | P0 | M |
| 4 | Estudar: baralhos, fila do dia, revisão 4 botões, importar `frente;verso` | P0 | G |
| 5 | Hoje novo (semana, continuar estudando, meta de foco, streak) | P0 | M |
| 6 | Pomodoro configurável (presets, roda de minutos, meta, som+vibração) | P0 | M |
| 7 | Roda de hora + chips em tarefas/compromissos; aposentar texto `14:30` | P0 | P |
| 8 | Tarefas: quando × prazo, prioridade, deslizar concluir/adiar, desfazer | P0/P1 | M |
| 9 | Notas: propriedades, templates, autosave, Markdown editar/visualizar | P1 | M |
| 10 | Objetivos com valor-alvo/anel/ritmo; meta de guardar | P1 | M |
| 11 | Quiz/Escrever, busca global, heatmap de foco, XP/streak com proteção | P1 | M |
| 12 | Finanças completas, TTS, imagens em notas, notificação com app fechado | P2 | G |

Ordem importa: tema e navegação primeiro (mudam tudo que vem depois), banco/matérias
antes de baralhos, som junto do Pomodoro (não como retoque final).

## 9. Checklist de aceitação (testar no aparelho, não só no navegador)

- [ ] Celular em pé (360–400dp): 5 abas legíveis, nada cortado, polegar alcança o "+".
- [ ] Tablet em pé (~800dp): barra inferior, grade de 2 colunas, conteúdo sem esticar.
- [ ] Tablet deitado (~1280dp): rail visível, lista+detalhe em Notas/Estudar, sem barra inferior.
- [ ] Girar no meio da revisão e do Pomodoro: nada se perde, timer continua certo.
- [ ] Dark+ conferido ao sol e no escuro: texto secundário legível, acento não vibra.
- [ ] Fim do Pomodoro com tela apagada mas app aberto: som + vibração acontecem.
- [ ] Fila de revisão zerada mostra celebração e previsão de amanhã, não tela vazia.
- [ ] Todo estado vazio tem botão ou template — nenhum beco sem saída.
- [ ] Excluir sempre confirma ou oferece desfazer; deslizar nunca exclui.

## 10. Fontes consultadas

- Things 3 (Today/Upcoming/Anytime/Someday, Magic Plus, áreas/projetos, anel de progresso):
  https://www.macstories.net/reviews/things-3-beauty-and-delight-in-a-task-manager/ ·
  https://apps.apple.com/nl/app/things-3/id904237743?l=en-GB
- TickTick (módulos ligáveis, Pomodoro, Eisenhower, hábitos, listas inteligentes):
  https://help.ticktick.com/articles/7054286604315131904 ·
  https://productivity-apps.com/apps/ticktick
- Notion (templates como onboarding, estado vazio, propriedades, vistas):
  https://www.notion.com/help/create-a-database ·
  https://theproductguys.arthakram.in/teardowns/notion-empty-state-templates
- Anki (SM-2 × FSRS, 4 botões, intervalos): https://faqs.Ankiweb.net/what-spaced-repetition-algorithm.html
- Quizlet (conjuntos, pastas, Learn/Quiz, repetição espaçada):
  https://www.nextlang.co/how-to/quizlet-study-sets-best-practices ·
  https://longtermemory.com/b/does-quizlet-have-spaced-repetition/
- Forest × Focus To-Do (gamificação, estimativa de pomodoros, estatísticas):
  https://productivity-apps.com/apps/compare/focus-to-do-vs-forest ·
  https://clickup.com/learn/topic/productivity/tools/forest/
- Duolingo (streak, XP, progresso visível; e os excessos a evitar):
  https://blakecrosley.com/guides/design/duolingo ·
  https://math.kilowatto.com/en/research/mc-16-duolingo-gamification/
- Flet (controles citados): https://flet.dev/docs/controls/cupertinopicker/ ·
  https://flet.dev/docs/controls/navigationbar/ · https://flet.dev/docs/controls/timepicker/ ·
  https://flet.dev/docs/controls/dismissible/ · https://flet.dev/docs/controls/gesturedetector/ ·
  https://flet.dev/docs/services/audio/
- VS Code Dark+ (tokens e contraste): https://themeandcolor.com/blog/app-dark-mode-colors ·
  https://pub.dev/documentation/workbench_shell/0.40.2/workbench_shell/WorkbenchTheme/WorkbenchTheme.fromVscodeColorMap.html
- Material 3 (3–5 destinos na barra, rail em tela média):
  https://github.com/moni-spa/moni-ui/blob/HEAD/m3-docs/components/navigation-bar/guidelines.md
