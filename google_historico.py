"""
Aba "historico google": alterações da conta lidas do recurso change_event.

Limites da API (documentação oficial do change_event):
- só retorna alterações dos últimos 30 dias, no máximo 30 dias por consulta;
- a consulta exige LIMIT de até 10.000 linhas;
- alterações feitas pelo Google Ads Editor e em nível de critério (palavra-chave,
  público etc.) não aparecem aqui.
Por isso a rotina diária precisa rodar todo dia: o que passar de 30 dias sem
ser gravado na planilha não dá mais para recuperar pela API.
"""
import hashlib
from datetime import date, timedelta

import config
import sheets
from google_api import consultar

CABECALHO_BASE = [
    "chave", "conta_id", "data_hora", "data", "tipo_recurso", "operacao", "campos_alterados",
    "campanha_id", "grupo_id", "recurso", "valor_anterior", "valor_novo",
    "autor", "ferramenta", "avaliar",
]

LIMITE = 10000


def _id(resource_name: str) -> str:
    return resource_name.rsplit("/", 1)[-1] if resource_name else ""


def _valor(recurso, caminho: str) -> str:
    atual = recurso
    for parte in caminho.split("."):
        atual = getattr(atual, parte, None)
        if atual is None:
            return ""
    return getattr(atual, "name", None) or str(atual)


def buscar(conta, inicio: date, fim: date) -> list[list]:
    limite_api = date.today() - timedelta(days=29)
    if inicio < limite_api:
        print(f"  Google: change_event só guarda 30 dias; buscando a partir de {limite_api}.")
        inicio = limite_api

    query = f"""
        SELECT change_event.change_date_time, change_event.change_resource_type,
               change_event.change_resource_name, change_event.resource_change_operation,
               change_event.changed_fields, change_event.old_resource, change_event.new_resource,
               change_event.user_email, change_event.client_type,
               change_event.campaign, change_event.ad_group
        FROM change_event
        WHERE change_event.change_date_time >= '{inicio}'
          AND change_event.change_date_time <= '{fim} 23:59:59'
        ORDER BY change_event.change_date_time ASC
        LIMIT {LIMITE}
    """
    linhas = []
    for r in consultar(conta.conta_id, query):
        ev = r.change_event
        tipo = ev.change_resource_type.name
        campo_recurso = tipo.lower()
        antigo = getattr(ev.old_resource, campo_recurso, None)
        novo = getattr(ev.new_resource, campo_recurso, None)
        campos = list(ev.changed_fields.paths)
        anteriores = "; ".join(f"{c}={_valor(antigo, c)}" for c in campos) if antigo is not None else ""
        novos = "; ".join(f"{c}={_valor(novo, c)}" for c in campos) if novo is not None else ""
        chave = hashlib.sha1(f"{conta.conta_id}|{ev.change_date_time}|{ev.change_resource_name}|{','.join(campos)}".encode()).hexdigest()[:16]
        linhas.append([
            chave, conta.conta_id, ev.change_date_time, ev.change_date_time[:10], tipo,
            ev.resource_change_operation.name, ", ".join(campos),
            _id(ev.campaign), _id(ev.ad_group), ev.change_resource_name,
            anteriores, novos, ev.user_email, ev.client_type.name, "sim",
        ])
    if len(linhas) == LIMITE:
        print(f"  Aviso: atingiu o limite de {LIMITE} alterações; rode de novo com período menor.")
    return linhas


def coletar(sh, conta, inicio: date, fim: date) -> None:
    from avaliacao import CABECALHO_AVALIACAO

    ws = sheets.aba(sh, config.ABA_HISTORICO_GOOGLE, CABECALHO_BASE + CABECALHO_AVALIACAO)
    existentes = {str(r["chave"]) for r in sheets.ler(ws)}
    novas = [l for l in buscar(conta, inicio, fim) if l[0] not in existentes]
    sheets.anexar(ws, novas)
    print(f"    {len(novas)} alteração(ões) nova(s) gravada(s) em '{config.ABA_HISTORICO_GOOGLE}'.")
