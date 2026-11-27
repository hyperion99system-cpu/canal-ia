"""Ejecuta esto UNA vez en tu computador para autorizar tu canal.

1. Pon el archivo client_secret.json (descargado de Google Cloud) en esta carpeta.
2. pip install google-auth-oauthlib
3. python get_token.py  -> se abre el navegador, eliges tu canal y aceptas.
4. Los 3 valores quedan guardados en claves-youtube.txt (cópialos a los Secrets de GitHub).
"""
import json
import pathlib
import traceback

AQUI = pathlib.Path(__file__).resolve().parent
LOG = AQUI / "get_token.log"
SALIDA = AQUI / "claves-youtube.txt"

try:
    from google_auth_oauthlib.flow import InstalledAppFlow

    flow = InstalledAppFlow.from_client_secrets_file(
        str(AQUI / "client_secret.json"),
        scopes=["https://www.googleapis.com/auth/youtube.upload"])
    print("\nSe va a abrir el navegador. NO cierres esta ventana hasta que termine.\n")
    creds = flow.run_local_server(host="127.0.0.1", port=8765, open_browser=True,
                                  access_type="offline", prompt="consent",
                                  success_message="Listo. Ya puedes cerrar esta pestana y volver a la ventana negra.")
    info = json.loads((AQUI / "client_secret.json").read_text(encoding="utf-8"))
    info = info.get("installed") or info.get("web")

    SALIDA.write_text(
        "Copia esto en GitHub > Settings > Secrets and variables > Actions\n\n"
        f"YT_CLIENT_ID\n{info['client_id']}\n\n"
        f"YT_CLIENT_SECRET\n{info['client_secret']}\n\n"
        f"YT_REFRESH_TOKEN\n{creds.refresh_token}\n",
        encoding="utf-8")
    LOG.write_text("OK: claves guardadas\n", encoding="utf-8")
    print("\n===== LISTO =====")
    print(f"Las 3 claves quedaron guardadas en: {SALIDA}")
except Exception:  # noqa: BLE001
    LOG.write_text(traceback.format_exc(), encoding="utf-8")
    print("\n===== ERROR =====")
    traceback.print_exc()

input("\nPresiona Enter para cerrar esta ventana...")
