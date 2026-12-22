# LifeHub em Flet (Python)

Projeto de aplicativo mobile feito com [Flet](https://flet.dev) em Python,
inspirado no LifeHub. Por enquanto é só a estrutura do projeto e a página
inicial — as funcionalidades vêm depois.

## Rodar no GitHub Codespaces

1. Abra o repositório no GitHub.
2. Clique em **Code → Codespaces → Create codespace on main**.
3. Espere o ambiente preparar (ele cria o `.venv` e instala o Flet sozinho).
4. No terminal do Codespace, rode:

   ```bash
   .venv/bin/python main.py
   ```

5. A porta **8550** é encaminhada automaticamente e o navegador abre a
   página inicial do app.

## Rodar localmente

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python main.py
```

Depois abra http://localhost:8550 no navegador.

## Estrutura

```
lifehub-flet/
├── main.py                        # página inicial do app
├── requirements.txt               # dependências (Flet)
├── .devcontainer/
│   └── devcontainer.json          # ambiente do Codespaces (venv + porta 8550)
├── .gitignore
└── README.md
```
