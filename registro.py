"""
Planilha de CONTROLE: a lista de clientes, suas contas e a planilha de cada um.

- Cliente com nome novo  -> cria uma planilha nova "Auditoria de conta – <Cliente>".
- Mesmo nome de cliente  -> usa a planilha que já existe (o nome é comparado
  sem diferenciar maiúsculas, acentos e espaços extras).
- Conta nova para um cliente que já existe -> entra na mesma planilha.
- Conta que já pertence a OUTRO cliente -> para com erro, para não misturar dados.

A rotina diária percorre todas as linhas com ativo = sim.
"""
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime

import config
import sheets

CABECALHO = [
    "cliente", "cliente_chave", "plataforma", "conta_id",
    "resultado", "valor", "planilha_id", "planilha_url", "ativo",
    "criado_em", "ultima_execucao",
]
ABA = "contas"
ABA_CLIENTES = "clientes"
CABECALHO_CLIENTES = [
    "cliente", "planilha_id", "link_planilha", "contas_meta", "contas_google",
    "ativo", "cadastrado_em", "ultima_execucao",
]


@dataclass
class Conta:
    cliente: str
    plataforma: str          # "meta" ou "google"
    conta_id: str
    planilha_id: str
    resultado: list[str] = field(default_factory=list)
    valor: list[str] = field(default_factory=list)
    linha: int = 0            # linha na planilha de controle


