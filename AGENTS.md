# AGENTS.md — Meu Dia (Flet)

Aplicativo pessoal mobile/tablet em Flet (Python), pt-BR, SQLite local,
Android + tablet Huawei MatePad SE, vertical e horizontal. Redondo para
qualquer pessoa baixar e usar, não só para o mantenedor.

## Agente revisor

Para revisar código deste repositório, use o agente personalizado
[`revisor-lifehub`](.github/agents/revisor-lifehub.agent.md): ele relata
erros e onde vai quebrar, legibilidade, desempenho, acessibilidade/UX e
segurança de dados locais — sem corrigir automaticamente.

## Regras do projeto

- **Versões fixadas**: `flet==1.1.4`, `flet-notifications==1.1.4`,
  `flet-audio==1.1.4`, `flet-secure-storage==1.1.4` (ver
  `pyproject.toml`/`requirements.txt`). O Flet muda
  classes e eventos entre versões: confira cada API na documentação da
  1.1.4 ou na instalação local antes de usar — nunca de memória.
- **Estrutura**: entrada em `src/main.py`; módulos por área em `src/app/`;
  testes em `tests/` (`.venv/bin/python -m unittest discover -s tests -v`).
  Mudança de comportamento vem com teste.
- **Dados locais**: SQLite cifrado em repouso (AES-256-GCM,
  `app/cripto.py` + `app/db.py`); chave-mestra no armazenamento seguro
  do Android (reserva: arquivo 0600), opcionalmente embrulhada pelo
  PIN do usuário (`app/seguranca.py`). Migração preserva dados
  existentes com backup temporário e rollback; backup JSON nunca
  inclui API key. `cryptography`/SQLCipher não têm wheel Android —
  não adicionar sem conferir o build.
- **Segredos**: API key de IA cifrada no banco do aparelho. Nada de
  chave, token, PIN ou senha em código, teste, documentação ou log.
- **Permissões**: mínimas e explícitas no `pyproject.toml`
  (justificativa em `docs/play-store/permissoes.md`); sem foreground
  service — segundo plano é o comportamento normal do Android.
- **UX**: 5 destinos na barra inferior, rail no horizontal/tablet, SafeArea,
  tema claro/escuro (paleta "meio-dia", contraste AA), seletores visuais de
  data/hora, confirmação antes de excluir, feedback ao salvar, textos em
  pt-BR.
- **Workflows**: `.github/workflows/` roda testes em push/PR e build do APK
  na `main` (artefato `lifehub-flet-apk`). Não altere sem necessidade
  explícita.
