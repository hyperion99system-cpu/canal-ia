"""Genera un YouTube Short de curiosidades y lo programa en YouTube.

Flujo: guion (IA) -> voz (IA) -> clips de stock -> edición con subtítulos -> subida
programada (privado + publishAt). Si no haces nada, se publica solo tras
HORAS_PARA_APROBAR horas. Para rechazarlo, bórralo en YouTube Studio.
"""
import asyncio
import datetime as dt
import json
import math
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
PROMPT = """Eres el guionista de __CANAL__, un canal de YouTube Shorts de __NICHO__,
narrado en __IDIOMA__. Hoy toca la serie: "__SERIE__".

Escribe UN short nuevo en formato PREGUNTA: cada video responde una pregunta curiosa
del tipo "¿Por qué...?", "¿Qué pasaría si...?" o "¿Cómo es posible que...?".
Ejemplo de pregunta: "¿Por qué los calamares lanzan tinta?"

Temas ya publicados (NO repetir ni hacer variaciones cercanas):
__USADOS__

Estructura obligatoria:
1. Escena 1: empieza haciendo LA PREGUNTA en voz alta (gancho de máximo 12 palabras).
2. Escenas del medio: la respuesta explicada con datos concretos, paso a paso, como si se
   lo contaras a un amigo curioso.
3. Penúltima escena: un dato extra todavía más sorprendente ("y lo más loco es que...").
4. Última escena: una pregunta corta que invite a comentar.
NO escribas despedida ni el nombre del canal: el cierre lo agrega el programa.

Reglas:
- Narración total entre __MIN__ y __MAX__ palabras, frases cortas, tono cercano y enérgico.
- Solo datos verificables y ampliamente aceptados por la ciencia o la historia. Nada
  inventado, ni cifras dudosas, ni consejos médicos, ni política, ni personas reales vivas.
- Divide la narración en __EMIN__ a __EMAX__ escenas.
- El texto lo lee una voz sintética, así que escribe para que se pronuncie perfecto:
  * TODOS los números, fechas, porcentajes y unidades con letras
    (ej.: "tres mil kilómetros", "el cincuenta por ciento", "mil novecientos sesenta y nueve").
  * Sin siglas, abreviaturas, símbolos ni palabras en inglés. Si un nombre extranjero es
    imprescindible, usa su forma en español o escríbelo como se pronuncia.
  * Usa comas y puntos para marcar pausas naturales; evita paréntesis, comillas y guiones.

Devuelve SOLO un JSON válido, sin texto extra, con esta forma:
{"tema": "tema corto",
 "titulo": "LA PREGUNTA, empezando con ¿ y terminando con ?, máximo 70 caracteres, sin hashtags",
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


ESQUEMA_REVISION = {
    "type": "object",
    "properties": {
        "aprobado": {"type": "boolean"},
        "problemas": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["aprobado", "problemas"],
    "additionalProperties": False,
}

REVISION = """Eres un verificador de datos muy estricto para un canal educativo de YouTube.
Revisa este guion y responde si TODOS los datos son correctos y ampliamente aceptados.
Marca aprobado=false si hay: datos falsos o dudosos, cifras inventadas o exageradas,
mitos presentados como verdad, consejos médicos, política o personas reales vivas.
Errores de estilo NO cuentan; solo la veracidad. En "problemas" explica cada error en una frase.