def normalizar_cliente(nome: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", sem_acento).strip().lower()


def normalizar_conta(plataforma: str, conta_id: str) -> str:
    conta_id = (conta_id or "").strip()
    if plataforma == "meta":
        conta_id = conta_id.removeprefix("act_")
    return re.sub(r"\D", "", conta_id)


def _lista(texto) -> list[str]:
    return [t.strip() for t in str(texto or "").split(",") if t.strip()]


class Registro:
    def __init__(self):
        sh = None
        controle_id = config.segredo("PLANILHA_CONTROLE_ID")
        if controle_id:
            sh = sheets.abrir(controle_id)
        else:
            sh = sheets.abrir_por_titulo(config.TITULO_CONTROLE)
            if sh is None:
                sh = sheets.criar(config.TITULO_CONTROLE)
                print(f"Planilha de controle criada: {sh.url}")
        self.sh = sh
        self.ws = sheets.aba(sh, ABA, CABECALHO)
        self._recarregar()
        # remove a "Página1"/"Sheet1" vazia criada junto com a planilha
        _remover_aba_padrao(sh, manter=ABA)

    def _recarregar(self):
        self.linhas = sheets.ler(self.ws)

    def _para_conta(self, i: int, r: dict) -> Conta:
        return Conta(
            cliente=str(r["cliente"]), plataforma=str(r["plataforma"]),
            conta_id=str(r["conta_id"]), planilha_id=str(r["planilha_id"]),
            resultado=_lista(r.get("resultado")), valor=_lista(r.get("valor")),
            linha=i + 2,
        )

    # ---------------------------------------------------------------
    def _planilha_do_cliente(self, cliente: str, chave: str) -> tuple[str, str, str]:
        """Devolve (nome_registrado, planilha_id, url); cria a planilha se for cliente novo."""
        for r in self.linhas:
            if r["cliente_chave"] == chave and r.get("planilha_id"):
                return str(r["cliente"]), str(r["planilha_id"]), str(r.get("planilha_url", ""))
        sh = sheets.criar(f"{config.PREFIXO_PLANILHA_CLIENTE}{cliente.strip()}")
        print(f"Cliente novo '{cliente.strip()}': planilha criada em {sh.url}")
        return cliente.strip(), sh.id, sh.url

    def registrar(self, cliente: str, contas: dict[str, str],
                  resultado: dict[str, str] | None = None, valor: dict[str, str] | None = None) -> list[Conta]:
        """contas = {"meta": "123", "google": "456-789"} (vazios são ignorados).
        Devolve as contas desse cliente que devem ser processadas agora."""
        resultado = resultado or {}
        valor = valor or {}
        chave = normalizar_cliente(cliente)
        if not chave:
            raise SystemExit("Preencha o nome do cliente.")

        informadas = {p: normalizar_conta(p, c) for p, c in contas.items() if normalizar_conta(p, c)}

        # checa conflitos ANTES de criar qualquer planilha
        for plataforma, conta_id in informadas.items():
            for r in self.linhas:
                if r["plataforma"] == plataforma and str(r["conta_id"]) == conta_id and r["cliente_chave"] != chave:
                    raise SystemExit(
                        f"A conta {plataforma} {conta_id} já está cadastrada para o cliente "
                        f"'{r['cliente']}'. Use esse nome ou desative a linha na planilha de controle."
                    )
        if not informadas and not any(r["cliente_chave"] == chave for r in self.linhas):
            raise SystemExit(f"'{cliente}' é um cliente novo: informe a conta Meta e/ou Google.")

        nome, planilha_id, url = self._planilha_do_cliente(cliente, chave)
        agora = datetime.now().strftime("%Y-%m-%d %H:%M")

        for plataforma, conta_id in informadas.items():
            existente = next((i for i, r in enumerate(self.linhas)
                              if r["plataforma"] == plataforma and str(r["conta_id"]) == conta_id), None)
            if existente is not None:
                r = self.linhas[existente]
                # atualiza campos que vieram preenchidos agora
                atualizacoes = {"ativo": "sim"}
                if resultado.get(plataforma):
                    atualizacoes["resultado"] = resultado[plataforma]
                if valor.get(plataforma):
                    atualizacoes["valor"] = valor[plataforma]
                for coluna, v in atualizacoes.items():
                    if str(r.get(coluna, "")) != v:
                        self.ws.update_cell(existente + 2, CABECALHO.index(coluna) + 1, v)
            else:
                self.ws.append_row([
                    nome, chave, plataforma, conta_id,
                    resultado.get(plataforma, ""), valor.get(plataforma, ""),
                    planilha_id, url, "sim", agora, "",
                ], value_input_option="RAW")
                print(f"Conta {plataforma} {conta_id} adicionada ao cliente '{nome}'.")
            self._recarregar()

        selecionadas = [self._para_conta(i, r) for i, r in enumerate(self.linhas)
                        if r["cliente_chave"] == chave and str(r.get("ativo", "sim")).lower() == "sim"
                        and (not informadas or r["plataforma"] in informadas and str(r["conta_id"]) == informadas[r["plataforma"]])]
        if not selecionadas:
            raise SystemExit(f"O cliente '{cliente}' não tem nenhuma conta ativa. Informe a conta Meta e/ou Google.")
        return selecionadas

    def ativas(self) -> list[Conta]:
        return [self._para_conta(i, r) for i, r in enumerate(self.linhas)
                if str(r.get("ativo", "sim")).lower() == "sim" and r.get("conta_id")]

    def atualizar_resumo(self) -> None:
        """Aba "clientes": uma linha por cliente, com o ID e o link da planilha dele.
        É reescrita a cada execução a partir da aba "contas"."""
        self._recarregar()
        clientes: dict[str, dict] = {}
        for r in self.linhas:
            c = clientes.setdefault(r["cliente_chave"], {
                "cliente": r["cliente"], "planilha_id": r["planilha_id"], "link": r.get("planilha_url", ""),
                "meta": [], "google": [], "ativo": "não",
                "cadastrado_em": str(r.get("criado_em", "")), "ultima": "",
            })
            ativa = str(r.get("ativo", "sim")).lower() == "sim"
            rotulo = str(r["conta_id"]) + ("" if ativa else " (inativa)")
            c["meta" if r["plataforma"] == "meta" else "google"].append(rotulo)
            if ativa:
                c["ativo"] = "sim"
            c["cadastrado_em"] = min(c["cadastrado_em"], str(r.get("criado_em", ""))) or c["cadastrado_em"]
            c["ultima"] = max(c["ultima"], str(r.get("ultima_execucao", "")))
        linhas = [[
            c["cliente"], c["planilha_id"], c["link"], ", ".join(c["meta"]), ", ".join(c["google"]),
            c["ativo"], c["cadastrado_em"], c["ultima"],
        ] for c in sorted(clientes.values(), key=lambda c: c["cliente"].lower())]

        ws = sheets.aba(self.sh, ABA_CLIENTES, CABECALHO_CLIENTES)
        ws.clear()
        ws.update(values=[CABECALHO_CLIENTES] + linhas, range_name="A1", value_input_option="RAW")

    def marcar_execucao(self, conta: Conta, texto: str) -> None:
        self.ws.update_cell(conta.linha, CABECALHO.index("ultima_execucao") + 1, texto)


def _remover_aba_padrao(sh, manter: str) -> None:
    abas = sh.worksheets()
    if len(abas) < 2:
        return
    for ws in abas:
        if ws.title != manter and ws.title in ("Sheet1", "Página1", "Planilha1") and not ws.get_all_values():
            sh.del_worksheet(ws)
