# Meu Dia na Google Play — preparação

Estado: tudo que não depende da conta de desenvolvedor está pronto aqui.
Falta só o que é do Gilderlan (lista no fim).

## Arquivos desta pasta

- `ficha-da-loja.md` — nome, descrições pt-BR/en, categoria, tags.
- `formularios-play-console.md` — respostas prontas: Data safety,
  classificação de conteúdo, público-alvo, anúncios, acesso p/ revisores.
- `convite-testadores.md` — texto de convite (Suricatos/WhatsApp) para os
  12 testadores do teste fechado de 14 dias.
- `privacidade.html` — política de privacidade (publicada também no portal:
  https://suricatosanonimos.github.io/meu-dia-privacidade.html — é essa a
  URL para colar na ficha).
- `icone-512.png` — ícone da ficha (512×512); `icone-1024.png` é o
  mestre, `icone-appgallery-216.png`/`icone-192/144/96.png` são os
  derivados AppGallery/Huawei. Vetor em `src/assets/icon.svg`.
- `permissoes.md` — permissões Android mínimas e justificadas.
- `grafico-destaque-1024x500.png` — gráfico de destaque (1024×500).
- Capturas: usar as de `docs/screenshots/` (1200×1920, dentro do padrão
  da Play: 320–3840 px, proporção até 2:1). Mínimo 2; temos 5.

## Build .aab assinado

Workflow novo: `.github/workflows/build-aab.yml` (manual, em
Actions → "Build AAB (Google Play)" → Run workflow). Ele roda os testes,
restaura a chave de upload dos segredos, gera o `.aab` assinado com
`flet build aab` e publica como artefato `meu-dia-aab` para baixar e
enviar ao Play Console.

- **Package name estável:** `br.com.suricatosanonimos.meudia`
  (fixado no workflow com `--bundle-id`; nunca mudar depois de publicar).
- **Target API:** a Play exige Android 16 (API 36) para apps novos desde
  ago/2026. O template Flutter atual do Flet 1.1.4 mira a API recente;
  confira o `targetSdk` no log da primeira execução do workflow — se
  vier abaixo de 36, atualizar o Flet/template antes de enviar.
- **Versão:** `version` do `pyproject.toml` (0.7.0) + `--build-number`
  automático pelo número da execução.

### Chave de upload (só o Gilderlan faz, uma vez)

A chave de upload assina o app; com o Play App Signing, o Google guarda a
chave final e esta é só a de envio (dá para resetar pelo suporte se
perder, mas guarde bem mesmo assim). Nunca commitar a chave nem colar
senha em chat.

1. Num computador com Java (JDK), gerar a chave (troque as senhas):
   `keytool -genkeypair -v -keystore upload-keystore.jks -keyalg RSA -keysize 2048 -validity 10000 -alias upload`
2. Converter para base64:
   - Linux/macOS: `base64 -w0 upload-keystore.jks`
   - Windows (PowerShell): `[Convert]::ToBase64String([IO.File]::ReadAllBytes("upload-keystore.jks"))`
3. No GitHub: repositório `lifehub-flet` → Settings → Secrets and
   variables → Actions → New repository secret, criar os 4 segredos:
   - `KEYSTORE_BASE64` — o texto base64 do passo 2
   - `KEYSTORE_PASSWORD` — senha da keystore
   - `KEY_ALIAS` — `upload`
   - `KEY_PASSWORD` — senha da chave
4. Guardar o arquivo `upload-keystore.jks` e as senhas num gerenciador de
   senhas/backup fora do repositório.
5. Rodar o workflow "Build AAB (Google Play)" e baixar o artefato.

## O que só o Gilderlan pode fazer

1. Criar a conta de desenvolvedor no Play Console (US$ 25, uma vez),
   com verificação de identidade (documento) e do aparelho Android
   pelo app do Play Console.
2. Gerar a chave de upload e colar os 4 segredos acima no GitHub.
3. Criar o app no Play Console, subir o `.aab` no **teste fechado**,
   preencher ficha/formulários com os textos desta pasta.
4. Recrutar 12+ testadores (convite pronto em `convite-testadores.md`),
   manter 14 dias seguidos e pedir acesso à produção.
