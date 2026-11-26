"""
Acesso ao Google Sheets.

Autenticação (nessa ordem):
1. OAuth da SUA conta Google (GOOGLE_OAUTH_CLIENT_ID / _SECRET / _REFRESH_TOKEN).
   As planilhas novas ficam no SEU Drive. É o modo recomendado para criar
   uma planilha por cliente automaticamente.
2. Service account (GOOGLE_SHEETS_CREDENTIALS_FILE). Service account não tem
   espaço próprio no Drive, então só consegue CRIAR planilhas dentro de um
   Drive compartilhado (PASTA_DRIVE_ID apontando para uma pasta dele).
"""
import os

import gspread
from google.oauth2.credentials import Credentials as UserCredentials
from google.oauth2.service_account import Credentials as SACredentials

import config

# Só drive.file: escopo NÃO sensível (dispensa verificação do app) e que dá acesso
# apenas às planilhas que o próprio código criou. A Sheets API aceita esse escopo.
SCOPES_OAUTH = ["https://www.googleapis.com/auth/drive.file"]
SCOPES_SA = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

_gc = None


def cliente_gspread() -> gspread.Client:
    global _gc
    if _gc is None:
        refresh = config.segredo("GOOGLE_OAUTH_REFRESH_TOKEN")
        if refresh:
            creds = UserCredentials(
                token=None,
                refresh_token=refresh,
                client_id=config.segredo("GOOGLE_OAUTH_CLIENT_ID"),
                client_secret=config.segredo("GOOGLE_OAUTH_CLIENT_SECRET"),
                token_uri="https://oauth2.googleapis.com/token",
                scopes=SCOPES_OAUTH,
            )
        else:
            creds = SACredentials.from_service_account_file(
                os.environ["GOOGLE_SHEETS_CREDENTIALS_FILE"], scopes=SCOPES_SA
            )
        _gc = gspread.authorize(creds)
    return _gc


def abrir(planilha_id: str):
    return cliente_gspread().open_by_key(planilha_id)


def abrir_por_titulo(titulo: str):
    try:
        return cliente_gspread().open(titulo, folder_id=config.PASTA_DRIVE_ID)
    except gspread.SpreadsheetNotFound:
        return None


def criar(titulo: str):
    sh = cliente_gspread().create(titulo, folder_id=config.PASTA_DRIVE_ID)
    for email in config.COMPARTILHAR_COM:
        sh.share(email, perm_type="user", role="writer", notify=False)
    return sh


def aba(sh, nome: str, cabecalho: list[str]):
    """Abre a aba; se não existir, cria com o cabeçalho."""
    try:
        ws = sh.worksheet(nome)
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet(title=nome, rows=1000, cols=max(len(cabecalho), 26))
    if not ws.row_values(1):
        if ws.col_count < len(cabecalho):
            ws.add_cols(len(cabecalho) - ws.col_count)
        ws.update(values=[cabecalho], range_name="A1")
    return ws


def ler(ws) -> list[dict]:
    # numericise_ignore=["all"]: textos continuam texto (IDs longos não viram número)
    return ws.get_all_records(value_render_option="UNFORMATTED_VALUE", numericise_ignore=["all"])


def anexar(ws, linhas: list[list], lote: int = 500) -> None:
    for i in range(0, len(linhas), lote):
        ws.append_rows(linhas[i:i + lote], value_input_option="RAW")