Guion:
__GUION__
"""


from animacion import ErrorCalidad  # noqa: E402  (misma clase en los dos módulos)

_VACIAS = set("""a al algo como con de del el en es esta este fue ha la las le lo los mas más mi muy no o
para pero por porque que qué se si sin son su sus te tu un una uno y ya cómo cuál cuando dónde ¿ ?""".split())


def _palabras_clave(texto):
    import unicodedata
    t = unicodedata.normalize("NFD", texto.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return {w for w in re.findall(r"[a-zñ]+", t) if len(w) > 2 and w not in _VACIAS}


def revisar_tema_nuevo(data, historial):
    """Nunca repetir: rechaza el guion si el tema se parece demasiado a uno ya publicado."""
    nuevo = _palabras_clave(f"{data['tema']} {data['titulo']}")
    for h in historial:
        viejo = _palabras_clave(f"{h.get('tema', '')} {h.get('titulo', '')}")
        if not nuevo or not viejo:
            continue
        comun = len(nuevo & viejo) / min(len(nuevo), len(viejo))
        if comun >= 0.6:
            raise ErrorCalidad(f"Tema repetido: se parece a '{h.get('titulo') or h.get('tema')}'")


def serie_de_hoy(historial=None):
    """Le toca a la serie que hace MÁS tiempo no sale (según el historial). Así todas salen parejo.
    Devuelve (serie, turno): turno 0 = mañana, 1 = tarde (hora de Colombia)."""
    ahora = dt.datetime.now(dt.timezone(dt.timedelta(hours=-5)))
    turno = 0 if ahora.hour < 14 else 1
    historial = historial if historial is not None else cargar_historial()
    ultima_vez = {}
    for i, h in enumerate(historial):
        ultima_vez[h.get("serie")] = i
    # nunca salida = -1 (va primero); empate → el orden del núcleo
    serie = min(enumerate(config.SERIES), key=lambda p: (ultima_vez.get(p[1], -1), p[0]))[1]
    return serie, turno


def _pedir_json(client, prompt, esquema):
    msg = client.messages.create(
        model=config.MODELO_GUION,
        max_tokens=16000,
        messages=[{"role": "user", "content": prompt}],
        # output_config.format obliga a la IA a devolver un JSON válido con esta forma exacta.
        output_config={"format": {"type": "json_schema", "schema": esquema}},
    )
    if msg.stop_reason == "refusal":
        raise ErrorCalidad("La IA rechazó la petición.")
    if msg.stop_reason == "max_tokens":
        raise ErrorCalidad("La respuesta de la IA quedó cortada.")
    return json.loads(next(b.text for b in msg.content if b.type == "text"))


def validar_guion(data):
    """Revisión automática del guion. Devuelve la lista de controles pasados."""
    escenas = data.get("escenas") or []
    narracion = " ".join(e["texto"] for e in escenas)
    palabras = len(narracion.split())
    problemas = []
    if not config.ESCENAS_MIN <= len(escenas) <= config.ESCENAS_MAX:
        problemas.append(f"tiene {len(escenas)} escenas (deben ser {config.ESCENAS_MIN} a {config.ESCENAS_MAX})")
    if any(not e["texto"].strip() for e in escenas):
        problemas.append("hay escenas vacías")
    if not config.PALABRAS_MIN * 0.85 <= palabras <= config.PALABRAS_MAX * 1.15:
        problemas.append(f"tiene {palabras} palabras")
    if re.search(r"\d", narracion):
        problemas.append("tiene números escritos con cifras (la voz los lee mal)")
    if re.search(r"[()\[\]{}<>#@&%$/\\*_=+|~^\"]", narracion):
        problemas.append("tiene símbolos que la voz no lee bien")
    titulo = data.get("titulo", "").strip()
    if not titulo.endswith("?") or len(titulo) > 80:
        problemas.append(f"el título no es una pregunta corta: {titulo!r}")
    if config.CANAL.lower() in narracion.lower():
        problemas.append("la IA escribió el cierre del canal (lo agrega el programa)")
    if problemas:
        raise ErrorCalidad("Guion rechazado: " + "; ".join(problemas))
    return [f"Guion: {len(escenas)} escenas, {palabras} palabras, números con letras, título en pregunta"]


def generar_guion(historial, serie):
    import anthropic

    usados = "\n".join(f"- {h['tema']}" for h in historial[-300:]) or "- (ninguno)"
    prompt = (PROMPT.replace("__CANAL__", config.CANAL).replace("__SERIE__", serie)
              .replace("__NICHO__", config.NICHO).replace("__IDIOMA__", config.IDIOMA)
              .replace("__USADOS__", usados).replace("__MIN__", str(config.PALABRAS_MIN))
              .replace("__MAX__", str(config.PALABRAS_MAX))
              .replace("__EMIN__", str(config.ESCENAS_MIN)).replace("__EMAX__", str(config.ESCENAS_MAX)))
    client = anthropic.Anthropic()
    data = _pedir_json(client, prompt, ESQUEMA_GUION)
    controles = validar_guion(data)
    revisar_tema_nuevo(data, historial)
    controles.append("Tema nuevo: no se parece a ninguno publicado")

    if config.VERIFICAR_DATOS:  # segunda IA: verificación de datos
        guion_txt = data["titulo"] + "\n" + "\n".join(e["texto"] for e in data["escenas"])
        rev = _pedir_json(client, REVISION.replace("__GUION__", guion_txt), ESQUEMA_REVISION)
        if not rev["aprobado"]:
            raise ErrorCalidad("La verificación de datos encontró problemas: "
                               + " | ".join(rev["problemas"]))
        controles.append("Datos revisados por una segunda IA: aprobados")
    data["controles"] = controles
    data["serie"] = serie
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
        fin_grupo = inicio + (grupos[i + 1][0][0] if i + 1 < len(grupos) else dur)
        res.append(([(inicio + a, inicio + b, w) for a, b, w in g], fin_grupo))
    return res


def _limpiar(txt):
    return txt.upper().replace("{", "(").replace("}", ")").replace("\\", "")


def escribir_ass(grupos, titulo, path, abajo=False):
    """Subtítulos tipo karaoke: el grupo de palabras se ve completo y la palabra que
    suena se pinta amarilla y más grande. Arriba, el título gancho al inicio."""
    cab = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{config.FUENTE},96,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,8,4,5,70,70,0,1
Style: Gancho,{config.FUENTE},74,&H00000000,&H000000FF,&H0000D4FF,&H0000D4FF,-1,0,0,0,100,100,0,0,3,18,0,8,80,80,230,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lineas = []
    activa = r"{\c&H0000D4FF&\fscx118\fscy118}"  # palabra que suena: amarilla y más grande
    for palabras, fin_grupo in grupos:
        textos = [_limpiar(w) for _, _, w in palabras]
        for j, (ini, _, _) in enumerate(palabras):
            fin = palabras[j + 1][0] if j + 1 < len(palabras) else fin_grupo
            if fin <= ini:
                continue
            partes = [f"{activa}{t}{{\\r}}" if k == j else t for k, t in enumerate(textos)]
            pop = r"{\fscx80\fscy80\t(0,80,\fscx100\fscy100)}" if j == 0 else ""
            lineas.append(f"Dialogue: 0,{t_ass(ini)},{t_ass(fin)},Default,,0,0,0,,{pop}{' '.join(partes)}")
    if titulo:
        gancho = r"{\fad(150,300)\fscx70\fscy70\t(0,150,\fscx100\fscy100)}" + _limpiar(titulo)
        lineas.append(f"Dialogue: 1,{t_ass(0)},{t_ass(config.SEGUNDOS_TITULO)},Gancho,,0,0,0,,{gancho}")
    if abajo:  # en los videos animados los subtítulos van abajo para no tapar a los personajes
        cab = cab.replace("-1,0,0,0,100,100,0,0,1,8,4,5,70,70,0,1", "-1,0,0,0,100,100,0,0,1,8,4,2,70,70,300,1", 1)
    path.write_text(cab + "\n".join(lineas) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- 5. edición
def render_escena(clip, dur, out, acercar=True):
    """Recorta el clip a 9:16 y le aplica un zoom suave (acercar o alejar)."""
    z = config.ZOOM
    avance = f"min(1,t/{dur:.3f})"  # 0 → 1 durante el clip (sin pasarse)
    factor = f"(1+{z}*{avance})" if acercar else f"({1 + z}-{z}*{avance})"
    vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},"
          f"scale=w='trunc({W}*{factor}/2)*2':h=-2:eval=frame,crop={W}:{H},"
          f"setsar=1,format=yuv420p")
    run(["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(clip), "-t", f"{dur:.3f}",
         "-vf", vf, "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", str(out)])


def montar(escenas_mp4, audios, salida, total):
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
    # Barra de progreso amarilla abajo que avanza con el video
    video = (f"color=c=0xFFD400:s={W}x14:r={FPS}:d={total + 1:.2f}[barra];"
             f"[0:v]subtitles=subs.ass[s];"
             f"[s][barra]overlay=x='-W+W*t/{total:.3f}':y=H-14:shortest=1[v];")
    if musica:
        cmd += ["-stream_loop", "-1", "-i", str(random.choice(musica))]
        filtro = (video + f"[2:a]volume={config.VOLUMEN_MUSICA}[m];"
                  f"[1:a][m]amix=inputs=2:duration=first:normalize=0[a]")
    else:
        filtro = video + "[1:a]anull[a]"
    cmd += ["-filter_complex", filtro, "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac",
            "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(salida)]
    run(cmd, cwd=WORK)


def crear_video(guion, salida):
    usados = set()
    escenas_mp4, audios, trozos = [], [], []
    t = 0.0
    n_seg = 0
    # El cierre fijo del canal se agrega SIEMPRE como última escena
    escenas = guion["escenas"] + [{"texto": config.CIERRE, "busqueda_video": config.BUSQUEDA_CIERRE}]
    for i, esc in enumerate(escenas):
        mp3 = WORK / f"a{i}.mp3"
        palabras = generar_voz(esc["texto"], mp3)
        dur = duracion(mp3)
        # Cortes rápidos: varios clips por escena, uno cada ~SEGUNDOS_POR_CLIP
        partes = max(1, math.ceil(dur / config.SEGUNDOS_POR_CLIP - 0.25))
        clip_previo = None
        for k in range(partes):
            clip = WORK / f"c{i}_{k}.mp4"
            try:
                descargar_clip(esc["busqueda_video"], clip, usados)
            except Exception:  # noqa: BLE001 — si no hay más clips, se repite el anterior
                if clip_previo is None:
                    raise
                clip = clip_previo
            seg_mp4 = WORK / f"e{i}_{k}.mp4"
            render_escena(clip, dur / partes, seg_mp4, acercar=(n_seg % 2 == 0))
            escenas_mp4.append(seg_mp4)
            clip_previo = clip
            n_seg += 1
        trozos += trozos_subtitulos(esc["texto"], palabras, t, dur)
        audios.append(mp3)
        t += dur
    escribir_ass(trozos, guion.get("titulo", ""), WORK / "subs.ass")
    montar(escenas_mp4, audios, salida, t)
    return t


def verificar_video(video):
    """Control de calidad del archivo final antes de subirlo."""
    info = json.loads(run(["ffprobe", "-v", "error", "-show_entries",
                           "stream=codec_type,width,height:format=duration,size",
                           "-of", "json", str(video)]))
    tipos = {s["codec_type"]: s for s in info.get("streams", [])}
    seg = float(info["format"]["duration"])
    problemas = []
    v = tipos.get("video", {})
    if (v.get("width"), v.get("height")) != (W, H):
        problemas.append(f"tamaño {v.get('width')}x{v.get('height')} (debe ser {W}x{H})")
    if "audio" not in tipos:
        problemas.append("no tiene audio")
    if not config.DURACION_MIN <= seg <= config.DURACION_MAX:
        problemas.append(f"dura {seg:.0f} s")
    if int(info["format"].get("size", 0)) < 500_000:
        problemas.append("el archivo es demasiado pequeño")
    vol = -99.0
    if "audio" in tipos:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(video), "-af", "volumedetect",
                            "-vn", "-f", "null", "-"], capture_output=True, text=True)
        m = re.search(r"mean_volume:\s*(-?[\d.]+) dB", r.stderr)
        vol = float(m.group(1)) if m else -99.0
        if vol < config.VOLUMEN_MIN_DB:
            problemas.append(f"el audio está casi en silencio ({vol:.0f} dB)")
    if problemas:
        raise ErrorCalidad("Video rechazado: " + "; ".join(problemas))
    return [f"Video: {W}x{H} vertical, {seg:.0f} s, con voz ({vol:.0f} dB)"]


def crear_portada(guion, salida):
    """Portada: un cuadro del primer clip con la pregunta en letras grandes."""
    base = WORK / "portada_base.png"
    fuente = WORK / "anim.mp4" if (WORK / "anim.mp4").exists() else WORK / "e0_0.mp4"
    run(["ffmpeg", "-y", "-ss", "1", "-i", str(fuente), "-frames:v", "1", str(base)])
    pregunta = _limpiar(guion["titulo"])
    ass = WORK / "portada.ass"
    ass.write_text(f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Pregunta,{config.FUENTE},118,&H00FFFFFF,&H000000FF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,10,6,5,70,70,0,1
Style: Marca,{config.FUENTE},64,&H00000000,&H000000FF,&H0000D4FF,&H0000D4FF,-1,0,0,0,100,100,2,0,3,16,0,8,70,70,170,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,0:00:10.00,Pregunta,,0,0,0,,{pregunta}
Dialogue: 1,0:00:00.00,0:00:10.00,Marca,,0,0,0,,{config.CANAL.upper()}
""", encoding="utf-8")
    run(["ffmpeg", "-y", "-i", base.name, "-vf", "eq=brightness=-0.12,subtitles=portada.ass",
         "-frames:v", "1", "-q:v", "3", str(salida.resolve())], cwd=WORK)
    if salida.stat().st_size > 2_000_000:
        raise ErrorCalidad("La portada pesa más de 2 MB")
    return ["Portada creada con la pregunta"]


