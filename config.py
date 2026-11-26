"""
Configurações gerais lidas das variáveis de ambiente (GitHub Secrets/Variables ou .env).
O que é de cada CLIENTE (nome, contas) vem dos campos do workflow e fica
registrado na planilha de controle — não aqui.
"""
import os

from dotenv import load_dotenv

load_dotenv()


def _bool(nome: str, padrao: bool) -> bool:
    valor = os.environ.get(nome)
    if valor is None or valor.strip() == "":
        return padrao
    return valor.strip().lower() in ("1", "true", "sim", "yes", "on")


def _lista(nome: str, padrao: str = "") -> list[str]:
    valor = os.environ.get(nome) or padrao
    return [v.strip() for v in valor.split(",") if v.strip()]


def segredo(nome: str) -> str | None:
    """Lê um Secret (no GitHub, ele chega como variável de ambiente)."""
    valor = os.environ.get(nome)
    return valor.strip() if valor and valor.strip() else None


# ---- Plataformas ligadas --------------------------------------------------
META_ATIVO = _bool("META_ATIVO", True)
GOOGLE_ATIVO = _bool("GOOGLE_ATIVO", False)  # estrutura pronta, desligada por enquanto

# ---- Planilhas ------------------------------------------------------------
TITULO_CONTROLE = os.environ.get("TITULO_PLANILHA_CONTROLE") or "Auditoria de conta – controle"
PREFIXO_PLANILHA_CLIENTE = os.environ.get("PREFIXO_PLANILHA_CLIENTE") or "Auditoria de conta – "
PASTA_DRIVE_ID = os.environ.get("PASTA_DRIVE_ID") or None          # opcional
COMPARTILHAR_COM = _lista("COMPARTILHAR_COM")                       # e-mails que recebem acesso de editor

ABA_HISTORICO_META = "historico meta"
ABA_DADOS_META = "dados meta"
ABA_HISTORICO_GOOGLE = "historico google"
ABA_DADOS_GOOGLE = "dados google"

# ---- O que conta como "resultado" (padrão; pode ser trocado por cliente) ---
META_ACOES_RESULTADO = _lista("META_ACOES_RESULTADO", "lead")
META_ACOES_VALOR = _lista("META_ACOES_VALOR", "")
GOOGLE_ACOES_RESULTADO = _lista("GOOGLE_ACOES_RESULTADO", "")

# ---- Avaliação antes x depois --------------------------------------------
JANELAS = [int(j) for j in _lista("JANELAS_DIAS", "3,7,14")]
LIMIAR_VEREDITO = float(os.environ.get("LIMIAR_VEREDITO") or "0.10")
MIN_RESULTADOS = float(os.environ.get("MIN_RESULTADOS") or "5")

# ---- Coleta --------------------------------------------------------------
DIAS_RELEITURA_HISTORICO = int(os.environ.get("DIAS_RELEITURA_HISTORICO") or "7")
# Meta: tamanho de cada consulta de insights (dias) e pausa entre consultas (segundos).
# Blocos menores e pausas evitam o "Application request limit reached".
META_DIAS_POR_CONSULTA = int(os.environ.get("META_DIAS_POR_CONSULTA") or "7")
META_PAUSA_SEGUNDOS = int(os.environ.get("META_PAUSA_SEGUNDOS") or "10")

EVENTOS_NAO_AVALIADOS_META = set(_lista(
    "EVENTOS_NAO_AVALIADOS_META",
    ",".join([
        "ad_account_billing_charge", "ad_account_billing_charge_failed",
        "ad_account_billing_chargeback", "ad_account_billing_chargeback_reversal",
        "ad_account_billing_decline", "ad_account_billing_refund", "billing_event",
        "add_funding_source", "remove_funding_source",
        "funding_event_initiated", "funding_event_successful",
        "ad_review_approved", "ad_review_declined", "first_delivery_event",
        "campaign_ended", "lifetime_budget_spent",
        "account_spending_limit_reached", "campaign_spending_limit_reached",
        "update_ad_set_learning_stage_status", "di_ad_set_learning_stage_exit",
        "ad_account_add_user_to_role", "ad_account_remove_user_from_role",
    ]),
))
