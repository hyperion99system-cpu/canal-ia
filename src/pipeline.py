"""Genera un YouTube Short de curiosidades y lo programa en YouTube.

Flujo: guion (IA) -> voz (IA) -> clips de stock -> edición con subtítulos -> subida
pública inmediata (config.PUBLICAR_YA) o programada (privado + publishAt tras
HORAS_PARA_APROBAR horas). Para quitar un video, bórralo en YouTube Studio.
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
SFX_DIR = ROOT / "sfx"
AUDIO_EXT = (".mp3", ".wav", ".m4a", ".ogg")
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
1. Escena 1: arranca con una exclamación corta (¡pum!, ¡crack!) y LA PREGUNTA en voz alta (máximo 12 palabras).
   Cada escena es corta: una frase de máximo 12 palabras.
2. Escenas del medio: la respuesta explicada con datos concretos, paso a paso, como si se
   lo contaras a un amigo curioso.
3. Penúltima escena: un dato extra todavía más sorprendente ("y lo más loco es que...").
4. Última escena: una pregunta corta que invite a comentar.
NO escribas despedida ni el nombre del canal: el cierre lo agrega el programa.

Reglas:
- Narración total entre __MIN__ y __MAX__ palabras, frases cortas, tono cercano y enérgico.
- Solo datos verificables y ampliamente aceptados por la ciencia o la historia. Nada
  inventado, ni cifras dudosas, ni consejos médicos, ni política, ni acusaciones contra personas
  reales vivas. Usa SOLO los datos de la investigación verificada que va al final de la lista de temas.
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
mitos presentados como verdad, consejos médicos, política, o acusaciones o burlas contra una
persona real viva. (Contar hechos históricos documentados de empresas o personajes públicos SÍ
está permitido.) Las analogías, chistes y diálogos de los personajes animados son recursos para
explicar, no datos: no cuentan como error mientras no cambien el dato real.
Errores de estilo NO cuentan; solo la veracidad. En "problemas" explica cada error en una frase.
__INVESTIGACION__
Guion:
__GUION__
"""


# ---------------------------------------------------------------- 0. investigación (fase 1 del video)
# Antes de escribir, la IA busca la historia en internet y comprueba cada dato en varias fuentes.
PROMPT_INVESTIGACION = """Eres el investigador de __CANAL__, un canal de YouTube Shorts de __NICHO__.
__PEDIDO__

Busca en internet y comprueba la historia antes de dar nada por bueno:
- Cada dato tiene que aparecer en AL MENOS DOS fuentes independientes (sitios web distintos) y fiables:
  enciclopedias, universidades, museos, agencias científicas, organismos oficiales o medios serios.
- Descarta lo que solo aparezca en una fuente o en páginas de curiosidades sin respaldo.
- Busca el detalle concreto que hace la historia increíble (la paradoja, el giro, la consecuencia).
- Nada de consejos médicos, política ni acusaciones contra personas reales vivas.

Temas ya publicados (PROHIBIDO repetirlos o hacer variaciones cercanas):
__USADOS__

Termina con tus notas: el tema, la historia en 4 a 6 frases, y entre 4 y 8 datos, cada uno con las
direcciones web exactas (URL completas) de las fuentes donde lo comprobaste."""

PROMPT_ORDENAR = """Pasa estas notas de investigación a JSON. Copia las URL tal cual aparecen; no inventes
ninguna. Si un dato no tiene al menos dos URL de sitios distintos, déjalo fuera.

Notas:
__NOTAS__"""

ESQUEMA_INVESTIGACION = {
    "type": "object",
    "properties": {
        "tema": {"type": "string"},
        "resumen": {"type": "string"},
        "datos": {"type": "array", "items": {
            "type": "object",
            "properties": {"dato": {"type": "string"},
                           "fuentes": {"type": "array", "items": {"type": "string"}}},
            "required": ["dato", "fuentes"], "additionalProperties": False}},
    },
    "required": ["tema", "resumen", "datos"],
    "additionalProperties": False,
}


from animacion import ErrorCalidad, anotar_uso, USO, coste_usd  # noqa: E402,F401  (misma clase en los dos módulos)


def _url_limpia(url):
    url = url.strip().split("#")[0].rstrip("/").lower()
    return re.sub(r"^https?://(www\.)?", "", url)


def _dominio(url):
    return _url_limpia(url).split("/")[0]


def _urls_vistas(msg):
    """Todas las URL que la búsqueda web devolvió de verdad (para no aceptar fuentes inventadas)."""
    vistas = set()
    for b in msg.content:
        contenido = getattr(b, "content", None)
        if b.type == "web_search_tool_result" and isinstance(contenido, list):
            vistas |= {_url_limpia(r.url) for r in contenido if getattr(r, "url", None)}
        elif b.type == "web_fetch_tool_result" and getattr(contenido, "url", None):
            vistas.add(_url_limpia(contenido.url))
        for c in getattr(b, "citations", None) or []:
            if getattr(c, "url", None):
                vistas.add(_url_limpia(c.url))
    return vistas


