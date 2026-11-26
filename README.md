# Auditoria de contas de anúncios

> Projeto de portfólio. É a versão pública de uma ferramenta usada em produção
> para auditar contas de clientes. Nenhum dado de cliente está incluído, e as
> credenciais vêm de variáveis de ambiente/GitHub Secrets.

**Stack:** Python · Meta Marketing API · Google Ads API · Google Sheets API · GitHub Actions

Registra **todas as alterações feitas nas contas de anúncios** de cada cliente e
compara cada uma com os **resultados antes e depois**, em janelas de 3, 7 e 14 dias.
Não altera nada nas contas: só lê.

Hoje coleta **Meta Ads**. O **Google Ads** já está estruturado e fica desligado
até `GOOGLE_ATIVO=true`.

## Como usar no dia a dia

No GitHub, vá em **Actions → Auditar cliente → Run workflow** e preencha:

| Campo | O que colocar |
|---|---|
| **cliente** | Nome do cliente. **Mesmo nome = mesma planilha. Nome novo = planilha nova.** Maiúsculas, acentos e espaços extras não importam ("Loja Ágil" = "loja agil"). |
| **conta_meta** | ID da conta de anúncios (com ou sem `act_`). Vazio = usa as contas já cadastradas desse cliente. |
| **conta_google** | ID da conta Google Ads (com ou sem traços). |
| **modo** | `carga` (desde a data inicial) · `atualizar` (só ontem + histórico recente) · `avaliar` (só recalcula antes x depois) |
| **inicio** | Data inicial `AAAA-MM-DD` no modo carga. Vazio = 1º de janeiro. |
| **resultado_meta** | O que é resultado para esse cliente (action_type, separados por vírgula). Fica salvo no cliente. |
| **valor_meta** | action_type de valor, para ROAS (opcional). |
| **resultado_google** | Ações de conversão do Google que contam como resultado (opcional). |

Regras:
- Cliente com mais de uma conta (ex.: migrou de conta): rode de novo com o **mesmo nome** e a conta nova. As duas vão para a mesma planilha, separadas pela coluna `conta_id`.
- Uma conta só pode pertencer a um cliente. Se você digitar uma conta que já é de outro cliente, a execução para com aviso, sem criar planilha.
- Todo cliente cadastrado entra na **Auditoria diária** (9h de Brasília). Para tirar um cliente da rotina, mude `ativo` para `não` na planilha de controle.

## As planilhas

**Planilha de controle** ("Auditoria de conta – controle"), criada sozinha na primeira execução. É o documento com **todos os clientes e o ID de cada planilha**:
- aba `clientes`: uma linha por cliente com o ID e o link da planilha dele, contas Meta e Google, se está ativo e a última execução. É atualizada sozinha a cada execução; não precisa editar.
- aba `contas`: uma linha por conta (é onde o código lê). Para tirar uma conta da rotina diária, mude `ativo` para `não` aqui.

O único ID que você cadastra no GitHub é o da planilha de controle (`PLANILHA_CONTROLE_ID`). Os IDs das planilhas dos clientes ficam registrados nela.

**Uma planilha por cliente** ("Auditoria de conta – Nome do cliente"), com as abas:

| Aba | O que tem |
|---|---|
| `dados meta` | Uma linha por anúncio por dia: custo, impressões, cliques, resultados e todas as ações em JSON |
| `historico meta` | Uma linha por alteração + colunas de avaliação antes x depois |
| `dados google` | Uma linha por grupo de anúncios / grupo de recursos por dia |
| `historico google` | Uma linha por alteração + colunas de avaliação |

### Colunas de avaliação (no histórico)

- `nivel`: onde a mudança foi feita (anúncio, conjunto/grupo, campanha, conta). A comparação usa os dados desse objeto.
- `mudancas_proximas`: quantas outras alterações houve na mesma campanha perto da data (raio = maior janela). Quanto maior, menos dá para atribuir o efeito a uma mudança só.
- Para cada janela N (3, 7, 14): custo, resultados, custo por resultado (`cpr`), CTR e ROAS **antes** e **depois**, variação % e `veredito`.
- O **dia da mudança fica de fora**. Antes = N dias anteriores; depois = N dias seguintes.
- Vereditos: `melhorou`, `piorou`, `estável` (variação menor que `LIMIAR_VEREDITO`), `começou a veicular`, `parou de veicular`, `sem resultados`, `aguardando (Xd)` quando a janela ainda não fechou. `(amostra baixa)` quando alguma janela tem menos resultados que `MIN_RESULTADOS`.
- Com `valor_meta` preenchido, o veredito usa **ROAS**; senão, **custo por resultado**.
- Eventos que não são decisão de gestão (cobrança, aprovação de anúncio, saída de aprendizado etc.) ficam com `avaliar = não`.

Para trocar o resultado de um cliente: rode **Auditar cliente** com o mesmo nome, modo `avaliar` e o novo `resultado_meta`. Não precisa coletar de novo. Os `action_type` disponíveis aparecem na coluna `acoes_json` da aba `dados meta`.

