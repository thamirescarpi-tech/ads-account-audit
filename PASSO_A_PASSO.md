# Passo a passo: gerar todos os acessos

Ordem: **1. Google Cloud → 2. Token Google (no seu computador) → 3. Meta → 4. GitHub → 5. Primeiro teste.**
O Google Ads fica para depois (parte 6).

Os nomes de botões podem variar um pouco, porque Google e Meta mudam as telas com frequência.

---

## 1. Google Cloud: projeto novo

Use a conta Google que vai ser **dona das planilhas**.

1. Acesse **console.cloud.google.com**.
2. No seletor de projeto (topo da tela) → **Novo projeto** → nome `auditoria-de-conta` → **Criar**. Confira se o projeto novo está selecionado no topo.
3. **APIs e serviços → Biblioteca**: procure e clique em **Ativar** em:
   - **Google Sheets API**
   - **Google Drive API**
4. **APIs e serviços → Tela de permissão OAuth** (abre o *Google Auth Platform*) → **Começar**:
   - Nome do app: `Auditoria de conta`; e-mail de suporte: o seu.
   - Público: **Externo** (se for Gmail comum. **Interno** só aparece para Google Workspace e também serve).
   - E-mail de contato: o seu → aceitar a política → **Criar**.
5. **Acesso a dados → Adicionar ou remover escopos**: adicione **só** `https://www.googleapis.com/auth/drive.file` → **Atualizar** → **Salvar**.
   Não adicione `.../auth/spreadsheets`: ele é um escopo **sensível** e faz o Google exigir página inicial, política de privacidade e termos para publicar. O `drive.file` é **não sensível** e basta, porque o código só mexe nas planilhas que ele mesmo cria.
6. **Público → Publicar app → Confirmar**. O status precisa ficar **Em produção**.
   Em "Teste" o token expira a cada 7 dias. Se o Google ainda pedir página inicial, política de privacidade e termos, veja a seção "Se o Google pedir links para publicar" no fim deste arquivo.
7. O cliente OAuth é criado no passo 2.1 (tipo **Aplicativo da Web**).

## 2. Gerar o token do Google (pelo navegador, sem instalar nada)

Usa o **OAuth Playground**, uma página do próprio Google.

### 2.1 Cliente OAuth do tipo Web
1. No Google Cloud: **Google Auth Platform → Clientes → Criar cliente**.
2. Tipo: **Aplicativo da Web**; nome: `oauth-playground`.
3. Em **URIs de redirecionamento autorizados → Adicionar URI**, cole exatamente:
   `https://developers.google.com/oauthplayground`
4. **Criar** → copie o **ID do cliente** e a **Chave secreta** (ou baixe o JSON) na hora.
   (Se você já tinha criado um cliente do tipo "App para computador", ele não será usado. Pode excluir.)

### 2.2 Gerar o token
1. Abra **developers.google.com/oauthplayground**.
2. Clique na **engrenagem** (canto superior direito, "OAuth 2.0 configuration"):
   - Marque **Use your own OAuth credentials**.
   - Cole o **OAuth Client ID** e o **OAuth Client secret** do passo 2.1.
   - Confira **Access type: Offline**. Feche a janela.
3. Na coluna da esquerda (**Step 1**), na caixa **Input your own scopes**, cole:
   `https://www.googleapis.com/auth/drive.file`
   → **Authorize APIs**.
4. Entre com a conta dona das planilhas. Na tela "O Google não verificou este app": **Avançado → Acessar (não seguro)** → marque a permissão → **Continuar**.
5. Você volta ao Playground no **Step 2**. Clique em **Exchange authorization code for tokens**.
6. Copie o valor de **Refresh token**.

Os três Secrets do GitHub (passo 4) serão:
- `GOOGLE_OAUTH_CLIENT_ID` = ID do cliente **Web** do passo 2.1
- `GOOGLE_OAUTH_CLIENT_SECRET` = chave secreta desse mesmo cliente
- `GOOGLE_OAUTH_REFRESH_TOKEN` = o refresh token do passo 2.2

O token só funciona junto com o ID e a chave do **mesmo** cliente que o gerou.

*Alternativa:* quem preferir pode usar o script `gerar_token_google.py` no próprio computador (exige Python e um cliente do tipo "App para computador").

## 3. Meta: app e token do Business Manager

### 3.1 App (se ainda não tiver um no mesmo Business Manager)
1. **developers.facebook.com → Meus apps → Criar app**.
2. Escolha o caso de uso de **anúncios / Marketing API** (ou "Outro" → tipo **Empresa**) e vincule ao **seu Business Manager**.
3. No app: **Configurações do app → Básico** → copie o **ID do app** e a **Chave secreta do app** (botão **Mostrar**).

### 3.2 Usuário do sistema e token
Em **business.facebook.com/settings** (Configurações do negócio):
1. **Usuários → Usuários do sistema → Adicionar** → nome `auditoria` → função **Administrador** (ou Funcionário).
2. Com o usuário selecionado → **Atribuir ativos**:
   - **Apps**: o app do passo 3.1, com controle total / **Desenvolver app**.
   - **Contas de anúncios**: as contas dos clientes, com pelo menos **Visualizar desempenho**.
3. **Gerar novo token**:
   - App: o do passo 3.1.
   - Expiração: **Nunca**.
   - Permissões: **ads_read**. Se depois a auditoria der erro de permissão só no histórico de alterações, gere outro incluindo **ads_management**.
   - **Copie o token na hora**: ele não aparece de novo.
4. Para conferir: cole o token em **developers.facebook.com/tools/debug/accesstoken** → deve mostrar "Nunca expira" e os escopos.