# ---------------------------------------------------------------- 6. subida
def subir(video, guion, publicar_en, portada=None):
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
    video_id = resp["id"]
    if not video_id:
        raise RuntimeError("YouTube no devolvió el ID del video")

    portada_ok = False
    if portada and portada.exists():
        try:  # la portada nunca debe tumbar la subida
            yt.thumbnails().set(videoId=video_id,
                                media_body=MediaFileUpload(str(portada), mimetype="image/jpeg")).execute()
            portada_ok = True
        except Exception as e:  # noqa: BLE001
            print("No se pudo poner la portada:", e)
    return video_id, portada_ok


# ---------------------------------------------------------------- principal
def un_intento(historial, serie, modo):
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    video = OUT / "short.mp4"
    if modo == "animado":
        import animacion
        yo = sys.modules[__name__]
        guion = animacion.generar(historial, serie, yo)
        print("Serie:", serie, "| Tema:", guion["tema"], "|", guion["titulo"])
        segundos, extra = animacion.crear_video(guion, video, yo)
        guion["controles"] += extra
    else:
        guion = generar_guion(historial, serie)
        print("Serie:", serie, "| Tema:", guion["tema"], "|", guion["titulo"])
        segundos = crear_video(guion, video)
    controles = guion["controles"] + verificar_video(video)
    portada = OUT / "portada.jpg"
    try:
        controles += crear_portada(guion, portada)
    except Exception as e:  # noqa: BLE001 — sin portada igual se puede publicar
        print("Portada no creada:", e)
        portada = None
    print(f"Video listo y verificado: {segundos:.1f} s")
    return guion, video, segundos, controles, portada


