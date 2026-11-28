"""Genera un YouTube Short de curiosidades y lo programa en YouTube.

Flujo: guion (IA) -> voz (IA) -> clips de stock -> edición con subtítulos -> subida
programada (privado + publishAt). Si no haces nada, se publica solo tras
HORAS_PARA_APROBAR horas. Para rechazarlo, bórralo en YouTube Studio.
"""
import asyncio
import datetime as dt
import json
import os
import pathlib
import random
import re
import shutil
import subprocess
import sys
import time

import requests

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import config  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "output"
WORK = OUT / "work"
HISTORY = ROOT / "history.json"
MUSIC_DIR = ROOT / "music"
W, H, FPS = 1080, 1920, 30
DRY_RUN = os.environ.get("DRY_RUN") == "1"


# ---------------------------------------------------------------- utilidades
def run(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-3000:])
        raise RuntimeError(f"Falló: {' '.join(map(str, cmd[:3]))}...")
    return r.stdout


def duracion(path):
    return float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                      "-of", "csv=p=0", str(path)]).strip())


def cargar_historial():
    if HISTORY.exists():
        return json.loads(HISTORY.read_text(encoding="utf-8"))
    return []


# ---------------------------------------------------------------- 1. guion
PROMPT = """Eres el guionista de un canal de YouTube Shorts de __NICHO__, narrado en __IDIOMA__.
Escribe UN short nuevo y viral.

Temas ya publicados (NO repetir ni hacer variaciones cercanas):
__USADOS__

Reglas:
- Primera frase = gancho fuerte de máximo 12 palabras que obligue a seguir viendo.
- Narración total entre __MIN__ y __MAX__ palabras, frases cortas, tono cercano y enérgico.
- Solo datos verificables y ampliamente aceptados. Nada inventado, ni cifras dudosas,
  ni consejos médicos, ni política, ni personas reales vivas.
- Termina con una pregunta que invite a comentar.
- Divide la narración en 5 a 7 escenas.
- Escribe los números como se leen en voz alta cuando ayude a la locución.

Devuelve SOLO un JSON válido, sin texto extra, con esta forma:
{"tema": "tema corto",
 "titulo": "título atractivo de máximo 70 caracteres, sin hashtags",
 "descripcion": "2-3 frases para la descripción de YouTube",
 "tags": ["8 a 12 etiquetas"],
 "escenas": [{"texto": "lo que dice la voz en esta escena",
              "busqueda_video": "2-4 palabras EN INGLÉS para buscar un video de stock que ilustre la escena"}]}
"""