**Cliente novo no futuro:** só atribua a conta de anúncios dele a esse mesmo usuário do sistema (passo 3.2.2). O token não muda.

## 4. GitHub: repositório e Secrets

1. **github.com → New repository** → nome `auditoria-de-conta` → **Private** → Create.
2. **Add file → Upload files** → arraste **todo o conteúdo** da pasta descompactada.
   - A pasta `.github` é oculta. No Mac, aperte **Cmd + Shift + .** no Finder para ela aparecer. No Windows: **Exibir → Itens ocultos**.
   - Confira depois se existe `.github/workflows/` no repositório. Sem ela, nada roda.
3. **Settings → Secrets and variables → Actions → New repository secret**. Cadastre:

   | Nome | Valor |
   |---|---|
   | `GOOGLE_OAUTH_CLIENT_ID` | do passo 2 |
   | `GOOGLE_OAUTH_CLIENT_SECRET` | do passo 2 |
   | `GOOGLE_OAUTH_REFRESH_TOKEN` | do passo 2 |
   | `META_ACCESS_TOKEN` | do passo 3.2 |
   | `META_APP_ID` | do passo 3.1 |
   | `META_APP_SECRET` | do passo 3.1 |

4. (Opcional) aba **Variables**: `META_ACOES_RESULTADO` com o resultado padrão (ex.: `lead`).

## 5. Primeiro teste

1. Aba **Actions** → se pedir, clique em **I understand my workflows, go ahead and enable them**.
2. **Auditar cliente → Run workflow**:
   - cliente: nome do cliente; conta_meta: ID da conta (só números); modo: `carga`; inicio: algo recente para testar rápido, ex. `2026-10-01`.
3. Abra a execução e veja o log. Ele mostra o link da **planilha de controle** e da **planilha do cliente** (as duas ficam no seu Google Drive).
4. Recomendado: copie o ID da planilha de controle (o trecho da URL entre `/d/` e `/edit`) e cadastre como Secret `PLANILHA_CONTROLE_ID`.
5. Depois rode de novo para esse cliente com `inicio` vazio (pega desde 1º de janeiro).

## 6. Google Ads (quando for ligar)

Desde **setembro de 2026** o acesso à Google Ads API pertence ao **projeto do Google Cloud** (o dono do cliente OAuth). O developer token da MCC deixou de ser necessário.

1. No mesmo projeto: **APIs e serviços → Biblioteca → Google Ads API → Ativar**.
2. Na página **Google Ads API** do projeto (Visão geral), solicite o nível de acesso. **Explorer** permite usar contas reais com até 2.880 operações/dia, normalmente com aprovação automática. **Basic** exige verificação da marca do projeto.
3. Em **Acesso a dados**, adicione o escopo `https://www.googleapis.com/auth/adwords`.
4. Gere o token de novo no OAuth Playground (passo 2.2), agora colando os **dois** escopos separados por espaço:
   `https://www.googleapis.com/auth/drive.file https://www.googleapis.com/auth/adwords`
   Entre com o usuário que tem acesso à **MCC** e atualize o Secret `GOOGLE_OAUTH_REFRESH_TOKEN` com o novo valor.
5. Cadastre o Secret `GOOGLE_ADS_LOGIN_CUSTOMER_ID` (ID da MCC, sem traços) e a Variable `GOOGLE_ATIVO` = `true`.
6. Rode **Auditar cliente** informando a **conta_google** do cliente.

Para o Google Ads, o mesmo token do passo 4 serve. Os Secrets `GOOGLE_ADS_CLIENT_ID`, `GOOGLE_ADS_CLIENT_SECRET`, `GOOGLE_ADS_REFRESH_TOKEN` e `GOOGLE_ADS_DEVELOPER_TOKEN` só são necessários se você quiser usar outro projeto para o Google Ads.

## Se der erro

| Mensagem no log | O que fazer |
|---|---|
| `invalid_grant` (Google) | Token expirou, foi revogado, ou o ID/chave cadastrados não são do mesmo cliente que gerou o token. Confira se o app está **Em produção** e gere de novo (passo 2). |
| `insufficient` / `403` ao criar planilha | Faltou marcar a permissão no passo 2.2.4. Gere de novo. |
| `(#100)` ou `(#200)` / permissão no Meta | A conta de anúncios não foi atribuída ao usuário do sistema (passo 3.2.2), ou falta `ads_management` para o histórico. |
| `CLOUD_PROJECT_NOT_APPROVED_FOR_PRODUCTION` (Google Ads) | O projeto só tem acesso de teste. Peça **Explorer** (parte 6, item 2). |
| `USER_PERMISSION_DENIED` (Google Ads) | Falta o `GOOGLE_ADS_LOGIN_CUSTOMER_ID` ou a conta não está sob a MCC. |

## Se o Google pedir links para publicar

1. Em **Acesso a dados**, confira se ficou **apenas** `.../auth/drive.file`. Remova `.../auth/spreadsheets` se ele estiver lá, salve e tente publicar de novo.
2. Se ainda pedir, preencha em **Branding** com páginas públicas simples, por exemplo do site da sua marca ou uma página gratuita no Google Sites, contendo:
   - **Página inicial:** o que é a ferramenta (uso interno para auditoria de contas de anúncio).
   - **Política de privacidade:** que dados acessa (planilhas criadas pela própria ferramenta no seu Drive e dados de desempenho das contas de anúncio), que não compartilha com terceiros e um e-mail de contato.
   - **Termos de serviço:** uso interno, sem garantia, contato.
