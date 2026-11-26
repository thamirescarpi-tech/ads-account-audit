"""
Aba "dados meta": uma linha por ANÚNCIO por DIA, de cada conta do cliente.

Guardamos no nível de anúncio porque daí dá para somar para cima (conjunto,
campanha, conta) e avaliar uma mudança em qualquer nível.

acoes_json / valores_json guardam TODAS as ações que o Meta devolveu. Se o
"resultado" do cliente mudar, a avaliação recalcula sem coletar de novo.
"""
import json
import time
from datetime import date, timedelta

import config
import sheets
from meta_api import com_espera, conta as conta_api

CABECALHO = [
    "conta_id", "data", "campanha_id", "campanha", "conjunto_id", "conjunto",
    "anuncio_id", "anuncio", "impressoes", "cliques", "cliques_link", "custo",
    "resultados", "valor_resultados", "acoes_json", "valores_json",
]

CAMPOS_INSIGHTS = [
    "campaign_id", "campaign_name", "adset_id", "adset_name", "ad_id", "ad_name",
    "impressions", "clicks", "inline_link_clicks", "spend", "actions", "action_values",
]


def acoes_resultado(conta) -> list[str]:
    return conta.resultado or config.META_ACOES_RESULTADO


def acoes_valor(conta) -> list[str]:
    return conta.valor or config.META_ACOES_VALOR


def somar_acoes(acoes: dict, tipos: list[str]) -> float:
    return round(sum(float(acoes.get(t, 0) or 0) for t in tipos), 2)


def _lista_para_dict(lista) -> dict:
    return {a.get("action_type"): float(a.get("value", 0) or 0) for a in (lista or [])}


def _periodos(inicio: date, fim: date, dias: int):
    atual = inicio
    while atual <= fim:
        ate = min(atual + timedelta(days=dias - 1), fim)
        yield atual, ate
        atual = ate + timedelta(days=1)


def _buscar_periodo(account, conta, de: date, ate: date, tipos_res, tipos_val) -> list[list]:
    insights = account.get_insights(
        fields=CAMPOS_INSIGHTS,
        params={
            "level": "ad",
            "time_range": {"since": str(de), "until": str(ate)},
            "time_increment": 1,
            "limit": 500,
        },
    )
    linhas = []
    for i in insights:  # a paginação também faz chamadas; por isso o período inteiro fica dentro do com_espera
        acoes = _lista_para_dict(i.get("actions"))
        valores = _lista_para_dict(i.get("action_values"))
        linhas.append([
            conta.conta_id, i.get("date_start"),
            str(i.get("campaign_id")), i.get("campaign_name"),
            str(i.get("adset_id")), i.get("adset_name"),
            str(i.get("ad_id")), i.get("ad_name"),
            int(i.get("impressions", 0) or 0),
            int(i.get("clicks", 0) or 0),
            int(i.get("inline_link_clicks", 0) or 0),
            round(float(i.get("spend", 0) or 0), 2),
            somar_acoes(acoes, tipos_res),
            somar_acoes(valores, tipos_val),
            json.dumps(acoes, ensure_ascii=False),
            json.dumps(valores, ensure_ascii=False),
        ])
    return linhas


def coletar(sh, conta, inicio: date, fim: date) -> None:
    """Coleta em blocos curtos e grava cada bloco assim que chega. Se parar no meio,
    a próxima execução continua de onde parou (dias já gravados são pulados)."""
    ws = sheets.aba(sh, config.ABA_DADOS_META, CABECALHO)
    ja_gravados = {str(r["data"]) for r in sheets.ler(ws) if str(r["conta_id"]) == conta.conta_id}

    account = conta_api(conta.conta_id)
    tipos_res, tipos_val = acoes_resultado(conta), acoes_valor(conta)
    total, primeiro = 0, True
    for de, ate in _periodos(inicio, fim, config.META_DIAS_POR_CONSULTA):
        dias = {str(de + timedelta(d)) for d in range((ate - de).days + 1)}
        if dias <= ja_gravados:
            continue  # bloco inteiro já está na planilha
        if not primeiro:
            time.sleep(config.META_PAUSA_SEGUNDOS)
        primeiro = False
        print(f"    insights {de} a {ate}...")
        linhas = com_espera(lambda: _buscar_periodo(account, conta, de, ate, tipos_res, tipos_val),
                            f"insights de {de} a {ate}")
        linhas = [l for l in linhas if str(l[1]) not in ja_gravados]
        sheets.anexar(ws, linhas)
        ja_gravados |= {str(l[1]) for l in linhas}
        total += len(linhas)
    print(f"    {total} linha(s) gravada(s) em '{config.ABA_DADOS_META}'.")
