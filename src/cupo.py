"""¿Queda cupo hoy para subir videos a YouTube? Solo usa la biblioteca estándar, así se comprueba
ANTES de instalar ffmpeg y dependencias (si no hay cupo, el arranque termina en segundos y no gasta
minutos de GitHub). Escribe hay_cupo=si/no en GITHUB_OUTPUT."""
import datetime as dt
import json
import os
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
MAX = int(re.search(r"^MAX_SUBIDAS_DIA\s*=\s*(\d+)", (ROOT / "src" / "config.py").read_text(encoding="utf-8"),
                    re.M).group(1))


def dia_pacifico(momento):
    try:
        from zoneinfo import ZoneInfo
        return momento.astimezone(ZoneInfo("America/Los_Angeles")).date().isoformat()
    except Exception:  # noqa: BLE001
        return (momento - dt.timedelta(hours=8)).date().isoformat()


ahora = dt.datetime.now(dt.timezone.utc)
hoy_pac = dia_pacifico(ahora)
hoy_col = ahora.astimezone(dt.timezone(dt.timedelta(hours=-5))).date().isoformat()
hist = json.loads((ROOT / "history.json").read_text(encoding="utf-8")) if (ROOT / "history.json").exists() else []
n = 0
for h in hist:
    if h.get("video_id") in (None, "DRY_RUN", "subido-a-mano"):
        continue
    if h.get("subido_utc"):
        n += dia_pacifico(dt.datetime.fromisoformat(h["subido_utc"])) == hoy_pac
    elif h.get("fecha") == hoy_col:
        n += 1
hay = n < MAX
print(f"Subidas hoy: {n} de {MAX}. {'Hay cupo: se hacen videos en cola.' if hay else 'Cupo lleno: nada que hacer.'}")
if os.environ.get("GITHUB_OUTPUT"):
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
        f.write(f"hay_cupo={'si' if hay else 'no'}\n")
