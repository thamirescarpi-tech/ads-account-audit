"""
Aba "historico meta": uma linha por alteração registrada no histórico de
atividades da conta (endpoint /act_<id>/activities da Marketing API).

As colunas de avaliação (antes x depois) ficam à direita e são preenchidas
por avaliacao.py.
"""
import hashlib
import json
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import config
import sheets
from meta_api import com_espera, conta as conta_api

CABECALHO_BASE = [
    "chave", "conta_id", "data_hora_utc", "data_hora_local", "data", "tipo_evento", "descricao",
    "objeto_tipo", "objeto_id", "objeto_nome", "valor_anterior", "valor_novo",
    "autor", "aplicativo", "avaliar", "detalhes_json",
]

CAMPOS = [
    "event_time", "event_type", "translated_event_type", "object_id", "object_name",
    "object_type", "extra_data", "actor_name", "application_name",
]


def _texto(v) -> str:
    if v is None:
        return ""
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False)
    return str(v)


def _antes_depois(extra_data: str):
    """O formato do extra_data varia por tipo de evento. Tentamos achar o par
    antigo/novo; se não achar, as colunas ficam vazias e o JSON bruto fica em
    detalhes_json para conferência."""
    try:
        dados = json.loads(extra_data) if extra_data else {}
    except (TypeError, ValueError):
        return "", ""
    if not isinstance(dados, dict):
        return "", ""
    for antigo, novo in (("old_value", "new_value"), ("old", "new"), ("from", "to")):
        if antigo in dados or novo in dados:
            return _texto(dados.get(antigo)), _texto(dados.get(novo))
    return "", ""


def buscar(conta, inicio: date, fim: date) -> list[list]:
    account = conta_api(conta.conta_id)
    info = com_espera(lambda: account.api_get(fields=["timezone_name"]), "fuso da conta")
    fuso = ZoneInfo(info.get("timezone_name") or "America/Sao_Paulo")
    atividades = com_espera(lambda: list(account.get_activities(
        fields=CAMPOS,
        params={"since": str(inicio), "until": str(fim + timedelta(days=1)), "limit": 500},
    )), "histórico de alterações")
    linhas = []
    for a in atividades:
        evento_utc = datetime.strptime(a.get("event_time"), "%Y-%m-%dT%H:%M:%S%z")
        local = evento_utc.astimezone(fuso)
        extra = a.get("extra_data") or ""
        tipo = a.get("event_type") or ""
        objeto_id = str(a.get("object_id") or "")
        base_chave = f"{conta.conta_id}|{a.get('event_time')}|{objeto_id}|{tipo}|{extra}"
        anterior, novo = _antes_depois(extra)
        linhas.append([
            hashlib.sha1(base_chave.encode()).hexdigest()[:16],
            conta.conta_id,
            evento_utc.strftime("%Y-%m-%d %H:%M:%S"),
            local.strftime("%Y-%m-%d %H:%M:%S"),
            local.strftime("%Y-%m-%d"),
            tipo,
            a.get("translated_event_type") or "",
            a.get("object_type") or "",
            objeto_id,
            a.get("object_name") or "",
            anterior,
            novo,
            a.get("actor_name") or "",
            a.get("application_name") or "",
            "não" if tipo in config.EVENTOS_NAO_AVALIADOS_META else "sim",
            extra,
        ])
    return linhas


def coletar(sh, conta, inicio: date, fim: date) -> None:
    from avaliacao import CABECALHO_AVALIACAO  # evita import circular

    ws = sheets.aba(sh, config.ABA_HISTORICO_META, CABECALHO_BASE + CABECALHO_AVALIACAO)
    chaves_existentes = {str(r["chave"]) for r in sheets.ler(ws)}

    novas = [l for l in buscar(conta, inicio, fim) if l[0] not in chaves_existentes]
    novas.sort(key=lambda l: l[2])  # mais antigas primeiro
    sheets.anexar(ws, novas)

    if novas:
        print(f"    {len(novas)} alteração(ões) nova(s) gravada(s) em '{config.ABA_HISTORICO_META}'. "
              f"Mais antiga: {novas[0][4]}.")
    else:
        print("    Nenhuma alteração nova no período.")