ESQUEMA_GUION = {
    "type": "object",
    "properties": {
        "tema": {"type": "string"},
        "titulo": {"type": "string"},
        "descripcion": {"type": "string"},
        "tags": {"type": "array", "items": {"type": "string"}},
        "escenas": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "texto": {"type": "string"},
                    "busqueda_video": {"type": "string"},
                },
                "required": ["texto", "busqueda_video"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["tema", "titulo", "descripcion", "tags", "escenas"],
    "additionalProperties": False,
}


def generar_guion(historial):
    import anthropic

    usados = "\n".join(f"- {h['tema']}" for h in historial[-300:]) or "- (ninguno)"
    prompt = (PROMPT.replace("__NICHO__", config.NICHO).replace("__IDIOMA__", config.IDIOMA)
              .replace("__USADOS__", usados).replace("__MIN__", str(config.PALABRAS_MIN))
              .replace("__MAX__", str(config.PALABRAS_MAX)))
    client = anthropic.Anthropic()
    # output_config.format obliga a la IA a devolver un JSON válido con esta forma exacta.
    msg = client.messages.create(
        model=config.MODELO_GUION,
        max_tokens=16000,
        messages=[{"role": "user", "content": prompt}],
        output_config={"format": {"type": "json_schema", "schema": ESQUEMA_GUION}},
    )
    if msg.stop_reason == "refusal":
        raise RuntimeError("La IA rechazó escribir este guion; se reintenta con otro tema.")
    if msg.stop_reason == "max_tokens":
        raise RuntimeError("La respuesta de la IA quedó cortada.")
    texto = next(b.text for b in msg.content if b.type == "text")
    data = json.loads(texto)
    assert data["escenas"] and all(e["texto"].strip() for e in data["escenas"])
    return data


# ---------------------------------------------------------------- 2. voz
async def _tts(texto, mp3):
    import edge_tts

    comm = edge_tts.Communicate(texto, config.VOZ, rate=config.VELOCIDAD_VOZ,
                                boundary="WordBoundary")
    palabras = []
    with open(mp3, "wb") as f:
        async for ch in comm.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                ini = ch["offset"] / 1e7
                palabras.append((ini, ini + ch["duration"] / 1e7, ch["text"]))
    return palabras


def generar_voz(texto, mp3):
    return asyncio.run(_tts(texto, mp3))


# ---------------------------------------------------------------- 3. clips
def _bajar(url, destino):
    with requests.get(url, stream=True, timeout=120) as resp:
        resp.raise_for_status()
        with open(destino, "wb") as out:
            shutil.copyfileobj(resp.raw, out)


def descargar_clip(busqueda, destino, usados):
    """Usa Pixabay si hay PIXABAY_API_KEY; si no, Pexels."""
    if os.environ.get("PIXABAY_API_KEY"):
        return _clip_pixabay(busqueda, destino, usados)
    return _clip_pexels(busqueda, destino, usados)


def _clip_pixabay(busqueda, destino, usados):
    key = os.environ["PIXABAY_API_KEY"]
    for q in [busqueda, " ".join(busqueda.split()[:2]), "abstract background"]:
        r = requests.get("https://pixabay.com/api/videos/", timeout=30,
                         params={"key": key, "q": q[:100], "per_page": 20, "safesearch": "true"})
        r.raise_for_status()
        candidatos = []
        for v in r.json().get("hits", []):
            if v["id"] in usados:
                continue
            for calidad in ("large", "medium"):
                f = (v.get("videos") or {}).get(calidad) or {}
                w, h = f.get("width") or 0, f.get("height") or 0
                if f.get("url") and max(w, h) >= 1280:
                    # Preferimos videos verticales; los horizontales se recortan a 9:16.
                    candidatos.append((h > w, v["id"], f["url"]))
                    break
        if not candidatos:
            continue
        random.shuffle(candidatos)
        candidatos.sort(key=lambda c: not c[0])
        _, vid, url = candidatos[0]
        _bajar(url, destino)
        usados.add(vid)
        return
    raise RuntimeError(f"Sin clip para: {busqueda}")


def _clip_pexels(busqueda, destino, usados):
    hdr = {"Authorization": os.environ["PEXELS_API_KEY"]}
    for q in [busqueda, " ".join(busqueda.split()[:2]), "abstract background"]:
        r = requests.get("https://api.pexels.com/videos/search", headers=hdr, timeout=30,
                         params={"query": q, "orientation": "portrait", "per_page": 15})
        r.raise_for_status()
        videos = [v for v in r.json().get("videos", []) if v["id"] not in usados]
        candidatos = videos[:6]
        random.shuffle(candidatos)
        for v in candidatos:
            files = [f for f in v.get("video_files", [])
                     if (f.get("height") or 0) >= 1280 and (f.get("height") or 0) > (f.get("width") or 0)]
            if not files:
                continue
            f = min(files, key=lambda f: abs(f["height"] - 1920))
            _bajar(f["link"], destino)
            usados.add(v["id"])
            return
    raise RuntimeError(f"Sin clip para: {busqueda}")


# ---------------------------------------------------------------- 4. subtítulos
def t_ass(s):
    cs = int(round(s * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def trozos_subtitulos(texto, palabras, inicio, dur):
    """Devuelve [(ini, fin, texto)] en grupos de máx 3 palabras."""
    if not palabras:  # respaldo: reparte el tiempo según la longitud
        tokens = texto.split()
        total = sum(len(t) for t in tokens) or 1
        t, palabras = 0.0, []
        for tok in tokens:
            d = dur * len(tok) / total
            palabras.append((t, t + d, tok))
            t += d
    grupos, actual = [], []
    for p in palabras:
        actual.append(p)
        if len(actual) == 3 or re.search(r"[.,;:!?¿¡]$", p[2]):
            grupos.append(actual)
            actual = []
    if actual:
        grupos.append(actual)
    res = []
    for i, g in enumerate(grupos):
        ini = inicio + g[0][0]
        fin = inicio + (grupos[i + 1][0][0] if i + 1 < len(grupos) else dur)
        txt = " ".join(w[2] for w in g)
        res.append((ini, fin, txt))
    return res


def escribir_ass(trozos, path):
    cab = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{config.FUENTE},96,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,8,4,5,70,70,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lineas = []
    for ini, fin, txt in trozos:
        txt = txt.upper().replace("{", "(").replace("}", ")")
        color = r"{\c&H0000E5FF&}" if re.search(r"\d", txt) else ""  # números en amarillo
        anim = r"{\fscx85\fscy85\t(0,90,\fscx100\fscy100)}"
        lineas.append(f"Dialogue: 0,{t_ass(ini)},{t_ass(fin)},Default,,0,0,0,,{anim}{color}{txt}")
    path.write_text(cab + "\n".join(lineas) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- 5. edición
def render_escena(clip, dur, out):
    vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
          f"fps={FPS},format=yuv420p")
    run(["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(clip), "-t", f"{dur:.3f}",
         "-vf", vf, "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", str(out)])


def montar(escenas_mp4, audios, salida):
    lista = WORK / "lista.txt"
    lista.write_text("".join(f"file '{p.name}'\n" for p in escenas_mp4))
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "lista.txt", "-c", "copy",
         "video.mp4"], cwd=WORK)

    entradas = []
    for a in audios:
        entradas += ["-i", str(a)]
    n = len(audios)
    run(["ffmpeg", "-y", *entradas, "-filter_complex",
         "".join(f"[{i}:a]" for i in range(n)) + f"concat=n={n}:v=0:a=1[a]",
         "-map", "[a]", "voz.wav"], cwd=WORK)

    musica = sorted(MUSIC_DIR.glob("*.mp3"))
    cmd = ["ffmpeg", "-y", "-i", "video.mp4", "-i", "voz.wav"]
    if musica:
        cmd += ["-stream_loop", "-1", "-i", str(random.choice(musica))]
        filtro = (f"[0:v]subtitles=subs.ass[v];[2:a]volume={config.VOLUMEN_MUSICA}[m];"
                  f"[1:a][m]amix=inputs=2:duration=first:normalize=0[a]")
    else:
        filtro = "[0:v]subtitles=subs.ass[v];[1:a]anull[a]"
    cmd += ["-filter_complex", filtro, "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac",
            "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(salida)]
    run(cmd, cwd=WORK)


def crear_video(guion, salida):
    usados = set()
    escenas_mp4, audios, trozos = [], [], []
    t = 0.0
    for i, esc in enumerate(guion["escenas"]):
        mp3 = WORK / f"a{i}.mp3"
        palabras = generar_voz(esc["texto"], mp3)
        dur = duracion(mp3)
        clip = WORK / f"c{i}.mp4"
        descargar_clip(esc["busqueda_video"], clip, usados)
        esc_mp4 = WORK / f"e{i}.mp4"
        render_escena(clip, dur, esc_mp4)
        trozos += trozos_subtitulos(esc["texto"], palabras, t, dur)
        escenas_mp4.append(esc_mp4)
        audios.append(mp3)
        t += dur
    escribir_ass(trozos, WORK / "subs.ass")
    montar(escenas_mp4, audios, salida)
    return t


# ---------------------------------------------------------------- 6. subida
def subir(video, guion, publicar_en):
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    creds = Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"],
                        token_uri="https://oauth2.googleapis.com/token",
                        client_id=os.environ["YT_CLIENT_ID"],
                        client_secret=os.environ["YT_CLIENT_SECRET"],
                        scopes=["https://www.googleapis.com/auth/youtube.upload"])
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    titulo = f"{guion['titulo'].strip()} #Shorts"[:100]
    body = {
        "snippet": {
            "title": titulo,
            "description": f"{guion['descripcion']}\n\n{config.HASHTAGS}",
            "tags": guion.get("tags", [])[:15],
            "categoryId": config.CATEGORIA,
            "defaultLanguage": "es",
            "defaultAudioLanguage": "es",
        },
        "status": {
            "privacyStatus": "private",
            "publishAt": publicar_en.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "selfDeclaredMadeForKids": False,
        },
    }
    media = MediaFileUpload(str(video), mimetype="video/mp4", chunksize=-1, resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    return resp["id"]


# ---------------------------------------------------------------- principal
def un_intento(historial):
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    guion = generar_guion(historial)
    print("Tema:", guion["tema"], "|", guion["titulo"])
    video = OUT / "short.mp4"
    segundos = crear_video(guion, video)
    print(f"Video listo: {segundos:.1f} s")
    return guion, video, segundos


def main():
    OUT.mkdir(exist_ok=True)
    historial = cargar_historial()
    ultimo_error = None
    for intento in range(1, 4):  # hasta 3 intentos para no fallar ningún día
        try:
            guion, video, segundos = un_intento(historial)
            break
        except Exception as e:  # noqa: BLE001
            ultimo_error = e
            print(f"Intento {intento} falló: {e}")
            time.sleep(20)
    else:
        raise SystemExit(f"No se pudo generar el short: {ultimo_error}")

    publicar_en = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=config.HORAS_PARA_APROBAR)
    hora_col = publicar_en.astimezone(dt.timezone(dt.timedelta(hours=-5))).strftime("%d/%m %I:%M %p")
    video_id = "DRY_RUN" if DRY_RUN else subir(video, guion, publicar_en)

    historial.append({"fecha": dt.date.today().isoformat(), "tema": guion["tema"],
                      "titulo": guion["titulo"], "video_id": video_id})
    HISTORY.write_text(json.dumps(historial, ensure_ascii=False, indent=2), encoding="utf-8")

    narracion = "\n".join(f"> {e['texto']}" for e in guion["escenas"])
    (OUT / "resumen.md").write_text(f"""## {guion['titulo']}

**Se publica solo el {hora_col} (hora Colombia)** — duración {segundos:.0f} s.

- ✅ **Aprobar:** no hagas nada.
- ❌ **Rechazar:** bórralo aquí → https://studio.youtube.com/video/{video_id}/edit
- 👀 Ver: https://youtu.be/{video_id} (o descarga el video en "Artifacts" del run)

### Guion
{narracion}
""", encoding="utf-8")
    (OUT / "titulo.txt").write_text(guion["titulo"], encoding="utf-8")
    print("OK:", video_id)


if __name__ == "__main__":
    main()
