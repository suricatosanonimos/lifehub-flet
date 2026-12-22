# AppGallery (Huawei) — plano de publicação

A mesma build serve: a AppGallery aceita **APK** (não exige `.aab`),
assinado com a nossa chave. Usar o APK de release assinado com a chave de
upload (gerar variante assinada do workflow; o APK debug do GitHub
Releases não é o ideal para loja).

## Requisitos principais

- **Conta de desenvolvedor Huawei** (developer.huawei.com): cadastro
  gratuito, verificação de identidade; para publicar como empresa
  (Dev Orbit Tech) pode pedir documentos da empresa — conta individual
  é mais simples para começar.
- **Ícone:** 216×216 px (a loja redimensiona; enviar também o mestre
  1024×1024 guardado no repo). Capturas: pelo menos 3, formato
  telefone/tablet.
- **Ficha:** nome, descrição, categoria (Produtividade), política de
  privacidade na mesma URL da Play:
  https://suricatosanonimos.github.io/meu-dia-privacidade.html
- **Classificação etária** pelo questionário da própria loja.
- **Sem teste fechado de 12/14 dias** (isso é regra só da Play).
- Revisão da Huawei costuma ser mais rápida; atenção a: app precisa
  funcionar sem serviços Google (o Meu Dia não depende de GMS — clima e
  IA são HTTPS comuns; notificações locais funcionam em EMUI/HarmonyOS,
  conferir permissão de início automático no aparelho).
- **Assinatura:** manter sempre a mesma chave nas atualizações; guardar
  como na Play (segredos + backup offline).

## O que muda em relação à Play

| Item | Play Store | AppGallery |
|---|---|---|
| Formato | `.aab` | APK |
| Custo da conta | US$ 25 | gratuito |
| Teste fechado | 12 testadores/14 dias | não exige |
| Ícone da ficha | 512×512 | 216×216 |
| Assinatura | Play App Signing + upload | nossa chave direta |
| Package name | br.com.suricatosanonimos.meudia | mesmo |

## O que só o Gilderlan faz

Criar/verificar a conta Huawei Developer e enviar o APK assinado com a
ficha (textos reaproveitados de `ficha-da-loja.md`).
