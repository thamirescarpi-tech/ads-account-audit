"""
Ponto de entrada da auditoria de conta.

Um cliente (cria a planilha se o nome for novo; usa a mesma se já existir):
  python main.py cliente --cliente "Loja X" --meta 1234567890 --inicio 2026-01-01
  python main.py cliente --cliente "Loja X" --google 123-456-7890
  python main.py cliente --cliente "Loja X" --modo avaliar

Rotina diária de todos os clientes cadastrados na planilha de controle:
  python main.py todos
"""
import argparse
from collections import defaultdict
from datetime import date, datetime, timedelta

import config
import sheets
from avaliacao import Google, Meta, avaliar
from registro import Registro, _remover_aba_padrao


def _resumo_erro(e: Exception) -> str:
    """Mensagem curta e legível (o erro do Meta vem com várias linhas técnicas)."""
    if hasattr(e, "api_error_message"):
        try:
            return f"Meta #{e.api_error_code()}: {e.api_error_message()}"
        except Exception:
            pass
    return " ".join(str(e).split())[:300]


def _processar_planilha(planilha_id: str, contas_agora: list, contas_cliente: list,
                        inicio_dados, inicio_hist, fim, registro: Registro) -> list[str]:
    """Coleta as contas pedidas e reavalia todas as contas do cliente nessa planilha."""
    sh = sheets.abrir(planilha_id)
    cliente = contas_cliente[0].cliente
    print(f"\n=== {cliente} — {sh.url}")
    erros = []

    for conta in (contas_agora if (inicio_dados or inicio_hist) else []):
        if conta.plataforma == "google" and not config.GOOGLE_ATIVO:
            print(f"  Google {conta.conta_id}: cadastrada, mas a coleta Google está desligada (GOOGLE_ATIVO).")
            continue
        if conta.plataforma == "meta" and not config.META_ATIVO:
            continue
        print(f"  {conta.plataforma.capitalize()} {conta.conta_id}:")
        try:
            if conta.plataforma == "meta":
                import meta_dados
                import meta_historico
                if inicio_dados:
                    meta_dados.coletar(sh, conta, inicio_dados, fim)
                if inicio_hist:
                    meta_historico.coletar(sh, conta, inicio_hist, fim)
            else:
                import google_dados
                import google_historico
                if inicio_dados:
                    google_dados.coletar(sh, conta, inicio_dados, fim)
                if inicio_hist:
                    google_historico.coletar(sh, conta, inicio_hist, fim)
            registro.marcar_execucao(conta, f"{datetime.now():%Y-%m-%d %H:%M} ok")
        except Exception as e:  # uma conta com erro não derruba as outras
            print(f"    ERRO: {e}")
            registro.marcar_execucao(conta, f"{datetime.now():%Y-%m-%d %H:%M} erro: {_resumo_erro(e)}")
            erros.append(f"{cliente} / {conta.plataforma} {conta.conta_id}")

    # avaliação: sempre com TODAS as contas do cliente naquela plataforma
    meta = [c for c in contas_cliente if c.plataforma == "meta"]
    google = [c for c in contas_cliente if c.plataforma == "google"]
    try:
        if meta and config.META_ATIVO:
            import meta_dados
            import meta_historico
            print("  Avaliação Meta (antes x depois):")
            avaliar(sh, config.ABA_HISTORICO_META, meta_historico.CABECALHO_BASE,
                    config.ABA_DADOS_META, meta_dados.CABECALHO, meta, Meta)
        if google and config.GOOGLE_ATIVO:
            import google_dados
            import google_historico
            print("  Avaliação Google (antes x depois):")
            avaliar(sh, config.ABA_HISTORICO_GOOGLE, google_historico.CABECALHO_BASE,
                    config.ABA_DADOS_GOOGLE, google_dados.CABECALHO, google, Google)
    except Exception as e:
        print(f"  ERRO na avaliação: {e}")
        erros.append(f"{cliente} / avaliação")

    _remover_aba_padrao(sh, manter=config.ABA_HISTORICO_META)
    return erros


def main():
    p = argparse.ArgumentParser(description="Auditoria de conta: mudanças x resultados")
    p.add_argument("alvo", choices=["cliente", "todos"])
    p.add_argument("--cliente", default="")
    p.add_argument("--meta", default="", help="ID da conta de anúncios Meta")
    p.add_argument("--google", default="", help="ID da conta Google Ads (com ou sem traços)")
    p.add_argument("--modo", choices=["carga", "atualizar", "avaliar"], default="carga",
                   help="carga = desde --inicio; atualizar = só D-1 e histórico recente; avaliar = só recalcula")
    p.add_argument("--inicio", default="", help="AAAA-MM-DD (modo carga; vazio = 1º de janeiro)")
    p.add_argument("--resultado-meta", default="", help="action_types separados por vírgula")
    p.add_argument("--valor-meta", default="", help="action_types de valor (ROAS), separados por vírgula")
    p.add_argument("--resultado-google", default="", help="nomes das ações de conversão, separados por vírgula")
    args = p.parse_args()

    ontem = date.today() - timedelta(days=1)
    recente = date.today() - timedelta(days=config.DIAS_RELEITURA_HISTORICO)
    registro = Registro()

    if args.alvo == "todos":
        contas = registro.ativas()
        if not contas:
            print("Nenhum cliente cadastrado ainda. Rode o workflow 'Auditar cliente' primeiro.")
            return
        inicio_dados, inicio_hist = ontem, recente
    else:
        contas = registro.registrar(
            args.cliente,
            {"meta": args.meta, "google": args.google},
            resultado={"meta": args.resultado_meta.strip(), "google": args.resultado_google.strip()},
            valor={"meta": args.valor_meta.strip()},
        )
        if args.modo == "carga":
            inicio_dados = inicio_hist = date.fromisoformat(args.inicio) if args.inicio else date(ontem.year, 1, 1)
        elif args.modo == "atualizar":
            inicio_dados, inicio_hist = ontem, recente
        else:
            inicio_dados = inicio_hist = None

    todas = registro.ativas()
    por_planilha = defaultdict(list)
    for c in contas:
        por_planilha[c.planilha_id].append(c)

    erros = []
    for planilha_id, contas_agora in por_planilha.items():
        contas_cliente = [c for c in todas if c.planilha_id == planilha_id]
        erros += _processar_planilha(planilha_id, contas_agora, contas_cliente,
                                     inicio_dados, inicio_hist, ontem, registro)

    try:
        registro.atualizar_resumo()
        print(f"\nLista de clientes atualizada: {registro.sh.url}")
    except Exception as e:
        print(f"\nAviso: não consegui atualizar a aba 'clientes': {e}")

    if erros:
        raise SystemExit("\nFalhou em: " + "; ".join(erros))
    print("\nConcluído.")


if __name__ == "__main__":
    main()
