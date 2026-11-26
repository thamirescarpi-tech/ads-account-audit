"""
Conexão com a Marketing API do Meta.
Um token só (o do usuário do sistema do Business Manager), que enxerga todas as
contas de anúncios dos clientes. Por cliente muda apenas o ID da conta.
"""
from facebook_business.adobjects.adaccount import AdAccount
from facebook_business.api import FacebookAdsApi

import config

_api = None


def conta(conta_id: str) -> AdAccount:
    global _api
    if _api is None:
        token = config.segredo("META_ACCESS_TOKEN")
        if not token:
            raise RuntimeError("Secret META_ACCESS_TOKEN não encontrado.")
        _api = FacebookAdsApi.init(
            app_id=config.segredo("META_APP_ID"),
            app_secret=config.segredo("META_APP_SECRET"),
            access_token=token,
            crash_log=False,
        )
    return AdAccount(f"act_{conta_id}", api=_api)


# ---------------------------------------------------------------------------
# Limite de chamadas do Meta: espera e tenta de novo
# ---------------------------------------------------------------------------
import time

from facebook_business.exceptions import FacebookRequestError

# códigos de limite de uso / sobrecarga temporária
_CODIGOS_LIMITE = {1, 2, 4, 17, 32, 341, 613, 80000, 80003, 80004, 80014}
ESPERAS_SEGUNDOS = [60, 120, 300, 600, 900]   # ~33 min no total antes de desistir


def _e_limite(e: FacebookRequestError) -> bool:
    try:
        return bool(e.api_transient_error()) or e.api_error_code() in _CODIGOS_LIMITE
    except Exception:
        return False


def com_espera(funcao, descricao: str = "chamada"):
    """Executa `funcao()`; se o Meta responder que o limite foi atingido, espera e repete."""
    for tentativa, espera in enumerate([0] + ESPERAS_SEGUNDOS):
        if espera:
            print(f"      Limite do Meta atingido; aguardando {espera // 60} min "
                  f"(tentativa {tentativa + 1} de {len(ESPERAS_SEGUNDOS) + 1})...")
            time.sleep(espera)
        try:
            return funcao()
        except FacebookRequestError as e:
            if not _e_limite(e) or tentativa == len(ESPERAS_SEGUNDOS):
                raise
    raise RuntimeError(f"Não foi possível concluir {descricao}.")