def investigar(client, serie, usados, historial):
    """Fase 1: busca la historia en internet y se queda solo con los datos que están en 2+ fuentes.
    Devuelve (investigacion, controles)."""
    idea = os.environ.get("IDEA", "").strip()
    if idea:
        pedido = (f"El dueño del canal pidió este tema o referencia: «{idea}». Si es un enlace, léelo primero "
                  "y usa esa historia, pero compruébala en otras fuentes. Si es una idea, encuentra la historia "
                  "real más sorprendente sobre ella.")
    else:
        pedido = (f"Hoy toca la serie «{serie}». Encuentra UNA historia o un dato real, sorprendente y poco "
                  "conocido que encaje en la serie y que se pueda contar en cuarenta segundos.")
    prompt = (PROMPT_INVESTIGACION.replace("__CANAL__", config.CANAL).replace("__NICHO__", config.NICHO)
              .replace("__PEDIDO__", pedido).replace("__USADOS__", usados))
    tools = [{"type": "web_search_20260209", "name": "web_search", "max_uses": config.MAX_BUSQUEDAS}]
    if re.match(r"https?://", idea):
        tools.append({"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": 3})
    mensajes = [{"role": "user", "content": prompt}]
    vistas, notas = set(), []
    for _ in range(5):  # la búsqueda puede pausarse (pause_turn): se continúa donde quedó
        with client.messages.stream(model=config.MODELO_GUION, max_tokens=32000,
                                    tools=tools, messages=mensajes) as stream:
            msg = stream.get_final_message()
        anotar_uso(msg)
        vistas |= _urls_vistas(msg)
        notas += [b.text for b in msg.content if b.type == "text"]
        if msg.stop_reason != "pause_turn":
            break
        mensajes = [mensajes[0], {"role": "assistant", "content": msg.content}]
    if msg.stop_reason == "refusal":
        raise ErrorCalidad("La IA rechazó la investigación.")
    if not vistas:
        raise ErrorCalidad("La investigación no encontró fuentes en internet.")

    inv = _pedir_json(client, PROMPT_ORDENAR.replace("__NOTAS__", "\n".join(notas)), ESQUEMA_INVESTIGACION)
    # Solo sobreviven los datos con 2+ fuentes de sitios distintos que la búsqueda devolvió de verdad.
    buenos = []
    for d in inv["datos"]:
        reales = [u for u in d["fuentes"] if _url_limpia(u) in vistas]
        if len({_dominio(u) for u in reales}) >= 2:
            buenos.append({"dato": d["dato"], "fuentes": reales})
    if len(buenos) < 3:
        raise ErrorCalidad(f"Solo {len(buenos)} datos tienen dos fuentes reales (hacen falta 3 o más).")
    inv["datos"] = buenos
    inv["idea"] = idea or None
    fuentes = sorted({u for d in buenos for u in d["fuentes"]})
    inv["fuentes"] = fuentes
    revisar_tema_nuevo({"tema": inv["tema"], "titulo": ""}, historial)  # si ya salió, mejor saberlo ya
    return inv, [f"Investigación en internet: {len(buenos)} datos comprobados en 2+ fuentes "
                 f"({len(fuentes)} fuentes)" + (f" · idea pedida: «{idea}»" if idea else "")]


PROMPT_REPARAR = """Eres el guionista de __CANAL__. Un verificador de datos encontró estos problemas en el guion:
__PROBLEMAS__

Datos comprobados en internet (los ÚNICOS que el guion puede afirmar):
__DATOS__

Guion actual (una línea por escena):
__ESCENAS__

Corrige SOLO lo necesario para que cada afirmación diga exactamente lo que dicen los datos comprobados
(si un detalle no está en los datos, quítalo o dilo de forma que no afirme nada falso). Mantén:
- el MISMO número de escenas y el mismo orden; cada escena sigue siendo una frase corta;
- el título igual (solo cámbialo si el problema está en el título) y con el mismo formato: si era una
  pregunta, sigue siendo una pregunta que empieza con ¿ y termina con ?;
- tal cual las frases fijas que ya tenga (la del gancho con el nombre del protagonista, la que empieza
  el giro y la pregunta final), el tono y los nombres de los personajes;
- todos los números con letras, sin símbolos, paréntesis ni comillas.
Devuelve el título (corregido si hacía falta) y el texto de cada escena."""

ESQUEMA_REPARAR = {
    "type": "object",
    "properties": {"titulo": {"type": "string"}, "textos": {"type": "array", "items": {"type": "string"}}},
    "required": ["titulo", "textos"], "additionalProperties": False,
}


