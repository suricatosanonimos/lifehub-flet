# LifeHub em Flet (Python)

Aplicativo mobile feito com [Flet](https://flet.dev) em Python, inspirado no
LifeHub, **otimizado para Android** — celular e tablet (ex.: MatePad SE de
~10,4"): layout responsivo que aproveita a largura do tablet e alvos de
toque grandes. Tudo em português, dados salvos em **SQLite local** no
aparelho (pasta privada do app, via `FLET_APP_STORAGE_DATA`).

## Funcionalidades

- **Início** — resumo do dia: tarefas pendentes e próximos compromissos.
- **Tarefas** — criar, marcar como feita e excluir.
- **Notas** — criar, abrir/editar e excluir.
- **Flashcards** — revisão de prova: cartões de pergunta/resposta, virar o
  cartão e marcar acertei/errei (contadores salvos).
- **Calendário** — mês atual, compromissos por dia (criar, listar, excluir).
- **Pomodoro** — timer de foco (25 min + 5 min de pausa) associável a
  qualquer tarefa; o tempo focado é somado à tarefa no SQLite.
- **IA (chat + MCP)** — assistente com Gemini ou GPT usando a sua API key
  (guardada só no aparelho, nas Configurações da aba IA). O chat tira
  dúvidas, gera flashcards a partir de um texto e usa as ferramentas do
  app (criar/consultar tarefas, notas, flashcards e eventos) via
  chamadas de ferramenta no estilo MCP — o registro de ferramentas em
  `src/app/tools.py` está pronto para virar um servidor MCP completo.

## Rodar no GitHub Codespaces

1. Abra o repositório no GitHub.
2. Clique em **Code → Codespaces → Create codespace on main**.
3. Espere o ambiente preparar (ele cria o `.venv` e instala o Flet sozinho).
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

O APK sai em `build/apk/`.

## Testes

A suíte valida o banco SQLite (tarefas, notas, flashcards, calendário,
Pomodoro/tempo focado, configurações) e as ferramentas MCP/chat de IA
sem chamar API real. Roda no GitHub Actions em todo push e pull request
(workflow `Testes`) — PR só deve ser aceito com os testes verdes.

Rodar localmente:

```bash
.venv/bin/python -m unittest discover -s tests -v
```

## Estrutura

```
lifehub-flet/
├── main.py                        # atalho para rodar da raiz (Codespace/local)
├── pyproject.toml                 # metadados e config do flet build (nome: LifeHub)
├── requirements.txt               # dependências (Flet)
├── src/
│   ├── main.py                    # entrada do app + navegação (abas)
│   └── app/
│       ├── db.py                  # SQLite local (tarefas, notas, flashcards, eventos, config)
│       ├── ia.py                  # Gemini/GPT via API key + chat com ferramentas
│       ├── tools.py               # ferramentas do app p/ IA (estrutura MCP)
│       └── views.py               # telas: Início, Tarefas, Notas, Flashcards,
│                                  #        Calendário e Pomodoro
├── tests/test_db.py               # testes do banco
├── .github/workflows/build-apk.yml
├── .devcontainer/devcontainer.json
└── README.md
```
