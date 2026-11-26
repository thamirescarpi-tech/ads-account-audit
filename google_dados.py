"""
Aba "dados google": uma linha por GRUPO DE ANÚNCIOS (Search/Display etc.) ou
GRUPO DE RECURSOS (Performance Max) por DIA.

acoes_json / valores_json guardam as conversões separadas por ação de
conversão, para o "resultado" poder ser escolhido por cliente
(GOOGLE_ACOES_RESULTADO) sem coletar de novo.
"""
import json
from collections import defaultdict
from datetime import date

import config
import sheets
from google_api import consultar

CABECALHO = [
    "conta_id", "data", "campanha_id", "campanha", "grupo_id", "grupo", "tipo_grupo",
    "impressoes", "cliques", "custo", "conversoes", "valor_conversoes",
    "acoes_json", "valores_json",
]

_METRICAS = "metrics.impressions, metrics.clicks, metrics.cost_micros, metrics.conversions, metrics.conversions_value"


def _metricas(cid: str, recurso: str, de: date, ate: date) -> list[dict]:
    query = f"""
        SELECT campaign.id, campaign.name, {recurso}.id, {recurso}.name, segments.date, {_METRICAS}
        FROM {recurso}
        WHERE segments.date BETWEEN '{de}' AND '{ate}'
    """
    linhas = []
    for r in consultar(cid, query):
        grupo = getattr(r, recurso)
        linhas.append({
            "conta_id": cid, "data": str(r.segments.date), "campanha_id": str(r.campaign.id), "campanha": r.campaign.name,
            "grupo_id": str(grupo.id), "grupo": grupo.name,
            "tipo_grupo": "grupo de anúncios" if recurso == "ad_group" else "grupo de recursos (PMax)",
            "impressoes": r.metrics.impressions, "cliques": r.metrics.clicks,
            "custo": round(r.metrics.cost_micros / 1_000_000, 2),
            "conversoes": round(r.metrics.conversions, 2),
            "valor_conversoes": round(r.metrics.conversions_value, 2),
        })
    return linhas


def _por_acao(cid: str, recurso: str, de: date, ate: date):
    """Conversões quebradas por ação de conversão: {(data, grupo_id): ({acao: qtd}, {acao: valor})}"""
    query = f"""
        SELECT {recurso}.id, segments.date, segments.conversion_action_name,
               metrics.conversions, metrics.conversions_value
        FROM {recurso}
        WHERE segments.date BETWEEN '{de}' AND '{ate}'
    """
    saida = defaultdict(lambda: (defaultdict(float), defaultdict(float)))
    try:
        for r in consultar(cid, query):
            qtd, val = saida[(str(r.segments.date), str(getattr(r, recurso).id))]
            qtd[r.segments.conversion_action_name] += r.metrics.conversions
            val[r.segments.conversion_action_name] += r.metrics.conversions_value
    except Exception as e:  # noqa: BLE001
        print(f"  Aviso: não consegui quebrar conversões por ação em {recurso}: {e}")
    return saida


def buscar(conta, inicio: date, fim: date) -> list[list]:
    cid = conta.conta_id
    linhas = []
    for recurso in ("ad_group", "asset_group"):
        base = _metricas(cid, recurso, inicio, fim)
        acoes = _por_acao(cid, recurso, inicio, fim)
        for l in base:
            qtd, val = acoes.get((l["data"], l["grupo_id"]), ({}, {}))
            l["acoes_json"] = json.dumps({k: round(v, 2) for k, v in qtd.items()}, ensure_ascii=False)
            l["valores_json"] = json.dumps({k: round(v, 2) for k, v in val.items()}, ensure_ascii=False)
            linhas.append([l[c] for c in CABECALHO])
    return linhas


def coletar(sh, conta, inicio: date, fim: date) -> None:
    ws = sheets.aba(sh, config.ABA_DADOS_GOOGLE, CABECALHO)
    ja_gravados = {str(r["data"]) for r in sheets.ler(ws) if str(r["conta_id"]) == conta.conta_id}
    linhas = [l for l in buscar(conta, inicio, fim) if str(l[1]) not in ja_gravados]
    sheets.anexar(ws, linhas)
    print(f"    {len(linhas)} linha(s) gravada(s) em '{config.ABA_DADOS_GOOGLE}'.")

