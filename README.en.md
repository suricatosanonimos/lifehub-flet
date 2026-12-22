<p align="center"><img src="docs/icon.svg" width="128" alt="Meu Dia icon"></p>

# Meu Dia — tasks, studying and life in one app

[Português](README.md) · **English**

A **free, open-source** app to organize your day: tasks, habits,
calendar, spaced-repetition flashcards, Pomodoro timer, notes, goals,
personal finance and mood tracking — **offline-first**, no account, no
cloud. Built with [Flet](https://flet.dev) (Python), optimized for
**Android** phones and tablets (portrait and landscape), with a
**VS Code Dark+**-style dark theme and a light theme. Data lives in a
local **SQLite** database on the device; the optional AI key
(Gemini/GPT/Groq/Grok) stays on the device and never enters backups.

> Looking for a **task manager and habit tracker** with **SRS
> flashcards**, a **Pomodoro timer**, **calendar**, **personal
> finance** and **mood tracking** that works **offline** and is
> **open source**? This is it. Keywords: task manager, to-do list,
> habit tracker, flashcards, spaced repetition, SRS, Pomodoro, focus
> timer, calendar, notes, goals, personal finance, budget, mood
> tracker, studying, languages, offline-first, open source, Flet,
> Python, Android, tablet.

## Screenshots

| Today | Study | AI assistant |
|---|---|---|
| ![Today, with weather and week](docs/screenshots/hoje.jpg) | ![Study: flashcards, focus, notes, subjects](docs/screenshots/estudar.jpg) | ![AI assistant](docs/screenshots/assistente-ia.jpg) |

| Mood | Settings |
|---|---|
| ![Mood calendar](docs/screenshots/humor.jpg) | ![Settings sub-screens](docs/screenshots/configuracoes.jpg) |

## Download and install (Android APK)

1. Open this repository's **Actions** tab → latest green
   **Build APK (Flet)** run.
2. Download the **`lifehub-flet-apk`** artifact and install the APK
   (you may need to allow installs from unknown sources).
3. On first launch, a short tour introduces the app and offers starter
   templates (subjects, an English deck, habits…).

## What's inside

Five bottom destinations in portrait — **Hoje (Today) · Tarefas
(Tasks) · Estudar (Study) · Vida (Life) · Mais (More)** — and a side
rail in landscape/on tablets. The interface is in Brazilian Portuguese.

- **Today** — greeting, week strip, weather (Open-Meteo, offline
  cache), study streak, focus goal, review queue, weekly stats,
  tasks, habits, appointments and shortcuts. Global search.
- **Tasks** — lists/projects, subtasks, priority, due dates, subject,
  undo, archive. Date/time only via visual pickers (iPhone-style
  wheel + calendar), never typed.
- **Study** — SRS flashcards (4 grade buttons with intervals, deck
  import, AI generation), configurable Pomodoro (presets + free
  duration, white/pink/brown noise, bell), notes with autosave and
  Markdown, subjects/languages with fixed colors.
- **Life** — short/medium/long-term goals (saved vs. remaining),
  habits with streaks and celebration, personal finance (accounts,
  income, expenses, budget), mood calendar, birthdays and expirations
  (medication, documents, warranties) with reminders.
- **More** — day/week/month calendar with ICS import/export, AI
  assistant (Gemini, GPT, Groq or Grok with your own key; per-provider key/model and a **Test connection** button in settings), and Settings in
  sub-screens: Appearance, Today & weather, Notifications, AI & API,
  Data & backup, Permissions, About.
- **Sound reminders** on Android, even with the app closed.
- **JSON backup** export/import (merge or replace), never including
  the AI key.

## Run it (Codespaces or local)

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python main.py   # http://localhost:8550
```

In GitHub Codespaces the environment is prepared automatically; just
run `.venv/bin/python main.py` and port 8550 opens the app.

Build the APK with `.venv/bin/flet build apk` (output in `build/apk/`),
or grab it from Actions as above.

## Tests

```bash
.venv/bin/python -m unittest discover -s tests -v
```

145 tests cover the database/migrations, backup safety, SRS,
notifications, finance, habits, goals, mood, calendar/ICS, weather
cache, AI tools (without leaking the key), contrast, and building
every screen at phone and tablet sizes.

## Contributing

Contributions are welcome — from users and developers:

- **Found a bug or have an idea?** Open an issue describing what
  happened (device, Android version, what you expected).
- **Want to code?** Fork, run the tests, keep the project conventions
  (pt-BR UI, local data, no secrets in code) and open a pull request.
  Good first contributions: interaction tests, translations,
  accessibility, new deck/note templates.
- Check Flet APIs against the pinned version (1.1.4) — classes change
  between versions. The repo ships a reviewer agent at
  [`.github/agents/revisor-lifehub.agent.md`](.github/agents/revisor-lifehub.agent.md)
  that reports bugs, readability and performance issues.

## About

Made by **Suricatos Anônimos** — standing guard over technology for you.

- Instagram: [@suricatos_anonimos](https://www.instagram.com/suricatos_anonimos/)
- GitHub: [suricatosanonimos](https://github.com/suricatosanonimos)
- Portal: [suricatosanonimos.github.io](https://suricatosanonimos.github.io)

If Meu Dia helps you, follow us, share it with someone who studies,
and tell us what's missing. 🐾