def verificar_y_reparar(client, data, inv, revalidar=None, intentos=2):
    """Verifica los datos; si hay problemas, la IA corrige esas frases (en vez de tirar todo el trabajo
    y volver a investigar) y se verifica otra vez. revalidar(data) repite los controles del guion."""
    for k in range(intentos + 1):
        try:
            control = verificar_datos(client, data, inv)
            return control + (f" (tras {k} corrección{'es' if k > 1 else ''})" if k else "")
        except ErrorCalidad as e:
            if k == intentos:
                raise
            problemas = str(e).split(":", 1)[-1].strip()
            print(f"Verificación: problemas encontrados, la IA corrige el guion ({k + 1}/{intentos}): {problemas[:200]}")
            datos = "\n".join(f"- {d['dato']}" for d in inv["datos"])
            escenas = "\n".join(f"{i + 1}. {e['texto']}" for i, e in enumerate(data["escenas"]))
            arreglo = _pedir_json(client, PROMPT_REPARAR.replace("__CANAL__", config.CANAL)
                                  .replace("__PROBLEMAS__", problemas).replace("__DATOS__", datos)
                                  .replace("__ESCENAS__", escenas), ESQUEMA_REPARAR)
            if len(arreglo["textos"]) != len(data["escenas"]):
                raise ErrorCalidad("La corrección cambió el número de escenas") from e
            titulo_antes = data["titulo"]
            data["titulo"] = arreglo["titulo"].strip() or titulo_antes
            for esc, txt in zip(data["escenas"], arreglo["textos"]):
                esc["texto"] = txt.strip()
            try:
                validar_guion(data)      # largo, números con letras, título...
            except ErrorCalidad:
                if data["titulo"] == titulo_antes:
                    raise
                data["titulo"] = titulo_antes  # si el título corregido rompe las reglas, se deja el de antes
                validar_guion(data)
            if revalidar:
                revalidar(data)          # frases del día, plan de animación...


