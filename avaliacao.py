"""
Cruza cada alteração do histórico com os dados diários e compara o período
ANTES x DEPOIS da mudança, em várias janelas (padrão: 3, 7 e 14 dias).

Regras:
- O dia da mudança fica de fora (foi um dia "misto").
- Antes  = os N dias imediatamente anteriores ao dia da mudança.
- Depois = os N dias imediatamente posteriores ao dia da mudança.
- A comparação é feita no nível do objeto alterado: anúncio, conjunto/grupo,
  campanha ou conta inteira.
- Se a janela "depois" ainda não terminou, o veredito fica "aguardando".
- "mudancas_proximas" conta outras alterações na mesma campanha perto da data;
  quanto maior, menos dá para atribuir o resultado a essa mudança sozinha.

Todas as colunas de avaliação são recalculadas a cada rodada.
"""
import json
from collections import defaultdict
from datetime import date, timedelta

from gspread.utils import rowcol_to_a1

import config
import sheets

METRICAS_JANELA = [
    "custo_antes", "custo_depois", "resultados_antes", "resultados_depois",
    "cpr_antes", "cpr_depois", "var_cpr_%", "var_resultados_%",
    "ctr_antes", "ctr_depois", "roas_antes", "roas_depois", "veredito",
]

CABECALHO_AVALIACAO = ["nivel", "campanha_id", "conjunto_ou_grupo_id", "mudancas_proximas"] + [
    f"{m}_{n}d" for n in config.JANELAS for m in METRICAS_JANELA
]


# ---------------------------------------------------------------------------
# Adaptadores por plataforma
# ---------------------------------------------------------------------------