def _hoy_colombia():
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=-5))).date().isoformat()


def ya_hecho(historial, turno):
    """True si este turno de hoy ya tiene video (para que los horarios de respaldo no lo repitan)."""
    return any(h.get("fecha") == _hoy_colombia() and h.get("turno") == turno
               and h.get("video_id") not in (None, "subido-a-mano", "DRY_RUN") for h in historial)


def main():
    OUT.mkdir(exist_ok=True)
    historial = cargar_historial()
    serie, turno = serie_de_hoy(historial)
    # GitHub a veces se salta un horario: por eso hay horarios de respaldo. Si este turno ya se hizo,
    # el respaldo no hace nada. (Si lo lanzas a mano con "Run workflow", siempre se hace.)
    if os.environ.get("GITHUB_EVENT_NAME") == "schedule" and ya_hecho(historial, turno):
        print("Este turno ya tiene video hoy: el horario de respaldo no hace nada.")
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
                f.write("saltar=si\n")
        return
    ultimo_error = None
    # Primero 3 intentos animados; si ninguno pasa los controles y está activado el respaldo,
    # 1 intento con clips de stock. Si nada pasa, NO se sube nada.
    modos = [config.MODO] * 3
    if config.MODO == "animado" and config.RESPALDO_STOCK:
        modos.append("stock")
    for intento, modo in enumerate(modos, 1):
        try:
            guion, video, segundos, controles, portada = un_intento(historial, serie, modo)
            if modo != config.MODO:
                controles.append("Hecho con clips de stock (la animación no pasó los controles)")
            break
        except Exception as e:  # noqa: BLE001
            ultimo_error = e
            print(f"Intento {intento} ({modo}) falló: {e}")
            time.sleep(10)
    else:
        raise SystemExit(f"No se pudo generar el short: {ultimo_error}")

    publicar_en = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=config.HORAS_PARA_APROBAR)
    hora_col = publicar_en.astimezone(dt.timezone(dt.timedelta(hours=-5))).strftime("%d/%m %I:%M %p")
    if DRY_RUN:
        video_id, portada_ok = "DRY_RUN", False
    else:
        video_id, portada_ok = subir(video, guion, publicar_en, portada)
    avisos = []
    controles.append("Subido a YouTube y programado" if not DRY_RUN else "Prueba (no se subió)")
    if portada_ok:
        controles.append("Portada puesta en YouTube")
    else:
        avisos.append("Portada no aceptada por YouTube (se usa el cuadro automático)")

    historial.append({"fecha": _hoy_colombia(), "turno": turno, "serie": serie,
                      "tema": guion["tema"], "titulo": guion["titulo"], "video_id": video_id,
                      "frases": guion.get("frases")})
    HISTORY.write_text(json.dumps(historial, ensure_ascii=False, indent=2), encoding="utf-8")

    narracion = "\n".join(f"> {e['texto']}" for e in guion["escenas"]) + f"\n> {config.CIERRE}"
    checklist = "\n".join([f"- ✅ {c}" for c in controles] + [f"- ⚠️ {a}" for a in avisos])
    (OUT / "resumen.md").write_text(f"""## {guion['titulo']}
Serie: **{serie}** · {"mañana" if turno == 0 else "tarde"}

**Se publica solo el {hora_col} (hora Colombia)** — duración {segundos:.0f} s.

- ✅ **Aprobar:** no hagas nada.
- ❌ **Rechazar:** bórralo aquí → https://studio.youtube.com/video/{video_id}/edit
- 👀 Ver: https://youtu.be/{video_id} (o descarga el video y la portada en "Artifacts" del run)

### Control de calidad
{checklist}

### Guion
{narracion}
""", encoding="utf-8")
    (OUT / "titulo.txt").write_text(guion["titulo"], encoding="utf-8")
    print("OK:", video_id)


if __name__ == "__main__":
    main()
