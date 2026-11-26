"""
Conexão com a Google Ads API (estrutura pronta; ligar com GOOGLE_ATIVO=true).
Um acesso só (o da MCC em GOOGLE_ADS_LOGIN_CUSTOMER_ID), que enxerga todas as
contas dos clientes. Por cliente muda apenas o ID da conta (customer id).
"""
from google.ads.googleads.client import GoogleAdsClient

import config

_cliente = None


def cliente() -> GoogleAdsClient:
    global _cliente
    if _cliente is None:
        # Desde 09/2026 o acesso à Google Ads API é do projeto do Google Cloud dono do
        # cliente OAuth; o developer token é opcional. Se os GOOGLE_ADS_* não forem
        # cadastrados, usa o mesmo OAuth das planilhas (gerado com --google-ads).
        dados = {
            "client_id": config.segredo("GOOGLE_ADS_CLIENT_ID") or config.segredo("GOOGLE_OAUTH_CLIENT_ID"),
            "client_secret": config.segredo("GOOGLE_ADS_CLIENT_SECRET") or config.segredo("GOOGLE_OAUTH_CLIENT_SECRET"),
            "refresh_token": config.segredo("GOOGLE_ADS_REFRESH_TOKEN") or config.segredo("GOOGLE_OAUTH_REFRESH_TOKEN"),
            "login_customer_id": (config.segredo("GOOGLE_ADS_LOGIN_CUSTOMER_ID") or "").replace("-", "") or None,
            "use_proto_plus": True,
        }
        if config.segredo("GOOGLE_ADS_DEVELOPER_TOKEN"):
            dados["developer_token"] = config.segredo("GOOGLE_ADS_DEVELOPER_TOKEN")
        _cliente = GoogleAdsClient.load_from_dict(dados)
    return _cliente


def consultar(customer_id: str, query: str):
    servico = cliente().get_service("GoogleAdsService")
    for lote in servico.search_stream(customer_id=customer_id, query=query):
        yield from lote.results
