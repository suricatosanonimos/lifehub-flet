# Assinatura Android — jeito certo (Dev Orbit Tech)

Objetivo: nenhum erro de assinatura no Play Console e nenhuma dor de
cabeça se a chave se perder.

## Como funciona (Play App Signing)

Existem duas chaves:

1. **Chave de upload** — nossa. Assina o `.aab` que enviamos.
   Fica guardada como segredo do GitHub Actions; nunca no repositório.
2. **Chave de assinatura do app** — do Google (Play App Signing).
   Assina o APK final que chega ao usuário. O Google guarda; se a nossa
   chave de upload vazar ou se perder, pedimos reset ao suporte do Play
   e geramos outra — o app e os usuários não são afetados.

Ao criar o app no Play Console, aceitar o **Play App Signing** (padrão
para apps novos) e enviar o primeiro `.aab` assinado com a chave de
upload. Nunca desativar nem trocar o package name
(`br.com.suricatosanonimos.meudia`) depois disso.

## Gerar a chave de upload (uma vez, só o Gilderlan)

Num computador com Java (JDK):

```bash
keytool -genkeypair -v -keystore upload-keystore.jks \
  -keyalg RSA -keysize 2048 -validity 10000 -alias upload \
  -dname "CN=Dev Orbit Tech, O=Dev Orbit Tech, C=BR"
```

Guarde o arquivo e as senhas num gerenciador de senhas + backup offline.
Nunca cole senha/chave em chat, issue ou commit.

## Segredos no GitHub Actions

Repositório `lifehub-flet` → Settings → Secrets and variables → Actions:

| Segredo | Valor |
|---|---|
| `KEYSTORE_BASE64` | `base64 -w0 upload-keystore.jks` |
| `KEYSTORE_PASSWORD` | senha da keystore |
| `KEY_ALIAS` | `upload` |
| `KEY_PASSWORD` | senha da chave |

O workflow `.github/workflows/build-aab.yml` restaura a chave só no
runner temporário, assina e apaga junto com o runner. Sem os segredos,
ele para com erro claro antes de buildar.

## Erros comuns e como evitar

- **"Upload key incorreta"**: `.aab` assinado com outra chave — usar
  sempre o workflow (mesma chave dos segredos).
- **Version code repetido**: o workflow usa `--build-number` automático
  pelo número da execução; nunca reutilizar número já enviado.
- **Assinatura debug**: APK de teste do GitHub Releases é debug e não
  serve para a Play; para a loja, só o `.aab` do workflow de release.
- **Perdeu a chave de upload**: Play Console → Configuração → Integridade
  do app → pedir reset da chave de upload ao suporte, gerar nova e
  atualizar os segredos.