## Configuração (uma vez)

O passo a passo completo, com cada tela, está em **[PASSO_A_PASSO.md](PASSO_A_PASSO.md)**. Resumo:

### 1. Acesso ao Google Sheets: OAuth da sua conta (recomendado)

Service account não tem espaço próprio no Drive e não consegue criar planilhas no "Meu Drive". Por isso, para criar uma planilha por cliente automaticamente, o código usa a **sua** conta Google:

1. No Google Cloud Console, ative a **Google Sheets API** e a **Google Drive API**.
2. Em **APIs e serviços → Credenciais**, crie um **ID do cliente OAuth** do tipo **Aplicativo da Web**, com o URI de redirecionamento `https://developers.google.com/oauthplayground`.
3. Na **Tela de permissão OAuth**, deixe o app como **Em produção**. Em modo "Teste", o Google faz o refresh token expirar em 7 dias.
4. Gere o refresh token pelo navegador no **OAuth Playground** do Google, com um cliente OAuth do tipo **Aplicativo da Web** (passo 2 do PASSO_A_PASSO.md). Nada precisa ser instalado.
5. Cadastre os três Secrets: `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`, `GOOGLE_OAUTH_REFRESH_TOKEN`.

O acesso pedido é `drive.file`: o código só enxerga as planilhas que ele mesmo criou, não o resto do seu Drive.

*Alternativa:* service account + uma pasta dentro de um **Drive compartilhado** (Google Workspace). Cadastre o Secret `GOOGLE_SHEETS_CREDENTIALS_JSON` e as Variables `PASTA_DRIVE_ID` e `COMPARTILHAR_COM` (seu e-mail).

### 2. Token do Meta (um só, do Business Manager)

Todas as contas dos clientes ficam no mesmo gerenciador, então o token é único:

1. No Business Manager, crie (ou use) um **usuário do sistema** e atribua a ele **as contas de anúncios de todos os clientes**.
2. Gere o token desse usuário com `ads_read`. Se a API recusar a leitura do histórico de atividades só com essa permissão, gere de novo incluindo `ads_management`.
3. Cadastre os Secrets `META_ACCESS_TOKEN`, `META_APP_ID` e `META_APP_SECRET`.

**Cliente novo:** atribua a conta de anúncios dele ao mesmo usuário do sistema. O token continua o mesmo; no workflow você só informa o ID da conta.

### 3. Google Ads (quando ligar)

Desde setembro de 2026 o acesso à Google Ads API é do **projeto do Google Cloud** dono do cliente OAuth; o developer token deixou de ser necessário. No mesmo projeto: ative a Google Ads API, peça acesso **Explorer** na página da API, gere o token de novo no OAuth Playground incluindo o escopo `https://www.googleapis.com/auth/adwords` (logado com o usuário da MCC) e cadastre `GOOGLE_ADS_LOGIN_CUSTOMER_ID` (ID da MCC) e a Variable `GOOGLE_ATIVO=true`.

**Cliente novo:** a conta dele precisa estar vinculada à MCC; no workflow você só informa o ID em **conta_google**.

### Variables opcionais (Settings → Secrets and variables → Actions → Variables)

`META_ACOES_RESULTADO` (padrão `lead`), `META_ACOES_VALOR`, `GOOGLE_ACOES_RESULTADO`, `JANELAS_DIAS` (`3,7,14`), `LIMIAR_VEREDITO` (`0.10`), `MIN_RESULTADOS` (`5`), `META_ATIVO`, `GOOGLE_ATIVO`.
Os valores de resultado aqui são o **padrão**; o que você preencher por cliente no workflow tem prioridade.

### Rodar no computador

Copie `.env.example` para `.env`, preencha e use:
`python main.py cliente --cliente "Loja X" --meta 1234567890 --inicio 2026-01-01` ou `python main.py todos`.

## Limites conhecidos

- **Histórico do Meta**: a documentação diz que o endpoint de atividades devolve uma semana por padrão e não informa até quando guarda. A carga pede desde a data escolhida; o log mostra a alteração mais antiga que voltou. Por isso a rotina diária precisa ficar ligada.
- **Formato do `extra_data` do Meta** varia por tipo de evento. Quando o código não identifica o par antigo/novo, `valor_anterior` e `valor_novo` ficam vazios e o conteúdo bruto fica em `detalhes_json`.
- **Histórico do Google** (`change_event`): só os últimos 30 dias, até 10.000 linhas por consulta, sem alterações do Google Ads Editor nem em nível de critério (palavras-chave, públicos).
- **Conversões atrasadas**: cada dia é gravado uma vez. Conversões atribuídas depois a esse dia não são atualizadas.
- **Objeto "não localizado"**: mudanças em objetos que nunca veicularam ficam sem avaliação.
- A comparação antes x depois mostra **associação, não causa**: sazonalidade e outras mudanças simultâneas (veja `mudancas_proximas`) também afetam o resultado.
- Os logs das execuções mostram nomes de clientes e links das planilhas. Mantenha o repositório **privado**.