def verificar_datos(client, data, inv):
    """Segunda IA: comprueba el guion contra la investigación con fuentes."""
    guion_txt = data["titulo"] + "\n" + "\n".join(e["texto"] for e in data["escenas"])
    datos = "\n".join(f"- {d['dato']} (fuentes: {', '.join(d['fuentes'])})" for d in inv["datos"])
    extra = ("\nDatos ya comprobados en internet, con sus fuentes. El guion SOLO puede afirmar cosas que estén "
             f"aquí o que sean conocimiento general indiscutible; marca como problema cualquier otro dato:\n{datos}\n")
    rev = _pedir_json(client, REVISION.replace("__INVESTIGACION__", extra).replace("__GUION__", guion_txt),
                      ESQUEMA_REVISION)
    if not rev["aprobado"]:
        raise ErrorCalidad("La verificación de datos encontró problemas: " + " | ".join(rev["problemas"]))
    return "Datos revisados por una segunda IA contra las fuentes: aprobados"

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
    Devuelve (serie, turno): turno 0 = mañana, 1 = mediodía, 2 = tarde (hora de Colombia)."""
    ahora = dt.datetime.now(dt.timezone(dt.timedelta(hours=-5)))
    turno = 0 if ahora.hour < 11 else 1 if ahora.hour < 16 else 2
    historial = historial if historial is not None else cargar_historial()
    ultima_vez = {}
    for i, h in enumerate(historial):
        ultima_vez[h.get("serie")] = i
    # nunca salida = -1 (va primero); empate → el orden del núcleo
    serie = min(enumerate(config.SERIES), key=lambda p: (ultima_vez.get(p[1], -1), p[0]))[1]
    return serie, turno


def _pedir_json(client, prompt, esquema):
    # Con streaming se puede dar más espacio (32.000) sin que la petición caduque: con 16.000 el plan
    # de animación de 12 escenas a veces quedaba cortado. Solo se cobra lo que de verdad se escribe.
    with client.messages.stream(
        model=config.MODELO_GUION,
        max_tokens=32000,
        messages=[{"role": "user", "content": prompt}],
        # output_config.format obliga a la IA a devolver un JSON válido con esta forma exacta.
        output_config={"format": {"type": "json_schema", "schema": esquema}},
    ) as stream:
        msg = stream.get_final_message()
    anotar_uso(msg)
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
    paradoja = (data.get("variante") or {}).get("gancho") == "paradoja"
    if len(titulo) > 80 or (not paradoja and not titulo.endswith("?")):
        problemas.append(f"el título no es una pregunta corta: {titulo!r}" if not paradoja
                         else f"el título es demasiado largo: {titulo!r}")
    if config.CANAL.lower() in narracion.lower():
        problemas.append("la IA escribió el cierre del canal (lo agrega el programa)")
    if problemas:
        raise ErrorCalidad("Guion rechazado: " + "; ".join(problemas))
    return [f"Guion: {len(escenas)} escenas, {palabras} palabras, números con letras, "
            + ("título con la paradoja" if paradoja else "título en pregunta")]


def generar_guion(historial, serie):
    import anthropic

    from animacion import texto_investigacion

    usados = "\n".join(f"- {h['tema']}" for h in historial[-300:]) or "- (ninguno)"
    client = anthropic.Anthropic()
    inv, controles = investigar(client, serie, usados, historial)
    prompt = (PROMPT.replace("__CANAL__", config.CANAL).replace("__SERIE__", serie)
              .replace("__NICHO__", config.NICHO).replace("__IDIOMA__", config.IDIOMA)
              .replace("__USADOS__", usados + "\n\n" + texto_investigacion(inv))
              .replace("__MIN__", str(config.PALABRAS_MIN))
              .replace("__MAX__", str(config.PALABRAS_MAX))
              .replace("__EMIN__", str(config.ESCENAS_MIN)).replace("__EMAX__", str(config.ESCENAS_MAX)))
    data = _pedir_json(client, prompt, ESQUEMA_GUION)
    data["investigacion"] = inv
    controles += validar_guion(data)
    revisar_tema_nuevo(data, historial)
    controles.append("Tema nuevo: no se parece a ninguno publicado")

    if config.VERIFICAR_DATOS:  # segunda IA: verificación de datos contra las fuentes (y corrección)
        controles.append(verificar_y_reparar(client, data, inv))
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


# ---- Cartesia (voz más natural, de pago: 5 $/mes). Documentación: docs.cartesia.ai (TTS por SSE).
CARTESIA_URL = "https://api.cartesia.ai"
CARTESIA_VERSION = "2026-08-14"
# caida: motivo si Cartesia falló (desde ahí se usa la voz gratis); usada: Cartesia ya habló en este video
VOZ_ESTADO = {"caida": None, "usada": False, "nombre": None}


def _cartesia_hdr():
    return {"Authorization": f"Bearer {os.environ['CARTESIA_API_KEY']}",
            "Cartesia-Version": CARTESIA_VERSION, "Content-Type": "application/json"}


def voz_cartesia():
    """La voz de Cartesia: la de config.CARTESIA_VOZ o, si está vacía, la mejor masculina en español
    (prefiere el acento de config.CARTESIA_ACENTO, nativa). Devuelve (id, nombre)."""
    if config.CARTESIA_VOZ:
        return config.CARTESIA_VOZ, config.CARTESIA_VOZ
    if not VOZ_ESTADO.get("id"):
        r = requests.get(f"{CARTESIA_URL}/voices", headers=_cartesia_hdr(), timeout=30,
                         params={"language": "es", "gender": "masculine", "limit": 100})
        r.raise_for_status()
        voces = r.json().get("data") or []
        if not voces:
            raise RuntimeError("Cartesia no tiene voces masculinas en español")
        pref = config.CARTESIA_ACENTO.lower()

        def orden(v):
            ac = [(a.get("locale") or "").replace("_", "-").lower() for a in v.get("accents") or []]
            nat = [(a.get("locale") or "").replace("_", "-").lower() for a in v.get("accents") or [] if a.get("is_native")]
            return (not any(x.startswith(pref) for x in nat), not any(x.startswith(pref) for x in ac), v.get("name", ""))
        v = sorted(voces, key=orden)[0]
        VOZ_ESTADO["id"], VOZ_ESTADO["nombre"] = v["id"], v.get("name") or v["id"]
    return VOZ_ESTADO["id"], VOZ_ESTADO["nombre"]


def _tts_cartesia(texto, mp3):
    import base64
    import wave

    vid, _ = voz_cartesia()
    body = {"model_id": config.CARTESIA_MODELO, "transcript": texto, "voice": vid, "language": "es",
            "output_format": {"container": "raw", "encoding": "pcm_s16le", "sample_rate": 44100},
            "add_timestamps": True, "generation_config": {"speed": config.VELOCIDAD}}
    r = requests.post(f"{CARTESIA_URL}/tts/sse", headers=_cartesia_hdr(), json=body, stream=True, timeout=180)
    if r.status_code >= 400:
        raise RuntimeError(f"Cartesia {r.status_code}: {r.text[:300]}")
    audio, palabras = bytearray(), []
    for linea in r.iter_lines(decode_unicode=True):
        if not linea or not linea.startswith("data:"):
            continue
        ev = json.loads(linea[5:].strip())
        tipo = ev.get("type")
        if tipo == "chunk":
            audio += base64.b64decode(ev["data"])
        elif tipo == "timestamps":
            wt = ev.get("word_timestamps") or {}
            palabras += [(float(s), float(e), w) for w, s, e in zip(wt.get("words", []), wt.get("start", []), wt.get("end", []))]
        elif tipo == "error":
            raise RuntimeError(f"Cartesia {ev.get('status_code')}: {ev.get('title')} - {ev.get('message')}")
        elif tipo == "done":
            break
    if not audio:
        raise RuntimeError("Cartesia no devolvió audio")
    canales = 1
    if palabras and len(audio) / 88200 > 1.8 * palabras[-1][1] + 1:  # por si llegara en estéreo
        canales = 2
    wav = pathlib.Path(mp3).with_suffix(".wav")
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(canales)
        w.setsampwidth(2)
        w.setframerate(44100)
        w.writeframes(bytes(audio))
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-codec:a", "libmp3lame", "-b:a", "192k", str(mp3)])
    return palabras


def generar_voz(texto, mp3):
    """Cartesia si hay CARTESIA_API_KEY y no ha fallado; si no, la voz gratis de Microsoft.
    Las dos van a config.VELOCIDAD (1,2 = 20 % más rápido) y devuelven el tiempo de cada palabra."""
    if os.environ.get("CARTESIA_API_KEY") and not VOZ_ESTADO["caida"]:
        try:
            palabras = _tts_cartesia(texto, mp3)
            VOZ_ESTADO["usada"] = True
            return palabras
        except Exception as e:  # noqa: BLE001 — sin saldo o caída: el canal sigue con la voz gratis
            VOZ_ESTADO["caida"] = str(e)[:200]
            print("Cartesia falló, desde ahora se usa la voz gratis:", e)
            if VOZ_ESTADO["usada"]:  # no mezclar dos voces en el mismo video: se rehace entero
                raise ErrorCalidad("Cartesia falló a mitad del video; se rehace con la voz gratis")
    return asyncio.run(_tts(texto, mp3))


def texto_voz():
    v = f"{config.VELOCIDAD:.2f}".rstrip("0").rstrip(".").replace(".", ",")
    if os.environ.get("CARTESIA_API_KEY") and not VOZ_ESTADO["caida"] and VOZ_ESTADO["usada"]:
        return f"Voz: Cartesia «{VOZ_ESTADO['nombre']}» a {v}x"
    motivo = f" (Cartesia falló: {VOZ_ESTADO['caida']})" if VOZ_ESTADO["caida"] else ""
    return f"Voz: gratis de Microsoft ({config.VOZ}) a {v}x{motivo}"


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
    """Devuelve [(ini, fin, texto)] en grupos cortos (config.PALABRAS_POR_SUBTITULO)."""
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
        if len(actual) == config.PALABRAS_POR_SUBTITULO or re.search(r"[.,;:!?¿¡]$", p[2]):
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


def _audios(carpeta):
    return sorted(p for p in carpeta.rglob("*") if p.suffix.lower() in AUDIO_EXT) if carpeta.exists() else []


def elegir_musica(mood=None):
    """Música del ánimo pedido (music/chill, music/tension...); si no hay, cualquiera de music/."""
    if mood and _audios(MUSIC_DIR / mood):
        return random.choice(_audios(MUSIC_DIR / mood))
    todas = _audios(MUSIC_DIR)
    return random.choice(todas) if todas else None


def archivo_sfx(tipo):
    """sfx/<tipo>*.mp3 (p. ej. sfx/whoosh_1.mp3, sfx/whoosh_2.wav): elige uno al azar."""
    base = "riser" if tipo == "riser_fin" else tipo
    opciones = [p for p in _audios(SFX_DIR) if p.stem.lower().startswith(base)]
    if base == "pop":  # que "pop" no agarre los "suction_pop"
        opciones = [p for p in opciones if not p.stem.lower().startswith("suction")]
    return random.choice(opciones) if opciones else None


def montar(escenas_mp4, audios, salida, total, sfx=None, mood=None):
    """Une video + voz + música (que baja sola cuando habla la voz) + efectos de sonido.
    sfx: lista de (segundo, tipo, volumen). "riser_fin" = un riser que TERMINA en ese segundo."""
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

    cmd = ["ffmpeg", "-y", "-i", "video.mp4", "-i", "voz.wav"]
    # Barra de progreso amarilla abajo que avanza con el video
    filtros = [f"color=c=0xFFD400:s={W}x14:r={FPS}:d={total + 1:.2f}[barra]",
               "[0:v]subtitles=subs.ass[s]",
               f"[s][barra]overlay=x='-W+W*t/{total:.3f}':y=H-14:shortest=1[v]",
               "[1:a]aformat=sample_rates=44100:channel_layouts=stereo,asplit=2[voz][vozsc]"]
    capas, idx = ["[voz]"], 2
    for k, (seg, tipo, vol) in enumerate(sfx or []):
        archivo = archivo_sfx(tipo)
        if not archivo or vol <= 0:
            continue
        largo = duracion(archivo)
        if tipo == "riser_fin":
            seg -= largo
        seg = max(0.0, seg)
        recorte = min(largo, 2.5 if tipo == "boom" else 3.0)
        ms = int(seg * 1000)
        cmd += ["-i", str(archivo)]
        filtros.append(f"[{idx}:a]aformat=sample_rates=44100:channel_layouts=stereo,atrim=0:{recorte:.2f},"
                       f"afade=t=out:st={max(0, recorte - 0.3):.2f}:d=0.3,volume={vol},adelay={ms}|{ms}[fx{k}]")
        capas.append(f"[fx{k}]")
        idx += 1
    musica = elegir_musica(mood)
    if musica:
        largo = duracion(musica)
        inicio = random.uniform(0, largo - total - 2) if largo > total + 8 else 0.0  # cada video arranca en otro punto
        cmd += ["-stream_loop", "-1", "-ss", f"{inicio:.2f}", "-i", str(musica)]
        filtros += [f"[{idx}:a]aformat=sample_rates=44100:channel_layouts=stereo,volume={config.VOLUMEN_MUSICA},"
                    f"atrim=0:{total:.2f},afade=t=in:d=0.4,afade=t=out:st={max(0, total - 1.5):.2f}:d=1.5[m]",
                    "[m][vozsc]sidechaincompress=threshold=0.03:ratio=5:attack=15:release=350[md]"]
        capas.append("[md]")
    else:
        filtros.append("[vozsc]anullsink")
    filtros.append(f"{''.join(capas)}amix=inputs={len(capas)}:duration=first:normalize=0,"
                   "alimiter=limit=0.95[a]")
    cmd += ["-filter_complex", ";".join(filtros), "-map", "[v]", "-map", "[a]",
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
    # sonido en modo stock: golpe al inicio y una transición cada 2 escenas (alternando)
    eventos, inicio, tipos = [(0.0, "boom", 0.7)], 0.0, ["whoosh", "swoosh"]
    for i, a in enumerate(audios[:-1]):
        inicio += duracion(a)
        if i % 2 == 1 and i < len(audios) - 2:
            eventos.append((inicio - 0.2, tipos[(i // 2) % 2], 0.4))
    montar(escenas_mp4, audios, salida, t, sfx=eventos)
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
    # el primer video que exista: animación 2D, animación 3D o primer clip de stock
    fuente = next((WORK / n for n in ("anim.mp4", "anim3d.mp4", "e0_0.mp4") if (WORK / n).exists()), WORK / "e0_0.mp4")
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
    fuentes = (guion.get("investigacion") or {}).get("fuentes") or []
    texto_fuentes = ("\n\nFuentes:\n" + "\n".join(f"- {u}" for u in fuentes[:8])) if fuentes else ""
    descripcion = f"{guion['descripcion']}{texto_fuentes}\n\n{config.HASHTAGS}"
    descripcion = descripcion.replace("<", "").replace(">", "")[:4900]  # YouTube no acepta < > y máx. 5000
    body = {
        "snippet": {
            "title": titulo,
            "description": descripcion,
            "tags": guion.get("tags", [])[:15],
            "categoryId": config.CATEGORIA,
            "defaultLanguage": "es",
            "defaultAudioLanguage": "es",
        },
        "status": ({"privacyStatus": "public", "selfDeclaredMadeForKids": False} if config.PUBLICAR_YA else {
            "privacyStatus": "private",
            "publishAt": publicar_en.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "selfDeclaredMadeForKids": False,
        }),
    }
    media = MediaFileUpload(str(video), mimetype="video/mp4", chunksize=-1, resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    video_id = resp["id"]
    if not video_id:
        raise RuntimeError("YouTube no devolvió el ID del video")

    # portada_ok: True si quedó puesta; si no, un texto con el motivo
    portada_ok = "no se pudo crear la portada"
    if portada and portada.exists():
        try:  # la portada nunca debe tumbar la subida
            yt.thumbnails().set(videoId=video_id,
                                media_body=MediaFileUpload(str(portada), mimetype="image/jpeg")).execute()
            portada_ok = True
        except Exception as e:  # noqa: BLE001
            print("No se pudo poner la portada:", e)
            motivo = str(e)
            if "403" in motivo or "forbidden" in motivo.lower() or "permission" in motivo.lower():
                motivo = ("YouTube no deja poner portadas: verifica el canal con tu teléfono "
                          "en youtube.com/verify")
            portada_ok = motivo[:200]
    return video_id, portada_ok


# ---------------------------------------------------------------- principal
def un_intento(historial, serie, modo):
    VOZ_ESTADO["usada"] = False
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    video = OUT / "short.mp4"
    if modo == "3d":
        import tres_d
        yo = sys.modules[__name__]
        guion = tres_d.generar(historial, serie, yo)
        print("Serie:", serie, "| Tema:", guion["tema"], "|", guion["titulo"], "| 3D")
        segundos, extra = tres_d.crear_video(guion, video, yo)
        guion["controles"] += extra
    elif modo == "animado":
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


def _dia_pacifico(momento=None):
    """La cuota de YouTube se reinicia a medianoche de California."""
    momento = momento or dt.datetime.now(dt.timezone.utc)
    try:
        from zoneinfo import ZoneInfo
        return momento.astimezone(ZoneInfo("America/Los_Angeles")).date().isoformat()
    except Exception:  # noqa: BLE001
        return (momento - dt.timedelta(hours=8)).date().isoformat()


def subidas_hoy(historial):
    n = 0
    for h in historial:
        if h.get("video_id") in (None, "DRY_RUN", "subido-a-mano"):
            continue
        if h.get("subido_utc"):
            if _dia_pacifico(dt.datetime.fromisoformat(h["subido_utc"])) == _dia_pacifico():
                n += 1
        elif h.get("fecha") == _hoy_colombia():  # registros viejos sin hora: se cuentan si son de hoy
            n += 1
    return n


def hora_de_publicar(historial):
    """Al menos HORAS_PARA_APROBAR desde ahora y HORAS_ENTRE_VIDEOS después del último programado."""
    ahora = dt.datetime.now(dt.timezone.utc)
    if config.PUBLICAR_YA:  # se publica en cuanto está listo
        return ahora.replace(microsecond=0)
    t = ahora + dt.timedelta(hours=config.HORAS_PARA_APROBAR)
    previas = [dt.datetime.fromisoformat(h["publica_utc"]) for h in historial if h.get("publica_utc")]
    if previas:
        t = max(t, max(previas) + dt.timedelta(hours=config.HORAS_ENTRE_VIDEOS))
    return t.replace(second=0, microsecond=0)


class SinRecursos(RuntimeError):
    """Se acabó algo que no vuelve hasta mañana o hasta recargar (cuota de YouTube, saldo de la API)."""


def _es_falta_de_recursos(e):
    t = str(e).lower()
    return any(s in t for s in ("quotaexceeded", "uploadlimitexceeded", "quota", "credit balance",
                                "insufficient", "billing"))


def _publicar_en_github(titulo):
    """En la cola: guarda el historial y crea el aviso después de CADA video (no al final)."""
    if not os.environ.get("GITHUB_ACTIONS"):
        return
    cmds = [["git", "add", "history.json"], ["git", "commit", "-q", "-m", f"Short {_hoy_colombia()}"]]
    for c in cmds:
        subprocess.run(c, cwd=ROOT)
    for _ in range(3):  # si alguien subió algo a main mientras tanto, primero se trae
        if subprocess.run(["git", "pull", "--rebase", "-q", "origin", "main"], cwd=ROOT).returncode == 0 and \
                subprocess.run(["git", "push", "-q"], cwd=ROOT).returncode == 0:
            break
        time.sleep(5)
    subprocess.run(["gh", "issue", "create", "--title", (f"🎬 Publicado: {titulo}" if config.PUBLICAR_YA else f"🎬 Revisar short: {titulo}"),
                    "--body-file", str(OUT / "resumen.md")], cwd=ROOT)


def main():
    OUT.mkdir(exist_ok=True)
    if os.environ.get("COLA") != "1":
        return un_video(cargar_historial())
    # ---- COLA: videos seguidos hasta acabar recursos
    inicio, hechos, fallos, motivo = time.time(), 0, 0, "?"
    while True:
        historial = cargar_historial()
        if subidas_hoy(historial) >= config.MAX_SUBIDAS_DIA:
            motivo = f"cuota de YouTube de hoy llena ({config.MAX_SUBIDAS_DIA} subidas)"
            break
        if (time.time() - inicio) / 60 > config.MINUTOS_MAX_COLA:
            motivo = "tiempo máximo de esta ejecución (sigue en el próximo horario)"
            break
        try:
            titulo = un_video(historial)
            _publicar_en_github(titulo)
            hechos, fallos = hechos + 1, 0
            os.environ.pop("IDEA", None)  # la idea pedida a mano es solo para el primer video
        except SinRecursos as e:
            motivo = f"sin recursos: {e}"
            break
        except Exception as e:  # noqa: BLE001
            fallos += 1
            print(f"Video falló ({fallos} seguidos): {e}")
            if fallos >= config.FALLOS_SEGUIDOS_MAX:
                motivo = f"{fallos} videos seguidos fallaron: {e}"
                break
    print(f"COLA TERMINADA: {hechos} videos hechos. Motivo: {motivo}")
    if hechos == 0 and not motivo.startswith("cuota"):
        raise SystemExit(f"No se hizo ningún video: {motivo}")


def un_video(historial):
    """Hace, sube y documenta UN short. Devuelve su título."""
    from animacion import reiniciar_coste
    reiniciar_coste()
    VOZ_ESTADO["usada"] = False
    serie, turno = serie_de_hoy(historial)
    ultimo_error = None
    # Primero 3 intentos animados; si ninguno pasa los controles y está activado el respaldo,
    # 1 intento con clips de stock. Si nada pasa, NO se sube nada.
    # 3D: 2 intentos en 3D y, si no salen, 1 en 2D (el canal nunca se para). 2D: 3 intentos.
    modos = ["3d", "3d", "animado"] if config.MODO == "3d" else [config.MODO] * 3
    if config.MODO in ("animado", "3d") and config.RESPALDO_STOCK:
        modos.append("stock")
    for intento, modo in enumerate(modos, 1):
        try:
            guion, video, segundos, controles, portada = un_intento(historial, serie, modo)
            if modo == "stock" and config.MODO != "stock":
                controles.append("Hecho con clips de stock (la animación no pasó los controles)")
            elif modo == "animado" and config.MODO == "3d":
                controles.append("Hecho en 2D (el 3D no pasó los controles en 2 intentos)")
            break
        except Exception as e:  # noqa: BLE001
            if _es_falta_de_recursos(e):  # sin saldo: reintentar solo gasta tiempo
                raise SinRecursos(str(e)[:300]) from e
            ultimo_error = e
            print(f"Intento {intento} ({modo}) falló: {e}")
            time.sleep(10)
    else:
        raise RuntimeError(f"No se pudo generar el short: {ultimo_error}")
    controles.append(texto_voz())

    publicar_en = hora_de_publicar(historial)
    hora_col = publicar_en.astimezone(dt.timezone(dt.timedelta(hours=-5))).strftime("%d/%m %I:%M %p")
    if DRY_RUN:
        video_id, portada_ok = "DRY_RUN", None
    else:
        try:
            video_id, portada_ok = subir(video, guion, publicar_en, portada)
        except Exception as e:  # noqa: BLE001
            if _es_falta_de_recursos(e):
                raise SinRecursos(f"YouTube no deja subir más hoy: {str(e)[:200]}") from e
            raise
    avisos = []
    controles.append(("Publicado en YouTube (público ya)" if config.PUBLICAR_YA else "Subido a YouTube y programado")
                     if not DRY_RUN else "Prueba (no se subió)")
    if portada_ok is True:
        controles.append("Portada puesta en YouTube")
    elif portada_ok is None:  # prueba: no se sube nada, así que no es un error
        controles.append("Portada lista (en prueba no se sube)")
    else:
        avisos.append(f"Portada no puesta en YouTube, se usa el cuadro automático. Motivo: {portada_ok}")

    inv = guion.get("investigacion") or {}
    variante = guion.get("variante")
    from animacion import COSTE_FASES, marcar_fase
    marcar_fase("otros")
    coste = coste_usd()
    fases = {k: v for k, v in COSTE_FASES.items() if v >= 0.001}
    controles.append(f"Coste de este video: {coste:.3f} $ ({USO['entrada']} tokens de entrada, "
                     f"{USO['salida']} de salida, {USO['busquedas']} búsquedas web)")
    if fases:
        controles.append("Coste por fase (incluye intentos fallidos): "
                         + ", ".join(f"{k} {v:.2f} $" for k, v in fases.items()))
    historial.append({"fecha": _hoy_colombia(), "turno": turno, "serie": serie,
                      "tema": guion["tema"], "titulo": guion["titulo"], "video_id": video_id,
                      "frases": guion.get("frases"), "variante": variante, "idea": inv.get("idea"),
                      "fuentes": inv.get("fuentes"), "coste_usd": coste, "coste_fases": fases,
                      "subido_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                      "publica_utc": publicar_en.isoformat()})
    HISTORY.write_text(json.dumps(historial, ensure_ascii=False, indent=2), encoding="utf-8")

    con_cierre = (variante or {}).get("final", "pregunta_y_cierre") == "pregunta_y_cierre"
    narracion = "\n".join(f"> {e['texto']}" for e in guion["escenas"]) + (f"\n> {config.CIERRE}" if con_cierre else "")
    checklist = "\n".join([f"- ✅ {c}" for c in controles] + [f"- ⚠️ {a}" for a in avisos])
    datos = "\n".join(f"- {d['dato']}  \n  " + " · ".join(d["fuentes"]) for d in inv.get("datos", []))
    nombre_turno = ["mañana", "mediodía", "tarde"][turno]
    (OUT / "resumen.md").write_text(f"""## {guion['titulo']}
Serie: **{serie}** · {nombre_turno}""" + (f" · idea pedida: «{inv['idea']}»" if inv.get("idea") else "") + (
        f"\nVariante (prueba A/B): gancho **{variante['gancho']}**, final **{variante['final']}**" if variante else "") + f"""

""" + (f"**Ya está publicado** ({hora_col}, hora Colombia)" if config.PUBLICAR_YA
       else f"**Se publica solo el {hora_col} (hora Colombia)**") + f""" — duración {segundos:.0f} s.

- ✅ **Si te gusta:** no hagas nada.
- ❌ **Si no:** bórralo aquí → https://studio.youtube.com/video/{video_id}/edit
- 👀 Ver: https://youtu.be/{video_id} (o descarga el video y la portada en "Artifacts" del run)

### Control de calidad
{checklist}

### Guion
{narracion}

### Datos comprobados y fuentes
{datos or "(sin investigación)"}
""", encoding="utf-8")
    (OUT / "titulo.txt").write_text(guion["titulo"], encoding="utf-8")
    print("OK:", video_id)
    return guion["titulo"]


if __name__ == "__main__":
    main()
