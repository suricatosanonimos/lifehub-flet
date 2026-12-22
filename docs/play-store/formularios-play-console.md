# Formulários do Play Console — respostas prontas

## Data safety (segurança dos dados)

- O app coleta ou compartilha dados do usuário? **Não coleta.**
  Tudo fica em banco local **cifrado** (AES-256-GCM, chave no
  armazenamento seguro do Android, PIN opcional) no aparelho; não há
  conta nem servidor nosso. Permissões mínimas justificadas em
  `permissoes.md` (5, sem localização/câmera/armazenamento).
- Dados criptografados em trânsito? Não se aplica (sem coleta); em
  repouso, sim (acima). As únicas
  conexões são iniciadas pelo usuário: clima (Open-Meteo, envia o nome da
  cidade configurada) e assistente de IA opcional (envia o texto da
  conversa ao provedor escolhido, com a chave do próprio usuário).
- Usuário pode pedir exclusão? Sim: apagar dentro do app ou desinstalar
  apaga tudo; backup é arquivo gerado pelo usuário.
- Práticas: nenhum dado vendido/compartilhado para publicidade.

> Se o formulário insistir em declarar as conexões opcionais: declarar
> "mensagens/texto inserido pelo usuário" compartilhado com o provedor de
> IA **somente quando o usuário ativa o recurso**, e localização
> aproximada/cidade para o clima, sem coleta pelo desenvolvedor.

## Classificação de conteúdo (questionário IARC)

- Categoria: utilitário/produtividade. Violência, sexo, linguagem,
  drogas, apostas: **não** para tudo. Conteúdo gerado por usuário
  compartilhado: **não**. Compras no app: **não**.
- Resultado esperado: **Livre / Everyone**.

## Público-alvo e conteúdo

- Faixa etária alvo: **18 anos ou mais** (evita regras de app infantil;
  o app não é dirigido a crianças).
- Anúncios: **não contém anúncios**.
- App de notícias / governo / finanças reguladas: **não** (finanças são
  controle pessoal local, sem movimentar dinheiro).

## Acesso ao app para revisores

- Todas as funções estão disponíveis sem login. Não há conta, senha nem
  paywall. O assistente de IA é opcional e pede a chave do próprio
  usuário; sem chave, o restante do app funciona normalmente.
- Instruções ao revisor: abrir o app, concluir ou pular a apresentação
  inicial e usar as abas Hoje, Tarefas, Estudar, Vida e Mais.

## Permissões (para justificar se perguntarem)

- Notificações + alarme exato: lembretes de tarefas/compromissos e fim
  do Pomodoro no horário escolhido pelo usuário.
- Internet: clima (Open-Meteo) e IA opcional com chave do usuário.
- Sem localização GPS, câmera, microfone, contatos ou arquivos alheios.
