"""
Gera o refresh token da SUA conta Google.

Rodar UMA vez no seu computador:
  pip install google-auth-oauthlib
  python gerar_token_google.py               # planilhas (Sheets + Drive)
  python gerar_token_google.py --google-ads  # planilhas + Google Ads (quando ligar o Google)

Ele pede o Client ID e o Client Secret do cliente OAuth do tipo
"App para computador", abre o navegador para você autorizar e imprime o token.
"""
import os
import sys

# deixa o script avisar (em vez de travar) se alguma permissão não for marcada
os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")

from google_auth_oauthlib.flow import InstalledAppFlow

# drive.file é um escopo não sensível: o app pode ser publicado sem verificação.
SCOPES = ["https://www.googleapis.com/auth/drive.file"]
if "--google-ads" in sys.argv:
    SCOPES.append("https://www.googleapis.com/auth/adwords")


def main():
    client_id = input("Client ID: ").strip()
    client_secret = input("Client Secret: ").strip()
    flow = InstalledAppFlow.from_client_config(
        {
            "installed": {
                "client_id": client_id,
                "client_secret": client_secret,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": ["http://localhost"],
            }
        },
        scopes=SCOPES,
    )
    creds = flow.run_local_server(port=0, prompt="consent", access_type="offline")
    faltando = [s for s in SCOPES if s not in (creds.granted_scopes or SCOPES)]
    if faltando:
        print("\nATENÇÃO: você não marcou todas as permissões. Rode de novo e marque todas as caixas.")
        print("Faltaram:", ", ".join(faltando))
        return
    print("\nCadastre estes três Secrets no GitHub:")
    print(f"GOOGLE_OAUTH_CLIENT_ID     = {client_id}")
    print(f"GOOGLE_OAUTH_CLIENT_SECRET = {client_secret}")
    print(f"GOOGLE_OAUTH_REFRESH_TOKEN = {creds.refresh_token}")


if __name__ == "__main__":
    main()
