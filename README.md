<p align="center"><img src="docs/icon.svg" width="128" alt="Ícone do Meu Dia"></p>

# Meu Dia — tarefas, estudos e vida num app só

**Português** · [English](README.en.md)

Aplicativo **gratuito e de código aberto** para organizar o dia: tarefas,
hábitos, agenda, flashcards com revisão espaçada, Pomodoro, notas,
objetivos, finanças pessoais e humor — **offline**, sem cadastro e sem
nuvem. Feito em [Flet](https://flet.dev) (Python), otimizado para
**Android** (celular e tablet, vertical e horizontal), com tema escuro
estilo **VS Code Dark+** e tema claro. Dados salvos em **SQLite local**
no aparelho; a chave de IA (Gemini/GPT/Groq/Grok, opcional) fica só no aparelho e
nunca entra no backup.

> Procurando um **aplicativo de tarefas e hábitos** com **flashcards
> SRS**, **timer Pomodoro**, **agenda**, **finanças pessoais** e
> **registro de humor**, que funcione **offline** e seja **open
> source**? É este. Palavras-chave: aplicativo de tarefas, lista de
> tarefas, hábitos, flashcards, revisão espaçada, Pomodoro, foco,
> agenda, calendário, notas, objetivos, metas, finanças pessoais,
> orçamento, humor, estudo, idiomas, offline, código aberto, Flet,
> Python, Android, tablet.

## Capturas de tela

| Hoje | Estudar | Assistente de IA |
|---|---|---|
| ![Hoje, com clima e semana](docs/screenshots/hoje.jpg) | ![Estudar: flashcards, foco, notas e matérias](docs/screenshots/estudar.jpg) | ![Assistente de IA](docs/screenshots/assistente-ia.jpg) |

| Humor | Configurações |
|---|---|
| ![Calendário de humor](docs/screenshots/humor.jpg) | ![Configurações em sub-telas](docs/screenshots/configuracoes.jpg) |

## Baixar e instalar (APK Android)

1. Abra a aba **Actions** deste repositório → última execução verde de
   **Build APK (Flet)**.
2. Baixe o artefato **`lifehub-flet-apk`** e instale o APK no aparelho
   (pode ser preciso permitir instalação de fontes desconhecidas).
3. Na primeira abertura, uma apresentação curta mostra o app e oferece
   modelos iniciais (matérias, baralho de inglês, hábitos…).

## O que tem dentro

Barra inferior com **5 destinos** no vertical — **Hoje · Tarefas ·
Estudar · Vida · Mais** — e menu lateral no horizontal/tablet.

- **Hoje** — saudação, semana, clima (Open-Meteo, cache offline),
  sequência de estudo, meta de foco, fila de revisão, estatísticas da
  semana, tarefas, hábitos, compromissos e atalhos. Busca global.
- **Tarefas** — listas/projetos, subtarefas, prioridade, prazo,
  matéria, concluir com desfazer, arquivar. Data/hora só por seletor
  visual (roda estilo iPhone + calendário), nunca digitando.
- **Estudar** — flashcards SRS, Pomodoro configurável, notas com
  autosave e Markdown, matérias/idiomas com cor fixa.
- **Vida** — objetivos curto/médio/longo (quanto juntou e quanto
  falta), hábitos com sequência e celebração, finanças (contas,
  receitas, despesas, orçamento), humor, aniversários e vencimentos
  (medicamentos, documentos, garantias) com lembrete.
- **Mais** — agenda dia/semana/mês com importar/exportar ICS,
  assistente de IA (Gemini, GPT, Groq ou Grok com a sua chave; cada provedor guarda a própria chave/modelo e a tela de configuração tem botão **Testar conexão**) e Configurações em
  sub-telas: Aparência, Hoje e clima, Notificações, IA e API, Dados e
  backup, Permissões e Sobre.
- **Lembretes com som** no Android, mesmo com o app fechado.

## Estudos (fase 3)

- **Flashcards** — baralhos por matéria/idioma com os três números do
  Anki (**novos · aprendendo · vencidos**), fila do dia (vencidos +
  teto de novos/dia configurável), cartão grande legível que vira com
  toque, revisão com **4 botões mostrando o intervalo** (De novo
  ~10 min / Difícil / Bom / Fácil, SRS SM-2 simplificado com histórico
  de revisões guardado), progresso da sessão, criar/editar/excluir
  cartão e baralho, **importar colando `frente;verso`** (um por linha,
  duplicatas puladas), gerar por IA para um baralho e baralhos-modelo
  no estado vazio (inglês verbos/frases, espanhol, matemática,
  biologia, português).
- **Foco (Pomodoro) configurável** — presets **15/3 · 25/5 · 50/10 ·
  90/20**, duração livre por **roda horas/minutos** estilo iPhone,
  pausa curta/longa e ciclos até a pausa longa configuráveis,
  associável a **tarefa e matéria**, meta diária com barra, +5 min,
  pular, início automático opcional, histórico de sessões e
  **heatmap de 12 semanas** de dias focados. Ao terminar: **sino +
  vibração** com o app aberto e notificação do sistema com ele fechado.
  **Ruído branco/rosa/marrom em loop local** durante o foco, com
  volume — os sons são gerados em WAV pela biblioteca padrão e tocados
  pela extensão oficial `flet-audio` (mesma versão do Flet); nenhum
  arquivo de áudio vai no APK.
- **Notas / biblioteca** — editor título+corpo com **autosave** ao
  digitar, busca, fixar no topo, tags, matéria, arquivar, templates
  (resumo de aula, erros da prova, lista, plano de estudo, ficha de
  leitura, vocabulário, reunião), **Markdown leve** com barra de
  formatação e alternância **Editar/Visualizar** (`ft.Markdown`),
  contador de palavras e lista em cartões.
- **Matérias e idiomas** — tela da matéria agrupando baralhos (com
  números), notas, tarefas pendentes e sessões/minutos de foco, com
  atalhos revisar/focar/nova nota; templates de **matéria completa**
  (matéria + baralho-modelo + nota-modelo num toque); cor fixa da
  matéria em todo o app.
- **IA sem congelar a tela** — chat com histórico rodando em thread
  (progresso visível, interface livre), gerar flashcards para um
  baralho e **gerar nota-resumo**, ferramentas atualizadas para as
  entidades novas (baralhos, matérias, notas, hábitos, resumo da
  semana; matéria/baralho pelo nome). A chave vai no cabeçalho da
  requisição (nunca na URL), nunca entra no backup e nunca aparece em
  mensagem de erro.
- **Estatísticas da semana** no Hoje e no Vida: tarefas concluídas,
  minutos/sessões de foco, revisões, check-ins de hábitos e barras de
  foco por dia — tudo derivado do histórico real.

## Dados e backup

Esquema SQLite versionado (`PRAGMA user_version`, v3), migração que
preserva os dados existentes. Tabelas para matérias, listas/projetos,
tarefas (subtarefas, prioridade, prazo), hábitos, eventos com
recorrência, objetivos com marcos/revisões, finanças
(contas/transações/orçamento), humor, aniversários, vencimentos,
notas (tags/fixada/matéria/template), baralhos e flashcards com SRS e
histórico de revisões, sessões de foco e configurações (incl. presets
do Pomodoro, teto de cartões novos e preferências de som/ruído).

**Criptografia local**: o banco fica cifrado no aparelho
(AES-256-GCM), com a chave no armazenamento seguro do Android; a API
key da IA é cifrada separadamente. Em Mais → Configurações →
**Privacidade e PIN** dá para ativar um PIN de abertura: com ele, a
chave só abre com o PIN (esqueceu = apagar e recomeçar, sem
recuperação — o app avisa antes). Permissões Android mínimas e
justificadas em [`docs/play-store/permissoes.md`](docs/play-store/permissoes.md).

**Backup JSON** em Mais → Configurações → Dados e backup: exportar e
importar **mesclando** ou **substituindo**. A API key da IA nunca entra
no arquivo de backup (o backup é um arquivo seu, em claro: guarde-o
em lugar seguro).

**IA não conectou?** Em Mais → Configurações → IA e API, escolha o
provedor (Gemini, GPT, Groq ou Grok — cada um guarda a própria chave
e o próprio modelo), cole a chave e toque em **Testar conexão**: o
resultado aparece na hora, dizendo se o problema é chave, modelo,
cota ou rede. Fora do app, `python3 scripts/diagnosticar_ia.py
--provedor gemini` faz o mesmo teste com o código do app, lista os
modelos liberados para a chave e nunca imprime a chave (ela vem de
variável de ambiente ou de prompt oculto).

## Notificações e som — limites reais

No Android instalado, lembretes usam a extensão oficial
`flet-notifications` (mesma versão do Flet, 1.1.4): chegam com som e
vibração mesmo com o app fechado e sobrevivem a reiniciar o aparelho.
Fora do Android (web/desktop), o aviso é dentro do app (SnackBar).
O sino de fim de foco e o ruído de fundo usam `flet-audio` 1.1.4 com
o app aberto; com o app fechado, quem avisa o fim do Pomodoro é a
notificação agendada (som do sistema).

Limites honestos:

- **Notificação e áudio de verdade só se validam no APK instalado**
  (permissão, canal, autoplay e política do Android/Huawei não se
  testam em CI nem no navegador). Checklist no aparelho abaixo.
- Permissão negada = sem aviso do sistema; horário exato exige liberar
  `SCHEDULE_EXACT_ALARM` nas configurações do Android (sem isso o
  aviso pode atrasar minutos); silencioso/Não Perturbe e a economia
  de bateria do aparelho (ex.: Huawei) podem atrasar avisos. Tudo
  explicado na tela de Permissões do app.
- **Clima** depende de rede (Open-Meteo, sem chave e sem permissão de
  localização: vale a cidade escrita). Offline, o Hoje mostra o
  último clima salvo; sem cidade, mostra o convite para configurar.
- **Ruído de fundo** toca com o app aberto/em segundo plano vivo; se o
  Android matar o processo, o ruído para (o timer continua certo pelo
  relógio e o fim avisa por notificação).
- Capturas de tela headless não rodaram no ambiente de desenvolvimento
  da reforma (Chromium bloqueado por política de WebGL); as telas são
  conferidas por construção em 390×844 e 1280×800 nos testes.

## Próxima fase (estruturada, nada disso entrou ainda)

1. **Horário de aulas** — grade semanal por matéria ligada à agenda e
   aos lembretes (o banco já tem matéria/evento recorrente).
2. **Backup criptografado** — senha no arquivo de backup (hoje é JSON
   puro, sem a API key) e **senha local** opcional para abrir o app.
3. **OCR e competições** — fotografar lista/questões e virar
   flashcards/notas; modo competição/quiz cronometrado entre baralhos.
4. **Widgets Android** — fila de revisão e foco do dia na tela inicial
   (exige extensão/template nativo próprio no Flet).
5. **Importação de faturas** — CSV/OFX do banco para as finanças, com
   categorização assistida.
6. **Viagens, encomendas e leitura/filmes** — módulos novos dentro do
   Vida (sem aba nova), reaproveitando vencimentos/objetivos.
7. **Assinatura de release estável** e ícone/splash próprios antes de
   distribuir para outras pessoas (atualizar por cima sem perder o
   banco).

## Rodar no GitHub Codespaces

1. Abra o repositório no GitHub.
2. Clique em **Code → Codespaces → Create codespace on main**.
3. Espere o ambiente preparar (ele cria o `.venv` e instala as
   dependências sozinho).
4. No terminal do Codespace, rode:

   ```bash
   .venv/bin/python main.py
   ```

5. A porta **8550** é encaminhada automaticamente e o navegador abre o app.

## Rodar localmente

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python main.py
```

Depois abra http://localhost:8550 no navegador.

## Build do APK Android

O GitHub Actions gera o APK a cada push na `main` (workflow
`.github/workflows/build-apk.yml`): baixe em **Actions → Build APK (Flet) →
artefato `lifehub-flet-apk`**.

Para gerar na sua máquina (precisa de JDK e Android SDK, que o Flet instala
sozinho na primeira vez):

```bash
.venv/bin/flet build apk
```

O APK sai em `build/apk/`. Checklist de validação no aparelho (o que
CI/navegador não provam): instalar por cima (mesma assinatura, dados
preservados), conceder permissão de notificação, criar lembrete para
daqui a 2 minutos, fechar o app e conferir o aviso com som; repetir
com a tela apagada e após reiniciar; Pomodoro curto com o app fechado
(aviso no horário) e aberto (sino + vibração, sem duplicar); ruído de
fundo tocando e parando ao pausar; girar o aparelho no meio de uma
revisão e de um foco sem perder nada.

## Testes

```bash
.venv/bin/python -m unittest discover -s tests -v
```

145 testes cobrem banco/migração preservando dados, backup
(mesclar/substituir sem API key), SRS, tema Dark+, navegação de 5
destinos, layout do flashcard, notificações (nativa simulada + reserva
SnackBar), a fase 2 inteira (formatação R$/datas, tarefas, agenda com
recorrência, hábitos/streak, objetivos, finanças, humor, vencimentos,
busca, ICS, clima com cache, seletores de roda) e a **fase 3**:
números de baralho e fila com teto de novos, previsão de intervalos
dos 4 botões, importação `frente;verso`, config/presets/máquina de
fases do foco, heatmap/histórico, WAV de sino/ruído gerado e serviço
de áudio, busca/tags/fixar/arquivar notas, templates de nota/matéria,
estatísticas da semana, ferramentas de IA novas (sem vazar a chave),
revisão tocando Virar e respondendo, editor de nota com Markdown e
autosave, e a construção de todas as telas em 390×844 e 1280×800
(com dados e vazias, sem `Row(wrap)` com filho `expand`).

## Estrutura

```
meu-dia/ (repositório lifehub-flet)
├── main.py                        # atalho para rodar da raiz (Codespace/local)
├── pyproject.toml                 # metadados, dependências (flet, notifications, audio) e permissão de alarme exato
├── requirements.txt               # flet[all] + flet-notifications + flet-audio (1.1.4)
├── docs/                          # auditoria e referências de UX da reforma
├── src/
│   ├── main.py                    # entrada: SafeArea, 5 destinos/rail, pilha, onboarding, serviços
│   └── app/
│       ├── db.py                  # SQLite versionado + API por entidade
│       ├── backup.py              # exportar/importar JSON (sem API key)
│       ├── tema.py                # tokens VS Code Dark+ / claro
│       ├── componentes.py         # cartão, cabeçalho, campo, chip, progresso…
│       ├── layout.py              # responsivo, destinos, pilha, estado do app
│       ├── telas.py               # hubs, configurações, onboarding
│       ├── hoje.py                # Hoje rico (semana, streak, foco, clima, estatísticas)
│       ├── tarefas.py             # tarefas completas (listas, subtarefas…)
│       ├── agenda.py              # calendário dia/semana/mês + ICS
│       ├── vida.py                # hábitos, objetivos, finanças, humor,
│       │                          # aniversários, vencimentos
│       ├── flashcards.py          # baralhos, fila do dia, revisão SRS 4 botões, importar, IA
│       ├── foco.py                # Pomodoro configurável, presets, heatmap, histórico
│       ├── audio.py               # sino/ruído gerados em WAV + flet-audio + vibração
│       ├── notas.py               # biblioteca, editor com autosave e Markdown
│       ├── materias.py            # matérias/idiomas e tela da matéria
│       ├── estatisticas.py        # cartão "Sua semana" (Hoje e Vida)
│       ├── assistente.py          # chat IA em thread, gerar flashcards/resumo
│       ├── busca.py               # busca global agrupada
│       ├── seletores.py           # roda de hora/duração iPhone, calendário, chips, stepper
│       ├── clima.py               # Open-Meteo com cache (sem localização)
│       ├── ics.py                 # exportar/importar iCalendar
│       ├── util.py                # moeda/datas pt-BR, ritmo de objetivo
│       ├── views.py               # compatibilidade: delega p/ os módulos acima
│       ├── notificacoes.py        # flet-notifications + reserva SnackBar
│       ├── templates.py           # modelos de baralho, nota, matéria e onboarding
│       ├── ia.py                  # Gemini/GPT/Groq/Grok via API key (cabeçalho, sem vazar)
│       └── tools.py               # ferramentas do app p/ IA
└── tests/                         # banco, IA, layout, fundação, fases 2 e 3
```

## Contribuir

Contribuições são bem-vindas — de quem usa e de quem programa:

- **Achou um erro ou tem uma ideia?** Abra uma *issue* contando o que
  aconteceu (aparelho, Android, o que você esperava).
- **Quer programar?** Faça um fork, rode os testes
  (`.venv/bin/python -m unittest discover -s tests -v`), mantenha o
  padrão do projeto (pt-BR, dados locais, sem segredos no código) e
  abra um *pull request*. Boas primeiras contribuições: testes de
  interação, tradução, acessibilidade, novos modelos de baralho/nota.
- Antes de enviar, confira APIs do Flet na versão fixada (1.1.4) — ele
  muda classes entre versões. O repositório tem um agente revisor em
  [`.github/agents/revisor-lifehub.agent.md`](.github/agents/revisor-lifehub.agent.md)
  que relata erros, legibilidade e desempenho.

## Sobre

Desenvolvido pela **Dev Orbit Tech** · Suricatos Anônimos — de pé,
vigiando a tecnologia pra você. Licença [MIT](LICENSE).

- Instagram: [@suricatos_anonimos](https://www.instagram.com/suricatos_anonimos/)
- GitHub: [suricatosanonimos](https://github.com/suricatosanonimos)
- Linktree: [linktr.ee/suricatosanonimos](https://linktr.ee/suricatosanonimos)
- Portal: [suricatosanonimos.github.io](https://suricatosanonimos.github.io)
- Privacidade: [política do Meu Dia](https://suricatosanonimos.github.io/meu-dia-privacidade.html)

Se o Meu Dia te ajudar, siga o perfil, compartilhe com quem estuda e
conte pra gente o que faltou. 🐾
