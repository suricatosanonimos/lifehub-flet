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
  `flet-audio==1.1.4` (ver `pyproject.toml`/`requirements.txt`). O Flet muda
  classes e eventos entre versões: confira cada API na documentação da
  1.1.4 ou na instalação local antes de usar — nunca de memória.
- **Estrutura**: entrada em `src/main.py`; módulos por área em `src/app/`;
  testes em `tests/` (`.venv/bin/python -m unittest discover -s tests -v`).
  Mudança de comportamento vem com teste.
- **Dados locais**: SQLite no armazenamento do app; migração preserva dados
  existentes; backup JSON nunca inclui API key.
- **Segredos**: API key de IA só no banco do aparelho. Nada de chave, token
  ou senha em código, teste, documentação ou log.
- **UX**: 5 destinos na barra inferior, rail no horizontal/tablet, SafeArea,
  tema claro/escuro (escuro estilo VS Code Dark+), seletores visuais de
  data/hora, confirmação antes de excluir, feedback ao salvar, textos em
  pt-BR.
- **Workflows**: `.github/workflows/` roda testes em push/PR e build do APK
  na `main` (artefato `lifehub-flet-apk`). Não altere sem necessidade
  explícita.
