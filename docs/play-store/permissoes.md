# Permissões Android — Meu Dia (mínimas, justificadas)

Declaradas em `pyproject.toml` (`[tool.flet.android.permission]`).
São **cinco** permissões, todas ligadas a um recurso visível. Qualquer
outra que uma extensão tente acrescentar é removida explicitamente
com `= false` no mesmo arquivo (localização, câmera, microfone,
contatos, armazenamento amplo, sobreposição de tela e isenção de
otimização de bateria).

| Permissão | Para quê | Se negar |
|---|---|---|
| `INTERNET` | Clima do dia (Open-Meteo, cidade digitada — sem GPS) e assistente de IA com a chave do próprio usuário (Gemini/GPT). Nenhum dado do banco é enviado; não há servidor nosso. | Clima e IA param; o resto funciona 100% offline. |
| `POST_NOTIFICATIONS` | Lembretes com som mesmo com o app fechado (Android 13+ pede ao usuário). | Lembretes só aparecem dentro do app. |
| `VIBRATE` | Vibrar junto com o lembrete, se o usuário deixar ligado em Configurações → Notificações. | Só som/visual. |
| `RECEIVE_BOOT_COMPLETED` | Reagendar os lembretes depois de reiniciar o aparelho. | Lembretes voltam só ao abrir o app. |
| `SCHEDULE_EXACT_ALARM` | Lembrete no horário cravado (fim do Pomodoro, hora da prova). É concessão especial: o usuário libera nas configurações do Android. Declaramos `SCHEDULE_EXACT_ALARM` (não `USE_EXACT_ALARM`, reservado a despertador/calendário pela política da Play). | O Android pode atrasar o aviso alguns minutos (modo inexato). |

## O que deliberadamente NÃO pedimos

- **Localização**: o clima usa a cidade digitada pelo usuário.
- **Armazenamento/media**: backup exporta/importa pelo seletor de
  arquivos do sistema (SAF), sem permissão; o banco cifrado fica na
  pasta privada do app.
- **Câmera/microfone/contatos**: o app não usa.
- **Foreground service**: não há serviço permanente. Sair/voltar
  deixa o app em segundo plano com estado e tela preservados
  (comportamento normal do Android); se o sistema matar o processo,
  a reabertura restaura a última tela e os dados já gravados
  cifrados. Lembretes futuros são alarmes do sistema
  (flet-notifications), não processo nosso rodando.
- **Ignorar otimização de bateria**: não pedimos isenção. Em
  aparelhos agressivos (ex.: Huawei/EMUI), o usuário pode liberar
  manualmente se um lembrete atrasar — explicado na tela
  Configurações → Permissões dentro do app.

## Dados e criptografia (resumo p/ Data safety)

- Banco local **cifrado** (AES-256-GCM), chave no armazenamento
  seguro do Android (Keystore) via `flet-secure-storage`; com PIN
  ativado, a chave só abre com o PIN.
- API key de IA cifrada separadamente, nunca sai do aparelho e
  nunca entra no backup exportado.
- Sem conta, sem analytics, sem anúncios, sem coleta.