def _num(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def _soma_json(texto, tipos) -> float | None:
    try:
        d = json.loads(texto) if texto else {}
    except (TypeError, ValueError):
        return None
    return sum(_num(d.get(t)) for t in tipos)


class Meta:
    """Adaptador de uma conta Meta. `conta` é um registro.Conta."""
    niveis = [("campanha", "campanha_id"), ("conjunto", "conjunto_id"), ("anuncio", "anuncio_id")]

    def __init__(self, conta):
        self.conta_id = conta.conta_id
        self.tipos_res = conta.resultado or config.META_ACOES_RESULTADO
        self.tipos_val = conta.valor or config.META_ACOES_VALOR
        self.usa_valor = bool(self.tipos_val)

    def resultado(self, linha) -> tuple[float, float]:
        res = _soma_json(linha.get("acoes_json"), self.tipos_res)
        val = _soma_json(linha.get("valores_json"), self.tipos_val)
        if res is None:
            res = _num(linha.get("resultados"))
        if val is None:
            val = _num(linha.get("valor_resultados"))
        return res, val

    def localizar(self, mudanca, pais) -> tuple[str, str, str, str]:
        """Devolve (nivel, chave_do_objeto, campanha_id, conjunto_id)."""
        oid = str(mudanca.get("objeto_id", ""))
        if oid and oid == self.conta_id:
            return "conta", "", "", ""
        for nivel, _ in reversed(self.niveis):
            if (nivel, oid) in pais:
                camp, conj = pais[(nivel, oid)]
                return nivel, oid, camp, conj
        return "não localizado", "", "", ""


class Google:
    """Adaptador de uma conta Google Ads."""
    niveis = [("campanha", "campanha_id"), ("grupo", "grupo_id")]
    usa_valor = True

    def __init__(self, conta):
        self.conta_id = conta.conta_id
        self.acoes = conta.resultado or config.GOOGLE_ACOES_RESULTADO

    def resultado(self, linha) -> tuple[float, float]:
        if self.acoes:
            res = _soma_json(linha.get("acoes_json"), self.acoes)
            val = _soma_json(linha.get("valores_json"), self.acoes)
            return (res or 0.0), (val or 0.0)
        return _num(linha.get("conversoes")), _num(linha.get("valor_conversoes"))

    def localizar(self, mudanca, pais) -> tuple[str, str, str, str]:
        grupo = str(mudanca.get("grupo_id", "") or "")
        camp = str(mudanca.get("campanha_id", "") or "")
        if grupo:
            return "grupo", grupo, camp, grupo
        if camp:
            return "campanha", camp, camp, ""
        return "conta", "", "", ""


# ---------------------------------------------------------------------------
# Cálculo
# ---------------------------------------------------------------------------

def _indexar(dados, plataforma):
    """soma[(nivel, id)][data] = [custo, impressoes, cliques, resultados, valor]"""
    soma = defaultdict(lambda: defaultdict(lambda: [0.0] * 5))
    pais = {}
    datas = set()
    for l in dados:
        d = str(l.get("data", ""))[:10]
        if not d:
            continue
        datas.add(d)
        res, val = plataforma.resultado(l)
        valores = [_num(l.get("custo")), _num(l.get("impressoes")), _num(l.get("cliques")), res, val]
        camp = str(l.get("campanha_id", ""))
        sub = str(l.get(plataforma.niveis[1][1], ""))
        chaves = [("conta", "")]
        for nivel, coluna in plataforma.niveis:
            oid = str(l.get(coluna, ""))
            if oid:
                chaves.append((nivel, oid))
                pais[(nivel, oid)] = (camp, sub if nivel != "campanha" else "")
        for k in chaves:
            acc = soma[k][d]
            for i, v in enumerate(valores):
                acc[i] += v
    return soma, pais, datas


def _janela(serie, inicio: date, fim: date):
    tot = [0.0] * 5
    d = inicio
    while d <= fim:
        for i, v in enumerate(serie.get(str(d), (0, 0, 0, 0, 0))):
            tot[i] += v
        d += timedelta(days=1)
    return tot


def _div(a, b):
    return round(a / b, 2) if b else ""


def _var(antes, depois):
    if antes in ("", 0) or depois == "":
        return ""
    return round((depois - antes) / antes * 100, 1)


def _veredito(a, b, usa_valor) -> str:
    custo_a, _, _, res_a, val_a = a
    custo_d, _, _, res_d, val_d = b
    if custo_a == 0 and custo_d == 0:
        return "sem veiculação"
    if custo_a == 0:
        return "começou a veicular"
    if custo_d == 0:
        return "parou de veicular"

    lim = config.LIMIAR_VEREDITO
    if usa_valor and (val_a or val_d):
        roas_a, roas_d = val_a / custo_a, val_d / custo_d
        if roas_a == 0:
            v = "melhorou" if roas_d > 0 else "estável"
        else:
            delta = (roas_d - roas_a) / roas_a
            v = "melhorou" if delta >= lim else "piorou" if delta <= -lim else "estável"
    else:
        if res_a == 0 and res_d == 0:
            return "sem resultados"
        if res_a == 0:
            v = "melhorou"
        elif res_d == 0:
            v = "piorou"
        else:
            delta = (custo_d / res_d - custo_a / res_a) / (custo_a / res_a)
            v = "melhorou" if delta <= -lim else "piorou" if delta >= lim else "estável"

    if min(res_a, res_d) < config.MIN_RESULTADOS:
        v += " (amostra baixa)"
    return v


def _metricas_janela(serie, dia: date, n: int, primeira: date, ultima: date, usa_valor):
    if dia + timedelta(days=n) > ultima:
        faltam = (dia + timedelta(days=n) - ultima).days
        return [""] * (len(METRICAS_JANELA) - 1) + [f"aguardando ({faltam}d)"]
    if dia - timedelta(days=n) < primeira:
        return [""] * (len(METRICAS_JANELA) - 1) + ["sem histórico antes"]

    a = _janela(serie, dia - timedelta(days=n), dia - timedelta(days=1))
    b = _janela(serie, dia + timedelta(days=1), dia + timedelta(days=n))
    cpr_a, cpr_d = _div(a[0], a[3]), _div(b[0], b[3])
    return [
        round(a[0], 2), round(b[0], 2), round(a[3], 2), round(b[3], 2),
        cpr_a, cpr_d, _var(cpr_a, cpr_d), _var(a[3], b[3]),
        _div(a[2] * 100, a[1]), _div(b[2] * 100, b[1]),
        _div(a[4], a[0]) if usa_valor else "", _div(b[4], b[0]) if usa_valor else "",
        _veredito(a, b, usa_valor),
    ]


def calcular(historico: list[dict], dados: list[dict], plataforma) -> list[list]:
    soma, pais, datas = _indexar(dados, plataforma)
    if not datas:
        return [[""] * len(CABECALHO_AVALIACAO) for _ in historico]
    primeira = date.fromisoformat(min(datas))
    ultima = date.fromisoformat(max(datas))
    raio = max(config.JANELAS)

    localizacoes = [plataforma.localizar(m, pais) for m in historico]

    # datas das mudanças avaliáveis por campanha (para contar mudanças próximas)
    por_campanha = defaultdict(list)
    for m, (_, _, camp, _) in zip(historico, localizacoes):
        if str(m.get("avaliar", "sim")) == "sim" and camp:
            por_campanha[camp].append(date.fromisoformat(str(m["data"])[:10]))

    saida = []
    for m, (nivel, oid, camp, sub) in zip(historico, localizacoes):
        prefixo = [nivel, camp, sub]
        if str(m.get("avaliar", "sim")) != "sim":
            saida.append(prefixo + [""] + [""] * (len(CABECALHO_AVALIACAO) - 4))
            continue
        dia = date.fromisoformat(str(m["data"])[:10])
        proximas = (sum(1 for d in por_campanha.get(camp, []) if abs((d - dia).days) <= raio) - 1) if camp else ""
        prefixo.append(max(proximas, 0) if proximas != "" else "")

        if nivel == "não localizado":
            saida.append(prefixo + [""] * (len(CABECALHO_AVALIACAO) - 4))
            continue
        serie = soma.get((nivel, oid), {})
        linha = list(prefixo)
        for n in config.JANELAS:
            linha += _metricas_janela(serie, dia, n, primeira, ultima, plataforma.usa_valor)
        saida.append(linha)
    return saida


def avaliar(sh, aba_historico: str, cabecalho_base: list[str], aba_dados: str,
            cabecalho_dados: list[str], contas: list, Adaptador) -> None:
    """Recalcula a avaliação de TODAS as alterações da aba, conta por conta.
    `contas`: registro.Conta do cliente nessa plataforma (traz o "resultado" de cada uma)."""
    ws_hist = sheets.aba(sh, aba_historico, cabecalho_base + CABECALHO_AVALIACAO)
    ws_dados = sheets.aba(sh, aba_dados, cabecalho_dados)
    historico = sheets.ler(ws_hist)
    dados = sheets.ler(ws_dados)
    if not historico:
        print(f"    '{aba_historico}' vazia; nada para avaliar.")
        return

    por_id = {c.conta_id: c for c in contas}
    vazio = [""] * len(CABECALHO_AVALIACAO)
    linhas = [list(vazio) for _ in historico]

    for conta_id in {str(h.get("conta_id", "")) for h in historico}:
        conta = por_id.get(conta_id)
        if conta is None:  # conta desativada no controle: mantém só o cálculo padrão
            from registro import Conta
            conta = Conta(cliente="", plataforma="", conta_id=conta_id, planilha_id="")
        indices = [i for i, h in enumerate(historico) if str(h.get("conta_id", "")) == conta_id]
        dados_conta = [d for d in dados if str(d.get("conta_id", "")) == conta_id]
        calculado = calcular([historico[i] for i in indices], dados_conta, Adaptador(conta))
        for i, linha in zip(indices, calculado):
            linhas[i] = linha

    col_inicio = len(cabecalho_base) + 1
    col_fim = col_inicio + len(CABECALHO_AVALIACAO) - 1
    if ws_hist.col_count < col_fim:
        ws_hist.add_cols(col_fim - ws_hist.col_count)
    ws_hist.update(
        values=[CABECALHO_AVALIACAO] + linhas,
        range_name=rowcol_to_a1(1, col_inicio),
        value_input_option="RAW",
    )
    fechadas = sum(1 for l in linhas if l[-1] and not str(l[-1]).startswith("aguardando"))
    print(f"    {len(linhas)} alteração(ões) avaliada(s); {fechadas} com a janela de "
          f"{config.JANELAS[-1]} dias fechada.")
