"""Shorts animados de Neuroigma (estilo "Mario el calamar"), a partir del NÚCLEO (nucleo.yaml).

1. La IA escribe la historia siguiendo la metodología del núcleo: personajes con nombre, plan de
   animación por escena, escenario y movimiento de cámara.
2. La IA dibuja los personajes (3 expresiones) y cada escenario en 3 capas (lejos, medio, frente).
3. Aquí se anima cuadro por cuadro: fondos con profundidad (parallax), cámara (paneos, zoom,
   temblor), transiciones entre escenarios, personajes, efectos y etiquetas con nombres.
4. Control de calidad: dibujos válidos + una IA revisa un cuadro por escena.
"""
import base64
import io
import json
import math
import random
import re
import subprocess

from PIL import Image, ImageDraw, ImageFilter, ImageFont

import config

W, H, FPS = 1080, 1920, 24
K = 1.3                               # las capas del fondo son 30 % más grandes que la pantalla
CW, CH = int(W * K), int(H * K)       # 1404 x 2496 → margen para mover la cámara
PARALLAX = {"lejos": 0.35, "medio": 0.7, "frente": 1.15}
TRANSICION = 0.45                     # segundos de transición al cambiar de escenario

NUCLEO = config.NUCLEO
EXPRESIONES = list(NUCLEO["personajes"]["expresiones"])
ACCIONES = list(NUCLEO["acciones"])
EFECTOS = ["ninguno"] + list(NUCLEO["efectos"])
CAMARAS = list(NUCLEO["camaras"])
AMBIENTES = list(NUCLEO["ambiente"])
PARTICULAS = list(NUCLEO["particulas"])
FRASES = NUCLEO["frases"]
SONIDO = NUCLEO["sonido"]
SFX_TIPOS = ["ninguno"] + list(SONIDO["efectos"])
MOODS = list(SONIDO["musica"])
GOLPE = 0.3                           # segundos del "golpe de cámara" entre escenas del mismo lugar


class ErrorCalidad(RuntimeError):
    """Algo no pasó el control de calidad: se reintenta con otro guion."""


# ================================================================ 0. coste de cada video
# Se suma todo lo que se gasta en la API (también los intentos fallidos) para saber cuánto cuesta cada short.
PRECIOS = {"claude-sonnet-5-5": (2.0, 10.0), "claude-opus-5-5": (4.0, 20.0),
           "claude-haiku-5-5": (0.10, 0.50)}   # $ por millón de tokens (entrada, salida)
PRECIO_BUSQUEDA = 0.01                          # $ por búsqueda web (10 $ cada 1.000)
USO = {"entrada": 0, "salida": 0, "busquedas": 0}


def anotar_uso(msg):
    u = getattr(msg, "usage", None)
    if not u:
        return
    USO["entrada"] += sum((getattr(u, k, 0) or 0) for k in
                          ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
    USO["salida"] += getattr(u, "output_tokens", 0) or 0
    stu = getattr(u, "server_tool_use", None)
    if stu:
        USO["busquedas"] += getattr(stu, "web_search_requests", 0) or 0


def coste_usd():
    pe, ps = PRECIOS.get(config.MODELO_GUION, (2.0, 10.0))
    return round(USO["entrada"] / 1e6 * pe + USO["salida"] / 1e6 * ps + USO["busquedas"] * PRECIO_BUSQUEDA, 3)


COSTE_FASES = {}          # cuánto se gastó en cada fase (incluye los intentos fallidos)
_ultima_marca = [0.0]


def reiniciar_coste():
    """Pone a cero los contadores (en la cola, cada video lleva su propia cuenta)."""
    for k in USO:
        USO[k] = 0
    COSTE_FASES.clear()
    _ultima_marca[0] = 0.0


def marcar_fase(nombre):
    """Apunta lo gastado desde la marca anterior en la fase `nombre`."""
    ahora = coste_usd()
    COSTE_FASES[nombre] = round(COSTE_FASES.get(nombre, 0.0) + ahora - _ultima_marca[0], 3)
    _ultima_marca[0] = ahora


# ================================================================ 0b. variantes (pruebas A/B)
VARIANTES = NUCLEO["variantes"]


def elegir_variante(historial):
    """Rota las 4 combinaciones: el gancho cambia en cada video y el final cada 2 videos.
    Así, con el tiempo, se puede comparar en YouTube Studio qué combinación retiene más."""
    n = sum(1 for h in historial if h.get("variante"))
    ganchos, finales = list(VARIANTES["gancho"]), list(VARIANTES["final"])
    return {"gancho": ganchos[n % len(ganchos)], "final": finales[(n // 2) % len(finales)]}


# ================================================================ 1. historia + plan
_PUNTO = {"type": "array", "items": {"type": "number"}}
ESQUEMA_HISTORIA = {
    "type": "object",
    "properties": {
        "tema": {"type": "string"},
        "titulo": {"type": "string"},
        "descripcion": {"type": "string"},
        "tags": {"type": "array", "items": {"type": "string"}},
        "musica_mood": {"type": "string", "enum": MOODS},
        "escenarios": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"id": {"type": "string"}, "lugar": {"type": "string"},
                               "particulas": {"type": "string", "enum": PARTICULAS},
                               "ambiente": {"type": "array", "items": {"type": "string", "enum": AMBIENTES}}},
                "required": ["id", "lugar", "particulas", "ambiente"], "additionalProperties": False,
            },
        },
        "actores": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"id": {"type": "string"}, "nombre": {"type": "string"},
                               "que_es": {"type": "string"},
                               "rol": {"type": "string", "enum": ["protagonista", "secundario", "objeto"]}},
                "required": ["id", "nombre", "que_es", "rol"], "additionalProperties": False,
            },
        },
        "escenas": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "texto": {"type": "string"},
                    "escenario": {"type": "string"},
                    "camara": {"type": "string", "enum": CAMARAS},
                    "acciones": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "actor": {"type": "string"},
                                "expresion": {"type": "string", "enum": EXPRESIONES},
                                "accion": {"type": "string", "enum": ACCIONES},
                                "desde": _PUNTO, "hasta": _PUNTO, "tam": {"type": "number"},
                            },
                            "required": ["actor", "expresion", "accion", "desde", "hasta", "tam"],
                            "additionalProperties": False,
                        },
                    },
                    "sfx": {
                        "type": "object",
                        "properties": {"tipo": {"type": "string", "enum": SFX_TIPOS},
                                       "volumen": {"type": "number"}},
                        "required": ["tipo", "volumen"], "additionalProperties": False,
                    },
                    "efectos": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {"tipo": {"type": "string", "enum": EFECTOS},
                                           "x": {"type": "number"}, "y": {"type": "number"},
                                           "color": {"type": "string"}},
                            "required": ["tipo", "x", "y", "color"], "additionalProperties": False,
                        },
                    },
                },
                "required": ["texto", "escenario", "camara", "acciones", "sfx", "efectos"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["tema", "titulo", "descripcion", "tags", "musica_mood", "escenarios", "actores", "escenas"],
    "additionalProperties": False,
}


def _lista(items):
    return "\n".join(f"- {x}" for x in items)


def _dicc(d):
    return "\n".join(f"- \"{k}\": {v}" for k, v in d.items())


def elegir_frases(historial):
    """Una frase de gancho, de giro y de pregunta final al azar, distinta a la del video anterior."""
    antes = next((h.get("frases") for h in reversed(historial) if h.get("frases")), {}) or {}
    elegidas = {}
    for tipo, opciones in FRASES.items():
        libres = [f for f in opciones if f != antes.get(tipo)] or opciones
        elegidas[tipo] = random.choice(libres)
    return elegidas


def _norm(txt):
    """Minúsculas, sin tildes ni signos: para comparar frases."""
    import unicodedata
    txt = unicodedata.normalize("NFD", txt.lower())
    txt = "".join(c for c in txt if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[^a-z0-9ñ ]+", " ", txt).split())


def _pasos(variante):
    """Los pasos del núcleo, ajustados a la variante de hoy (gancho y final)."""
    pasos = []
    for p in NUCLEO["estructura"]:
        p = dict(p)
        if p["paso"] == "Gancho":
            g = VARIANTES["gancho"][variante["gancho"]]
            p["que_hace"], p["ejemplo"] = g["que_hace"], g["ejemplo"]
        if p["paso"] == "Pregunta final" and variante["final"] != "pregunta_y_cierre":
            f = VARIANTES["final"][variante["final"]]
            p["paso"], p["que_hace"], p["ejemplo"] = "Remate", f["que_hace"], f["ejemplo"]
        pasos.append(p)
    return pasos


def texto_investigacion(inv):
    """La investigación verificada, lista para meterla en las instrucciones de la IA."""
    datos = "\n".join(f"- {d['dato']}" for d in inv["datos"])
    return f"""INVESTIGACIÓN VERIFICADA EN INTERNET (cada dato está en dos o más fuentes distintas):
Tema: {inv['tema']}
Historia: {inv['resumen']}
Datos comprobados:
{datos}
USA SOLO ESTOS DATOS. No añadas cifras, fechas, nombres ni hechos que no estén en esta lista."""


def prompt_historia(serie, usados, frases, variante, inv):
    """Arma las instrucciones de la IA a partir del núcleo (la metodología del canal)."""
    n = NUCLEO
    ide, fmt = n["identidad"], n["formato"]
    pasos = "\n".join(f"{i + 1}. {p['paso']}: {p['que_hace']} Ejemplo: \"{p['ejemplo']}\""
                      for i, p in enumerate(_pasos(variante)))
    pasos += f"""
FRASES DE HOY (obligatorias, tal cual, para que cada video suene distinto):
- Gancho: la primera escena termina con "{frases['gancho']}" ({{prota}} = el nombre del protagonista).
- Giro: la escena del giro EMPIEZA con "{frases['giro']}"."""
    if variante["final"] == "pregunta_y_cierre":
        pasos += f"""
- Pregunta final: la última escena es exactamente "{frases['pregunta_final']}"."""
        cierre = "NO escribas despedida ni el nombre del canal: el cierre lo agrega el programa."
    else:
        cierre = ("Hoy el video termina SECO en el remate: sin pregunta, sin despedida y sin el nombre del canal. "
                  "La última frase debe dejar ganas de volver a verlo.")
    titulo = VARIANTES["gancho"][variante["gancho"]]["titulo"]
    return f"""Eres el guionista y director de animación de {ide['canal']}, un canal de YouTube Shorts
animados de {ide['nicho']}. Público: {ide['publico']}. Tono: {ide['tono']}. Idioma: {ide['idioma']}.
Hoy toca la serie: "{serie}".

FORMATO: {fmt['tipo']}. Ejemplos de preguntas: {", ".join(fmt['ejemplos_de_pregunta'])}.
Lo que le pasa al personaje es lo que pasa DE VERDAD: la historia sirve para explicar el dato real.

{texto_investigacion(inv)}

PROHIBIDO repetir o parecerse a estos temas ya publicados:
{usados}

ESTRUCTURA OBLIGATORIA ({fmt['escenas_min']} a {fmt['escenas_max']} escenas, en este orden):
{pasos}
{cierre}

REGLAS DEL TEXTO:
{_lista(n['reglas_texto'])}
- Narración total entre {fmt['palabras_min']} y {fmt['palabras_max']} palabras.
- "titulo": {titulo}.

PERSONAJES (máximo {n['personajes']['maximo']} en "actores"):
{_lista(n['personajes']['reglas'])}
- "id" corto sin espacios. "rol": protagonista, secundario u objeto.

ESCENARIOS (entre {n['escenarios']['minimo']} y {n['escenarios'].get('maximo', 99)} en "escenarios"): {n['escenarios']['regla']}
Cada escena indica en "escenario" el id del lugar donde ocurre.
Cada escenario lleva en "ambiente" 1 o 2 cosas que se mueven solas en el fondo (que tengan sentido en
ese lugar):
{_dicc(n['ambiente'])}

DINAMISMO (regla de oro: nunca hay un cuadro quieto):
{_lista(n['dinamismo']['reglas'])}

CÁMARA de cada escena ("camara"):
{_dicc(n['camaras'])}

ANIMACIÓN (formato vertical 9:16). En cada escena, "acciones" dice qué hace cada actor que aparece y
SU MOVIMIENTO DEBE COINCIDIR CON LO QUE DICE EL TEXTO de esa escena. Acciones disponibles:
{_dicc(n['acciones'])}
- "desde"/"hasta": posición [x, y] relativa (0 a 1) al inicio y al final de la escena. Personajes entre
  x 0.15-0.85 e y 0.25-0.65 (abajo van los subtítulos). Continuidad entre escenas del mismo escenario.
- "tam": protagonista 0.35-0.5, secundarios 0.25-0.45, objetos 0.1-0.25 (relativo al ancho).
EFECTOS (0 a 2 por escena, "color" en #rrggbb, x/y relativos):
{_dicc(n['efectos'])}

DISEÑO DE SONIDO ("sfx" de cada escena: UN efecto o "ninguno"). {n['sonido']['principio']}
Efectos disponibles:
{_dicc(n['sonido']['efectos'])}
Reglas:
{_lista(n['sonido']['reglas'])}
Antes de responder revisa: más de 8 efectos → quita; dos pops seguidos → quita uno; el giro o la última
escena con efecto → quítalo; un efecto sin razón clara (cambio de lugar, remate, tensión) → quítalo.
MÚSICA ("musica_mood"):
{_dicc(n['sonido']['musica'])}
"""


ESQUEMA_PERSONAJES = {  # el cuerpo UNA vez + una cara pequeña por cada expresión (mucho más barato)
    "type": "object",
    "properties": {
        "actores": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"id": {"type": "string"}, "cuerpo_svg": {"type": "string"},
                               **{f"cara_{e}": {"type": "string"} for e in EXPRESIONES}},
                "required": ["id", "cuerpo_svg"] + [f"cara_{e}" for e in EXPRESIONES],
                "additionalProperties": False,
            },
        },
    },
    "required": ["actores"], "additionalProperties": False,
}


def con_cara(cuerpo, cara):
    """Pone la cara (solo elementos SVG, sin <svg>) encima del cuerpo, en las mismas coordenadas."""
    cara = re.sub(r"<\?xml[^>]*\?>|<svg[^>]*>|</svg>", "", cara or "").strip()
    fin = cuerpo.rfind("</svg>")
    if fin == -1:
        return cuerpo
    return cuerpo[:fin] + (f"<g>{cara}</g>" if cara else "") + cuerpo[fin:]

ESQUEMA_ESCENARIOS = {
    "type": "object",
    "properties": {
        "escenarios": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"id": {"type": "string"}, "lejos_svg": {"type": "string"},
                               "medio_svg": {"type": "string"}, "frente_svg": {"type": "string"}},
                "required": ["id", "lejos_svg", "medio_svg", "frente_svg"], "additionalProperties": False,
            },
        },
    },
    "required": ["escenarios"], "additionalProperties": False,
}

_TECNICO = ("Reglas técnicas: SVG válido y autocontenido (sin <image>, sin enlaces externos, sin <text>, sin "
            "scripts, sin fuentes). Usa solo path, circle, ellipse, rect, polygon, line, g y gradientes.")


def prompt_personajes(actores_txt):
    ev = NUCLEO["estilo_visual"]
    return f"""Eres ilustrador de dibujos animados. Estilo del canal: {ev['descripcion']}
Dibuja en SVG a estos actores:
{actores_txt}

Para cada actor:
- "cuerpo_svg": el dibujo COMPLETO con viewBox="0 0 400 400", {ev['personajes']}, pero SIN ojos, cejas,
  boca ni mejillas: deja la zona de la cara lisa (solo el color de la piel), lista para ponerle la cara.
- Una cara por expresión ({", ".join(f"cara_{e}" for e in EXPRESIONES)}): SOLO los elementos de la cara
  (ojos con brillo, cejas, boca, mejillas, lágrimas, sudor), SIN etiqueta <svg>, en las MISMAS coordenadas
  del cuerpo (0 a 400) para que encajen justo en su sitio. Son pequeñas: pocos elementos cada una.
{chr(10).join(f"  {e}: {d}" for e, d in NUCLEO['personajes']['expresiones'].items())}
- Si el actor es un objeto sin cara, dibuja el objeto completo en "cuerpo_svg" y deja todas las caras vacías ("").
- Debe reconocerse al instante qué es.
Prohibido: {ev['prohibido']}. {_TECNICO}"""


def prompt_escenarios(escenarios_txt):
    ev = NUCLEO["estilo_visual"]
    return f"""Eres ilustrador de fondos de dibujos animados. Estilo del canal: {ev['descripcion']}
Dibuja estos escenarios: {ev['escenarios']}.
{escenarios_txt}

Para cada escenario, 3 capas con viewBox="0 0 1400 2490" (más grandes que la pantalla, porque la cámara
se mueve; lo importante va en el centro):
- lejos_svg: el fondo lejano (cielo, agua profunda, espacio, pared...). Cubre TODO el cuadro (empieza
  con un rect de fondo o degradado completo). Colores suaves para que los personajes resalten.
- medio_svg: FONDO TRANSPARENTE. Elementos del lugar a media distancia (montañas, edificios, rocas,
  árboles, planetas, órganos...) repartidos a lo ancho, sobre todo en la mitad de arriba y a los lados.
  Debe cubrir como máximo la mitad del cuadro.
- frente_svg: FONDO TRANSPARENTE. Cosas muy cercanas SOLO en el borde de abajo (último quinto) y en las
  esquinas (plantas, piedras, hielo, tierra...). El centro debe quedar vacío.
Sin personajes ni texto. Prohibido: {ev['prohibido']}. {_TECNICO}"""


ESQUEMA_REVISION_VISUAL = {
    "type": "object",
    "properties": {"aprobado": {"type": "boolean"}, "problemas": {"type": "array", "items": {"type": "string"}}},
    "required": ["aprobado", "problemas"], "additionalProperties": False,
}

PROMPT_REVISION_VISUAL = """Eres el control de calidad de un canal de dibujos animados educativos.
La imagen muestra un cuadro de cada escena de un short (en orden, de izquierda a derecha y de arriba
abajo). El protagonista es __PROTA__. Esto dice la voz en cada escena:
__ESCENAS__

Es una caricatura sencilla: los personajes actúan la historia en unos pocos escenarios y NO se dibuja
cada objeto que nombra la voz (si dice "una cámara" o "una cafetera" y no aparece, está bien).
Marca aprobado=false SOLO si hay algo que de verdad se ve mal o confunde:
- cuadros rotos, vacíos, negros o con manchas o piezas sin sentido;
- personajes que no se reconocen o que están deformados;
- algo que CONTRADICE la voz (por ejemplo, la voz habla del espacio y se ve el fondo del mar).
Si no hay nada de eso, aprueba. En "problemas" explica cada fallo grave en una frase.
"""


def _pedir_json_largo(client, contenido, esquema, max_tokens=48000, esfuerzo=None):
    """Petición larga con streaming (los SVG ocupan mucho).
    esfuerzo="low" hace que la IA piense menos antes de responder: para dibujar no hace falta y
    el razonamiento se cobra como texto escrito (es lo más caro)."""
    salida = {"format": {"type": "json_schema", "schema": esquema}}
    if esfuerzo:
        salida["effort"] = esfuerzo
    with client.messages.stream(
        model=config.MODELO_GUION,
        max_tokens=max_tokens,
        messages=[{"role": "user", "content": contenido}],
        output_config=salida,
    ) as stream:
        msg = stream.get_final_message()
    anotar_uso(msg)
    if msg.stop_reason == "refusal":
        raise ErrorCalidad("La IA rechazó la petición.")
    if msg.stop_reason == "max_tokens":
        raise ErrorCalidad("La respuesta de la IA quedó cortada.")
    return json.loads(next(b.text for b in msg.content if b.type == "text"))


VOLUMEN_SFX = {"boom": 0.7, "riser": 0.45, "whoosh": 0.4, "swoosh": 0.4, "pop": 0.3, "suction_pop": 0.3}


def limpiar_sonido(escenas, giro):
    """Hace cumplir las reglas de sonido del núcleo aunque la IA se pase. Devuelve cuántos efectos quedan."""
    ultima = len(escenas) - 1
    for i, e in enumerate(escenas):
        fx = e.get("sfx") or {}
        tipo = fx.get("tipo", "ninguno")
        if tipo not in SFX_TIPOS:
            tipo = "ninguno"
        if (tipo == "boom" and i != 0) or (tipo == "riser" and (giro is None or i != giro - 1)) \
                or i == giro or i == ultima:
            tipo = "ninguno"
        e["sfx"] = {"tipo": tipo, "volumen": VOLUMEN_SFX.get(tipo, 0.0)}
    escenas[0]["sfx"] = {"tipo": "boom", "volumen": VOLUMEN_SFX["boom"]}          # el golpe del inicio, siempre
    if giro is not None and giro >= 1 and giro - 1 != 0:
        escenas[giro - 1]["sfx"] = {"tipo": "riser", "volumen": VOLUMEN_SFX["riser"]}
    # pops: máximo 3 y nunca seguidos
    pops, previo = 0, -9
    for i, e in enumerate(escenas):
        if e["sfx"]["tipo"] in ("pop", "suction_pop"):
            if pops >= 3 or i - previo < 2:
                e["sfx"] = {"tipo": "ninguno", "volumen": 0.0}
            else:
                pops, previo = pops + 1, i
    # transiciones: nunca en escenas seguidas, nunca el mismo tipo dos veces seguidas
    previo, ultimo_tipo = -9, None
    for i, e in enumerate(escenas):
        t = e["sfx"]["tipo"]
        if t in ("whoosh", "swoosh"):
            if i - previo < 2:
                e["sfx"] = {"tipo": "ninguno", "volumen": 0.0}
                continue
            if t == ultimo_tipo:
                t = "swoosh" if t == "whoosh" else "whoosh"
                e["sfx"]["tipo"] = t
            previo, ultimo_tipo = i, t
    # tope total de 8: se quitan primero pops y luego transiciones (desde el final)
    for quitar in (("pop", "suction_pop"), ("whoosh", "swoosh")):
        for e in reversed(escenas):
            if sum(x["sfx"]["tipo"] != "ninguno" for x in escenas) <= 8:
                break
            if e["sfx"]["tipo"] in quitar:
                e["sfx"] = {"tipo": "ninguno", "volumen": 0.0}
    return sum(x["sfx"]["tipo"] != "ninguno" for x in escenas)


def validar_plan(data):
    ids = {a["id"] for a in data["actores"]}
    escs = {e["id"] for e in data["escenarios"]}
    problemas = []
    if not 1 <= len(data["actores"]) <= NUCLEO["personajes"]["maximo"]:
        problemas.append(f"{len(data['actores'])} actores")
    if not NUCLEO["escenarios"]["minimo"] <= len(escs) <= NUCLEO["escenarios"].get("maximo", 99):
        problemas.append(f"{len(escs)} escenarios")
    if not any(a["rol"] == "protagonista" for a in data["actores"]):
        problemas.append("no hay protagonista")
    for a in data["actores"]:
        if a["rol"] != "objeto" and not a["nombre"].strip():
            problemas.append(f"el personaje {a['id']} no tiene nombre")
    for e in data["escenarios"]:  # ambiente vivo: si la IA lo olvidó, se pone uno que sirva en casi todo
        e["ambiente"] = [x for x in e.get("ambiente", []) if x in AMBIENTES][:2] or ["luciernagas"]
    escenas = data["escenas"]
    # ---- frases del día (gancho, giro y pregunta final)
    frases = data.get("frases") or {}
    giro = None
    con_pregunta = (data.get("variante") or {}).get("final", "pregunta_y_cierre") == "pregunta_y_cierre"
    if frases and escenas:
        prota = next((a["nombre"] for a in data["actores"] if a["rol"] == "protagonista"), "")
        trozos = [_norm(t) for t in frases["gancho"].replace("{prota}", "|").split("|") if _norm(t)]
        if not all(t in _norm(escenas[0]["texto"]) for t in trozos) or _norm(prota) not in _norm(escenas[0]["texto"]):
            problemas.append("la primera escena no usa la frase de gancho de hoy con el nombre del protagonista")
        giro = next((i for i, e in enumerate(escenas) if _norm(e["texto"]).startswith(_norm(frases["giro"]))), None)
        if giro is None:
            problemas.append(f"ninguna escena empieza con la frase de giro de hoy: {frases['giro']}")
        if con_pregunta and _norm(frases["pregunta_final"]) not in _norm(escenas[-1]["texto"]):
            problemas.append("la última escena no es la pregunta final de hoy")
        if not con_pregunta and config.CANAL.lower() in escenas[-1]["texto"].lower():
            problemas.append("el final seco no debe nombrar el canal")
    # ---- cámaras: empujón en el giro, al menos un paneo/órbita, nunca dos iguales seguidas
    if giro is not None:
        escenas[giro]["camara"] = "empujon"
    moviles = ("paneo_derecha", "paneo_izquierda", "orbita", "diagonal")
    if not any(e["camara"] in moviles for e in escenas):
        libre = next((i for i in range(1, len(escenas)) if i != giro), None)
        if libre is not None:
            escenas[libre]["camara"] = "paneo_derecha"
    if not any(e["camara"] in ("acercar", "empujon") for e in escenas):
        escenas[0]["camara"] = "acercar"
    reemplazos = ("acercar", "paneo_derecha", "orbita", "paneo_izquierda", "diagonal", "alejar")
    for i in range(1, len(escenas)):
        if escenas[i]["camara"] == escenas[i - 1]["camara"]:
            cambia = i - 1 if i == giro else i  # la del giro siempre se queda con su empujón
            vecinas = {escenas[k]["camara"] for k in (cambia - 1, cambia + 1) if 0 <= k < len(escenas)}
            escenas[cambia]["camara"] = next(c for c in reemplazos if c not in vecinas and c in CAMARAS)
    # ---- movimiento: los personajes se desplazan en la mayoría de las escenas (sin contar el gancho)
    def _se_mueve(esc):
        return any(math.dist(ac["desde"][:2], ac["hasta"][:2]) > 0.04 for ac in esc["acciones"]
                   if len(ac["desde"]) >= 2 and len(ac["hasta"]) >= 2)
    resto = escenas[1:]
    if resto and sum(_se_mueve(e) for e in resto) * 2 < len(resto):
        problemas.append("los personajes casi no se desplazan (deben moverse en la mayoría de las escenas)")
    usados = {esc["escenario"] for esc in data["escenas"]}
    if len(usados & escs) < NUCLEO["escenarios"]["minimo"]:
        problemas.append(f"las escenas solo usan {len(usados & escs)} escenarios")
    for i in range(2, len(data["escenas"])):
        if len({data["escenas"][k]["escenario"] for k in (i - 2, i - 1, i)}) == 1:
            problemas.append(f"las escenas {i - 1} a {i + 1} están en el mismo escenario")
    for i, esc in enumerate(data["escenas"]):
        if esc["escenario"] not in escs:
            problemas.append(f"la escena {i + 1} usa un escenario que no existe: {esc['escenario']}")
        if not esc["acciones"]:
            problemas.append(f"la escena {i + 1} no tiene acciones")
        for ac in esc["acciones"]:
            if ac["actor"] not in ids:
                problemas.append(f"la escena {i + 1} usa un actor que no existe: {ac['actor']}")
            if len(ac["desde"]) != 2 or len(ac["hasta"]) != 2:
                problemas.append(f"posición mal escrita en la escena {i + 1}")
    if problemas:
        raise ErrorCalidad("Plan de animación rechazado: " + "; ".join(problemas))
    if data.get("musica_mood") not in MOODS:
        data["musica_mood"] = MOODS[0]
    n_sfx = limpiar_sonido(escenas, giro)
    con_nombre = sum(1 for a in data["actores"] if a["nombre"].strip())
    controles = [f"Plan: {len(ids)} actores ({con_nombre} con nombre), {len(escs)} escenarios con ambiente vivo, "
                 "cámaras que no se repiten seguidas",
                 "Movimiento: empujón en el giro, acercamiento y paneo, personajes que se desplazan"]
    if frases:
        controles.append(f"Frases del día: «{frases['giro']}»"
                         + (f" y «{frases['pregunta_final']}»" if con_pregunta else " (final seco, sin pregunta)"))
    controles.append(f"Sonido: {n_sfx} efectos (boom al inicio" + (", riser antes del giro" if giro else "")
                     + f"), música «{data['musica_mood']}»")
    return controles


def generar(historial, serie, P):
    """Historia + plan + dibujos 2D. Devuelve el guion completo con los sprites."""
    data = generar_historia(historial, serie, P)
    client, controles = data["_client"], data["controles"]
    # cada personaje se dibuja en su propia petición (6 caras por personaje ocupan mucho)
    personajes = {"actores": []}
    for a in data["actores"]:
        txt = f"- id \"{a['id']}\": {a['que_es']}" + (f" llamado {a['nombre']}" if a["nombre"] else "")
        uno = _pedir_json_largo(client, prompt_personajes(txt), ESQUEMA_PERSONAJES, esfuerzo=config.ESFUERZO_DIBUJOS)
        personajes["actores"] += [x for x in uno["actores"] if x["id"] == a["id"]][:1]
    marcar_fase("personajes")
    # cada fondo se dibuja en su propia petición: con 3 o 4 fondos, una sola respuesta quedaría cortada
    escenarios = {"escenarios": []}
    for e in data["escenarios"]:
        uno = _pedir_json_largo(client, prompt_escenarios(f"- id \"{e['id']}\": {e['lugar']}"), ESQUEMA_ESCENARIOS,
                                esfuerzo=config.ESFUERZO_DIBUJOS)
        escenarios["escenarios"] += [x for x in uno["escenarios"] if x["id"] == e["id"]][:1]
    marcar_fase("fondos")
    data["sprites"] = preparar_sprites(personajes, escenarios, data)
    controles.append(f"Dibujos: {len(data['actores'])} personajes x {len(EXPRESIONES)} caras + "
                     f"{len(data['escenarios'])} escenarios x 3 capas, todos válidos")
    return data


def generar_historia(historial, serie, P):
    """Investigación + historia + plan de animación + verificación (igual para 2D y 3D)."""
    import anthropic

    usados = "\n".join(f"- {h['tema']} | {h.get('titulo', '')}" for h in historial[-400:]) or "- (ninguno)"
    client = anthropic.Anthropic()
    # Fase 1: investigar en internet y comprobar cada dato en varias fuentes
    inv, controles = P.investigar(client, serie, usados, historial)
    marcar_fase("investigación")
    frases = elegir_frases(historial)
    variante = elegir_variante(historial)
    data = P._pedir_json(client, prompt_historia(serie, usados, frases, variante, inv), ESQUEMA_HISTORIA)
    data["frases"] = frases
    data["variante"] = variante
    data["investigacion"] = inv
    controles += P.validar_guion(data)
    P.revisar_tema_nuevo(data, historial)
    controles.append("Tema nuevo: no se parece a ninguno publicado")
    controles += validar_plan(data)
    controles.append(f"Variante de hoy: gancho «{variante['gancho']}», final «{variante['final']}»")

    if config.VERIFICAR_DATOS:  # si hay problemas, la IA corrige esas frases y se vuelve a verificar
        controles.append(P.verificar_y_reparar(client, data, inv, revalidar=validar_plan))
    marcar_fase("guion y plan")
    data["controles"] = controles
    data["serie"] = serie
    data["_client"] = client
    return data


# ================================================================ 2. dibujos → imágenes
def resvg_png(svg, ancho, alto):
    import resvg_py
    return bytes(resvg_py.svg_to_bytes(svg_string=svg, width=ancho, height=alto))


def _svg_a_imagen(svg, ancho, alto):
    if re.search(r"<\s*(script|image|foreignObject)|href\s*=\s*[\"']https?:", svg, re.I):
        raise ErrorCalidad("Un dibujo trae elementos no permitidos")
    try:
        return Image.open(io.BytesIO(resvg_png(svg, ancho, alto))).convert("RGBA")
    except Exception as e:  # noqa: BLE001
        raise ErrorCalidad(f"Un dibujo SVG no se pudo dibujar: {e}") from e


def _cobertura(img):
    alfa = img.getchannel("A").resize((100, 100))
    return sum(1 for p in alfa.getdata() if p > 30) / 10000


def preparar_sprites(personajes, escenarios, data):
    sprites = {}
    por_id = {d["id"]: d for d in personajes["actores"]}
    for a in data["actores"]:
        d = por_id.get(a["id"])
        if not d:
            raise ErrorCalidad(f"Falta el dibujo del actor {a['id']}")
        for expr in EXPRESIONES:
            svg = d.get(f"svg_{expr}") or con_cara(d["cuerpo_svg"], d.get(f"cara_{expr}", ""))
            img = _svg_a_imagen(svg, 600, 600)
            cob = _cobertura(img)
            if not 0.04 <= cob <= 0.97:
                raise ErrorCalidad(f"El dibujo de {a['id']} ({expr}) está vacío o mal hecho ({cob:.0%})")
            caja = img.getbbox()
            sprites[(a["id"], expr)] = img.crop(caja) if caja else img
    limites = {"lejos": (0.9, 1.01), "medio": (0.01, 0.8), "frente": (0.005, 0.65)}
    por_esc = {e["id"]: e for e in escenarios["escenarios"]}
    for e in data["escenarios"]:
        d = por_esc.get(e["id"])
        if not d:
            raise ErrorCalidad(f"Falta el dibujo del escenario {e['id']}")
        for capa, (cmin, cmax) in limites.items():
            img = _svg_a_imagen(d[f"{capa}_svg"], CW, CH)
            cob = _cobertura(img)
            if not cmin <= cob <= cmax:
                raise ErrorCalidad(f"La capa {capa} del escenario {e['id']} está mal ({cob:.0%} cubierto)")
            sprites[("esc", e["id"], capa)] = img.convert("RGB") if capa == "lejos" else img
    return sprites


# ================================================================ 3. animación
def _suave(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3 - 2 * u)


def _fuente(tam):
    for ruta in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", r"C:\Windows\Fonts\arialbd.ttf"):
        try:
            return ImageFont.truetype(ruta, tam)
        except OSError:
            continue
    return ImageFont.load_default()


FUENTE = _fuente(150)
FUENTE_NOMBRE = _fuente(58)
_rnd = random.Random(11)
PARTS = [(_rnd.uniform(0, W), _rnd.uniform(0, H), _rnd.uniform(4, 16), _rnd.uniform(30, 110), _rnd.uniform(0, 6))
         for _ in range(34)]


def _color(hexa, defecto=(20, 15, 30)):
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", (hexa or "").strip())
    return tuple(int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4)) if m else defecto


# ---------------------------------------------------------------- cámara
def _camara(tipo, u, t):
    """Devuelve (dx, dy, zoom) de la cámara. dx/dy en píxeles para la capa con parallax 1.
    Encima de cualquier movimiento la cámara siempre "respira": nunca hay un cuadro quieto."""
    e = _suave(u)
    a = 170
    # respiración: vaivén lento en dos ejes + zoom que va y viene (siempre activa)
    dx = 42 * math.sin(t * 0.31)
    dy = 30 * math.sin(t * 0.23 + 1.0)
    z = 1.05 + 0.03 * math.sin(t * 0.45)
    if tipo == "paneo_derecha":
        dx += -a + 2 * a * e
    elif tipo == "paneo_izquierda":
        dx += a - 2 * a * e
    elif tipo == "subir":
        dy += a - 2 * a * e
    elif tipo == "bajar":
        dy += -a + 2 * a * e
    elif tipo == "acercar":
        z += 0.2 * e
    elif tipo == "alejar":
        z += 0.2 - 0.2 * e
    elif tipo == "empujon":  # zoom rápido de golpe al principio y luego deriva lenta
        z += 0.22 * _suave(u / 0.18) + 0.05 * e
    elif tipo == "orbita":
        ang = u * math.pi * 1.4 - 0.7
        dx += 120 * math.sin(ang)
        dy += 80 * (1 - math.cos(ang))
        z += 0.1 * e
    elif tipo == "diagonal":
        dx += -a * 0.8 + 1.6 * a * e
        dy += a * 0.6 - 1.2 * a * e
        z += 0.1 * e
    elif tipo == "temblor":
        fuerza = 1 - 0.6 * e
        dx += 16 * math.sin(t * 47) * fuerza
        dy += 13 * math.sin(t * 59) * fuerza
        z += 0.04
    return dx, dy, z


# ---------------------------------------------------------------- ambiente vivo del fondo
_ra = random.Random(23)
AMB = {  # posiciones fijas al azar para cada tipo de ambiente (x, y, velocidad, tamaño, fase)
    k: [(_ra.uniform(0, 1), _ra.uniform(0, 1), _ra.uniform(0.6, 1.4), _ra.uniform(0.6, 1.4), _ra.uniform(0, 6.3))
        for _ in range(n)]
    for k, n in {"nubes": 6, "aves": 6, "peces": 8, "rayos_de_luz": 5, "lluvia": 70,
                 "estrellas_fugaces": 3, "luciernagas": 20}.items()
}


def _latido(t):
    """0 a 1: pulso como de corazón (≈ 70 por minuto)."""
    return max(0.0, math.sin(t * 7.3)) ** 6


def _ambiente(img, tipos, t, dx, dy):
    """Dibuja lo que se mueve solo en el fondo (entre la capa media y los personajes)."""
    ox, oy = -dx * 0.5, -dy * 0.5  # se mueve con la cámara, a media profundidad
    d = ImageDraw.Draw(img, "RGBA")
    for tipo in tipos:
        pts = AMB.get(tipo, [])
        if tipo == "nubes":
            for x, y, v, s, f in pts:
                xx = (x * (W + 700) + 38 * v * t) % (W + 700) - 350 + ox
                yy = 120 + y * H * 0.32 + 10 * math.sin(t * 0.5 + f) + oy
                for cx, cy, rx, ry in ((0, 0, 150, 60), (-90, 18, 95, 45), (95, 14, 105, 50), (20, -38, 90, 52)):
                    rx, ry = rx * s, ry * s
                    d.ellipse((xx + cx * s - rx, yy + cy * s - ry, xx + cx * s + rx, yy + cy * s + ry),
                              fill=(255, 255, 255, 150))
        elif tipo == "aves":
            for x, y, v, s, f in pts:
                xx = (x * (W + 400) + 120 * v * t) % (W + 400) - 200 + ox
                yy = 200 + y * H * 0.3 + 25 * math.sin(t * 1.3 + f) + oy
                ala = 22 * s * math.sin(t * 11 * v + f)
                k = 34 * s
                d.line([(xx - k, yy - ala), (xx, yy), (xx + k, yy - ala)], fill=(40, 40, 60, 190),
                       width=max(3, int(6 * s)), joint="curve")
        elif tipo == "peces":
            for i, (x, y, v, s, f) in enumerate(pts):
                dirx = 1 if i % 2 else -1
                xx = (x * (W + 400) + dirx * 90 * v * t) % (W + 400) - 200 + ox
                yy = H * (0.18 + y * 0.55) + 18 * math.sin(t * 2 + f) + oy
                L = 46 * s
                col = (30, 60, 100, 110)
                d.ellipse((xx - L, yy - L * 0.45, xx + L, yy + L * 0.45), fill=col)
                cola = xx - dirx * L
                d.polygon([(cola, yy), (cola - dirx * L * 0.7, yy - L * 0.5 + 6 * math.sin(t * 9 + f)),
                           (cola - dirx * L * 0.7, yy + L * 0.5 + 6 * math.sin(t * 9 + f))], fill=col)
        elif tipo == "rayos_de_luz":
            capa = Image.new("RGBA", (W // 4, H // 4), (0, 0, 0, 0))
            dc = ImageDraw.Draw(capa)
            for x, y, v, s, f in pts:
                cx = (x * W + ox * 0.6) / 4
                ang = 0.25 * math.sin(t * 0.4 * v + f) + (x - 0.5) * 0.5
                ancho = 22 * s
                largo = H / 4 * 1.1
                fin = cx + math.sin(ang) * largo
                alfa = int(45 + 30 * math.sin(t * 0.9 + f))
                dc.polygon([(cx - ancho * 0.3, -5), (cx + ancho * 0.3, -5), (fin + ancho, largo), (fin - ancho, largo)],
                           fill=(255, 250, 215, alfa))
            capa = capa.filter(ImageFilter.GaussianBlur(4)).resize((W, H), Image.BILINEAR)
            img.alpha_composite(capa)
            d = ImageDraw.Draw(img, "RGBA")
        elif tipo == "lluvia":
            for x, y, v, s, f in pts:
                xx = (x * W + 160 * t) % W
                yy = (y * H + 1500 * v * t) % (H + 100) - 50
                d.line([(xx, yy), (xx - 10, yy + 55 * s)], fill=(200, 225, 255, 150), width=4)
        elif tipo == "estrellas_fugaces":
            for i, (x, y, v, s, f) in enumerate(pts):
                periodo = 3.2 + i * 1.1
                fase = ((t + f) % periodo) / 0.9
                if fase < 1:
                    x0, y0 = x * W * 0.7 + ox, 120 + y * H * 0.3 + oy
                    hx, hy = x0 + 600 * fase, y0 + 300 * fase
                    for k in range(8):
                        a = int(220 * (1 - k / 8) * (1 - fase * 0.5))
                        d.line([(hx - k * 22, hy - k * 11), (hx - (k + 1) * 22, hy - (k + 1) * 11)],
                               fill=(255, 255, 230, a), width=max(2, 9 - k))
                    d.ellipse((hx - 8, hy - 8, hx + 8, hy + 8), fill=(255, 255, 255, 240))
        elif tipo == "luciernagas":
            for x, y, v, s, f in pts:
                xx = x * W + 70 * math.sin(t * 0.6 * v + f) + ox * 0.6
                yy = y * H * 0.8 + 50 * math.sin(t * 0.45 * v + f * 2) + oy * 0.6
                a = 0.5 + 0.5 * math.sin(t * 3 * v + f)
                r = 7 * s
                d.ellipse((xx - r * 3, yy - r * 3, xx + r * 3, yy + r * 3), fill=(255, 240, 150, int(55 * a)))
                d.ellipse((xx - r, yy - r, xx + r, yy + r), fill=(255, 250, 200, int(230 * a)))
    return img


def _capa(img_capa, dx, dy, z, p, extra=(0, 0)):
    """Recorta la capa según la cámara y su profundidad (parallax p)."""
    zl = 1 + (z - 1) * p
    cw, ch = W / zl, H / zl
    cx = CW / 2 + dx * p + extra[0]
    cy = CH / 2 + dy * p + extra[1]
    cx = max(cw / 2, min(CW - cw / 2, cx))
    cy = max(ch / 2, min(CH - ch / 2, cy))
    caja = (int(cx - cw / 2), int(cy - ch / 2), int(cx - cw / 2) + int(cw), int(cy - ch / 2) + int(ch))
    rec = img_capa.crop(caja)
    if rec.size != (W, H):
        rec = rec.resize((W, H), Image.BILINEAR)
    return rec


# ---------------------------------------------------------------- partículas y efectos
def _particulas(d, tipo, t):
    for x, y, r, v, f in PARTS:
        if tipo == "burbujas":
            yy = (y - v * t) % (H + 60)
            xx = x + 12 * math.sin(t * 2 + f)
            d.ellipse((xx - r, yy - r, xx + r, yy + r), outline=(220, 245, 255, 150), width=3)
        elif tipo == "estrellas":
            a = int(120 + 120 * math.sin(t * 3 + f))
            d.ellipse((x - r / 3, y - r / 3, x + r / 3, y + r / 3), fill=(255, 255, 230, max(0, a)))
        elif tipo == "polvo":
            xx, yy = (x + v * 0.4 * t) % W, y + 20 * math.sin(t + f)
            d.ellipse((xx - 3, yy - 3, xx + 3, yy + 3), fill=(255, 250, 220, 110))
        elif tipo == "nieve":
            yy = (y + v * t) % (H + 40)
            xx = x + 20 * math.sin(t + f)
            d.ellipse((xx - r / 2, yy - r / 2, xx + r / 2, yy + r / 2), fill=(255, 255, 255, 200))
        elif tipo == "chispas":
            yy = (y - v * 1.5 * t) % H
            d.ellipse((x - 4, yy - 4, x + 4, yy + 4), fill=(255, 200, 80, 200))
        elif tipo == "hojas":
            yy = (y + v * 0.8 * t) % (H + 40)
            xx = x + 60 * math.sin(t * 0.8 + f)
            d.ellipse((xx - r, yy - r / 2, xx + r, yy + r / 2), fill=(120, 190, 80, 200))


def _efecto(img, d, ef, u, t):
    x, y = ef["x"] * W, ef["y"] * H
    col = _color(ef.get("color"), (255, 220, 0))
    tipo = ef["tipo"]
    if tipo == "nube":
        radio = 340 * _suave(u / 0.6)
        if radio > 5:
            capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            dc = ImageDraw.Draw(capa)
            r = random.Random(int(x + y))
            for _ in range(20):
                ox, oy, rr = r.uniform(-1, 1), r.uniform(-1, 1), r.uniform(0.35, 0.7)
                rad = radio * rr * (1 + 0.05 * math.sin(t * 3 + ox * 5))
                px, py = x + ox * radio * 0.75, y + oy * radio * 0.6
                dc.ellipse((px - rad, py - rad, px + rad, py + rad), fill=_color(ef.get("color")) + (215,))
            caja = (int(max(0, x - radio * 1.6)), int(max(0, y - radio * 1.4)),
                    int(min(W, x + radio * 1.6)), int(min(H, y + radio * 1.4)))
            if caja[2] > caja[0] and caja[3] > caja[1]:
                rec = capa.crop(caja).filter(ImageFilter.GaussianBlur(18))
                capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                capa.paste(rec, caja[:2])
                img = Image.alpha_composite(img, capa)
    elif tipo in ("pregunta", "exclamacion", "zzz"):
        txt = {"pregunta": "?", "exclamacion": "!", "zzz": "Z z"}[tipo]
        d.text((x, y + 15 * math.sin(t * 5)), txt, font=FUENTE, fill=col, anchor="mm",
               stroke_width=8, stroke_fill=(20, 20, 30))
    elif tipo == "corazones":
        for k in range(5):
            yy = y - ((u * 400 + k * 90) % 450)
            xx = x + 60 * math.sin(k * 2 + t * 2)
            s = 28
            d.ellipse((xx - s, yy - s, xx, yy), fill=(255, 80, 120, 230))
            d.ellipse((xx, yy - s, xx + s, yy), fill=(255, 80, 120, 230))
            d.polygon([(xx - s, yy - s / 2), (xx + s, yy - s / 2), (xx, yy + s)], fill=(255, 80, 120, 230))
    elif tipo == "brillos":
        for k in range(6):
            a = t * 2 + k
            xx, yy = x + 170 * math.cos(a), y + 170 * math.sin(a * 1.3)
            s = 18 + 10 * math.sin(t * 6 + k)
            d.polygon([(xx, yy - s * 2), (xx + s / 2, yy), (xx, yy + s * 2), (xx - s / 2, yy)], fill=col + (230,))
            d.polygon([(xx - s * 2, yy), (xx, yy + s / 2), (xx + s * 2, yy), (xx, yy - s / 2)], fill=col + (230,))
    elif tipo == "velocidad":
        for k in range(6):
            yy = y - 150 + k * 60
            off = (t * 1400 + k * 90) % 300
            d.line([(x - 250 + off, yy), (x - 80 + off, yy)], fill=(255, 255, 255, 200), width=10)
    elif tipo == "explosion":
        r = 80 + 260 * _suave(u / 0.4)
        pts = [(x + (r if k % 2 == 0 else r * 0.5) * math.cos(k * math.pi / 8),
                y + (r if k % 2 == 0 else r * 0.5) * math.sin(k * math.pi / 8)) for k in range(16)]
        d.polygon(pts, fill=col + (int(230 * (1 - 0.6 * u)),))
    elif tipo == "rayo":
        if math.sin(t * 20) > -0.2:
            d.line([(x, y - 300), (x - 60, y - 100), (x + 40, y - 80), (x - 40, y + 150)], fill=col, width=18)
    elif tipo == "chorro_burbujas":
        for k in range(8):
            yy = y - ((u * 600 + k * 70) % 600)
            xx = x + 40 * math.sin(k + t * 3)
            r = 10 + k * 2
            d.ellipse((xx - r, yy - r, xx + r, yy + r), outline=(230, 250, 255, 200), width=4)
    elif tipo == "flechas":  # un flujo: tres flechas que avanzan
        for k in range(3):
            fx = x - 300 + ((t * 260 + k * 200) % 600)
            d.line([(fx - 70, y), (fx + 20, y)], fill=col + (235,), width=22)
            d.polygon([(fx + 20, y - 38), (fx + 75, y), (fx + 20, y + 38)], fill=col + (235,))
    return img


# ---------------------------------------------------------------- personajes
_cache = {}


def _sprite(sprites, actor, expr, ancho, espejo):
    clave = (actor, expr, int(ancho / 8), espejo)
    if clave not in _cache:
        base = sprites[(actor, expr)]
        alto = max(1, int(base.height * ancho / base.width))
        im = base.resize((max(1, int(ancho)), alto), Image.LANCZOS)
        if espejo:
            im = im.transpose(Image.FLIP_LEFT_RIGHT)
        _cache[clave] = im
    return _cache[clave]


def _actor(img, sprites, ac, u, t, cam):
    (x0, y0), (x1, y1) = ac["desde"][:2], ac["hasta"][:2]
    acc = ac["accion"]
    e = _suave(u) if acc not in ("huir", "perseguir") else u ** 1.6
    x, y = (x0 + (x1 - x0) * e) * W, (y0 + (y1 - y0) * e) * H
    ancho = max(0.08, min(0.7, ac["tam"])) * W
    giro, alfa = 0.0, 1.0
    if acc in ("nadar", "flotar", "volar", "perseguir"):
        y += 18 * math.sin(t * 3)
        giro = 4 * math.sin(t * 2.5)
    elif acc == "caminar":
        y -= abs(math.sin(t * 8)) * 22
    elif acc == "saltar":
        y -= abs(math.sin(u * math.pi * 2)) * 220
    elif acc == "temblar":
        x += 12 * math.sin(t * 60)
    elif acc == "girar":  # solo los objetos dan la vuelta completa; los seres vivos se balancean
        giro = 360 * u if ac.get("_rol") == "objeto" else 12 * math.sin(t * 5)
    elif acc == "crecer":
        ancho *= 0.6 + 0.6 * _suave(u)
    elif acc == "encoger":
        ancho *= 1.2 - 0.7 * _suave(u)
    elif acc == "huir":
        giro = -8
    elif acc == "saludar":
        giro = 8 * math.sin(t * 8)
    elif acc == "comer":
        ancho *= 1 + 0.06 * math.sin(t * 14)
    elif acc == "aparecer":
        ancho *= _suave(u / 0.3)
    elif acc == "desaparecer":
        alfa = 1 - _suave(u)
    elif acc == "quieto":
        ancho *= 1 + 0.02 * math.sin(t * 2)
    # la cámara también afecta a los personajes (zoom y temblor), como si estuvieran en la capa media
    dx, dy, z = cam
    zm = 1 + (z - 1) * PARALLAX["medio"]
    x = W / 2 + (x - W / 2) * zm
    y = H / 2 + (y - H / 2) * zm
    ancho *= zm
    if abs(dx) < 20 and abs(dy) < 20:  # temblor o vaivén: se mueve con la cámara
        x -= dx * PARALLAX["medio"]
        y -= dy * PARALLAX["medio"]
    if ancho < 4 or alfa <= 0.02:
        return img
    espejo = x1 < x0 - 0.02  # los dibujos miran a la derecha; si va a la izquierda se voltea
    sp = _sprite(sprites, ac["actor"], ac["expresion"], ancho, espejo)
    if giro:
        sp = sp.rotate(-giro if espejo else giro, resample=Image.BICUBIC, expand=True)
    if alfa < 1:
        sp = sp.copy()
        sp.putalpha(sp.getchannel("A").point(lambda p: int(p * alfa)))
    img.alpha_composite(sp, (int(x - sp.width / 2), int(y - sp.height / 2)))
    ac["_pos"] = (x, y, sp.height, alfa)
    return img


def _etiqueta(d, nombre, x, y_pie, alfa, y_cabeza=None):
    """Etiqueta con el nombre del personaje, como en las caricaturas. Va debajo de los pies; si ahí
    chocaría con los subtítulos, va encima de la cabeza."""
    txt = nombre.upper()
    caja = d.textbbox((0, 0), txt, font=FUENTE_NOMBRE)
    ancho, alto = caja[2] - caja[0] + 50, caja[3] - caja[1] + 30
    x0 = max(10, min(W - ancho - 10, x - ancho / 2))
    y0 = y_pie + 15
    if y0 + alto > H - 560 and y_cabeza is not None:
        y0 = max(330, y_cabeza - alto - 20)
    a = int(255 * alfa)
    d.rounded_rectangle((x0 + 6, y0 + 8, x0 + ancho + 6, y0 + alto + 8), 22, fill=(0, 0, 0, int(a * 0.35)))
    d.rounded_rectangle((x0, y0, x0 + ancho, y0 + alto), 22, fill=(255, 212, 0, a), outline=(20, 20, 30, a), width=6)
    d.text((x0 + ancho / 2, y0 + alto / 2), txt, font=FUENTE_NOMBRE, fill=(20, 20, 30, a), anchor="mm")


# ---------------------------------------------------------------- un cuadro
def _componer(guion, idx, u, t, golpe=0.0):
    sprites = guion["sprites"]
    esc = guion["_escenas"][idx]
    eid = esc["escenario"]
    info = next(e for e in guion["escenarios"] if e["id"] == eid)
    ambiente = info.get("ambiente") or []
    dx, dy, z = _camara(esc["camara"], u, t)
    z *= 1 + 0.07 * golpe  # golpe de cámara al empezar una escena nueva en el mismo lugar
    lat = _latido(t) if "latidos" in ambiente else 0.0
    z *= 1 + 0.02 * lat
    cam = (dx, dy, z)
    # fondo con profundidad: lejos (deriva lenta) → medio (se mece con el viento) → frente (se mece más)
    img = _capa(sprites[("esc", eid, "lejos")], dx + 25 * math.sin(t * 0.13), dy, z, PARALLAX["lejos"]).convert("RGBA")
    d = ImageDraw.Draw(img, "RGBA")
    _particulas(d, info["particulas"], t)
    viento = (22 * math.sin(t * 0.7), 12 * math.sin(t * 0.9))
    medio = _capa(sprites[("esc", eid, "medio")], dx, dy, z * (1 + 0.02 * lat), PARALLAX["medio"], viento)
    img.alpha_composite(medio)
    img = _ambiente(img, [a for a in ambiente if a != "latidos"], t, dx, dy)
    if lat > 0.01:  # el lugar late: un leve brillo rojizo con cada latido
        img = Image.alpha_composite(img, Image.new("RGBA", (W, H), (255, 60, 80, int(34 * lat))))
    d = ImageDraw.Draw(img, "RGBA")

    efectos = [e for e in esc["efectos"] if e["tipo"] != "ninguno"]
    for ef in efectos:  # las nubes van detrás de los personajes
        if ef["tipo"] == "nube":
            img = _efecto(img, d, ef, u, t)
    roles = {a["id"]: a["rol"] for a in guion["actores"]}
    nombres = {a["id"]: a["nombre"].strip() for a in guion["actores"]}
    if "_primera" not in guion:  # escena donde aparece cada personaje por primera vez
        guion["_primera"] = {}
        for k, e in enumerate(guion["_escenas"]):
            for a in e["acciones"]:
                guion["_primera"].setdefault(a["actor"], k)
    etiquetas = []
    for ac in esc["acciones"]:
        ac2 = dict(ac, _rol=roles.get(ac["actor"]))
        img = _actor(img, sprites, ac2, u, t, cam)
        if nombres.get(ac["actor"]) and guion["_primera"].get(ac["actor"]) == idx and "_pos" in ac2:
            etiquetas.append((nombres[ac["actor"]], ac2["_pos"]))

    frente = _capa(sprites[("esc", eid, "frente")], dx, dy, z, PARALLAX["frente"],
                   (26 * math.sin(t * 1.1), 10 * math.sin(t * 1.4)))
    img.alpha_composite(frente)
    d = ImageDraw.Draw(img, "RGBA")
    for ef in efectos:
        if ef["tipo"] != "nube":
            img = _efecto(img, d, ef, u, t)
    for nombre, (x, y, alto, alfa) in etiquetas:  # nombre en pantalla al presentarlo
        vis = min(1.0, u / 0.08, (0.75 - u) / 0.1) * alfa
        if vis > 0.02:
            _etiqueta(d, nombre, x, y + alto / 2, vis, y_cabeza=y - alto / 2)
    return img


def cuadro(guion, idx, u, t, dur=None):
    """Cuadro final: con transición si la escena cambia de escenario."""
    escs = guion["_escenas"]
    dentro = u * dur if dur else 99.0
    mismo_lugar = idx > 0 and escs[idx]["escenario"] == escs[idx - 1]["escenario"]
    golpe = 1 - _suave(dentro / GOLPE) if mismo_lugar and dentro < GOLPE else 0.0
    img = _componer(guion, idx, u, t, golpe)
    if idx > 0 and dur and not mismo_lugar:
        if dentro < TRANSICION:  # transición: el escenario anterior se desliza y se desvanece
            k = _suave(dentro / TRANSICION)
            prev = _componer(guion, idx - 1, 1.0, t)
            img = Image.blend(prev, img, k)
            if k < 0.5:  # pequeño "flash" de cámara
                capa = Image.new("RGBA", (W, H), (255, 255, 255, int(120 * (1 - abs(k - 0.25) * 4))))
                img = Image.alpha_composite(img, capa)
    return img.convert("RGB")


def _escena_cierre(guion):
    prota = next(a for a in guion["actores"] if a["rol"] == "protagonista")
    ult = guion["escenas"][-1]
    pos = next((a["hasta"] for a in ult["acciones"] if a["actor"] == prota["id"]), [0.5, 0.45])
    return {"texto": config.CIERRE, "escenario": ult["escenario"], "camara": "acercar",
            "efectos": [{"tipo": "corazones", "x": 0.5, "y": 0.3, "color": "#ff5078"}],
            "acciones": [{"actor": prota["id"], "expresion": "feliz", "accion": "saludar",
                          "desde": pos, "hasta": [0.5, 0.45], "tam": 0.45}]}


# ================================================================ 4. control de calidad visual
def revisar_visual(guion, tiempos):
    """Una IA mira un cuadro de cada escena y confirma que se ve bien y coincide con la voz."""
    imagenes = []
    for k in range(min(8, len(guion["escenas"]))):
        s, dur = tiempos[k]
        imagenes.append(cuadro(guion, k, 0.6, s + dur * 0.6))
    return revisar_imagenes(guion, imagenes)


def revisar_imagenes(guion, imagenes):
    """Revisión visual a partir de un cuadro por escena (sirve para 2D y 3D)."""
    hoja = Image.new("RGB", (270 * 4, 480 * 2), "white")
    for k, im in enumerate(imagenes[:8]):
        hoja.paste(im.convert("RGB").resize((270, 480)), ((k % 4) * 270, (k // 4) * 480))
    buf = io.BytesIO()
    hoja.save(buf, "JPEG", quality=85)
    prota = next(a for a in guion["actores"] if a["rol"] == "protagonista")
    escenas = "\n".join(f"{i + 1}. {e['texto']}" for i, e in enumerate(guion["escenas"][:8]))
    contenido = [
        {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                     "data": base64.b64encode(buf.getvalue()).decode()}},
        {"type": "text", "text": PROMPT_REVISION_VISUAL.replace("__PROTA__", f"{prota['nombre']} ({prota['que_es']})")
         .replace("__ESCENAS__", escenas)},
    ]
    rev = _pedir_json_largo(guion["_client"], contenido, ESQUEMA_REVISION_VISUAL, max_tokens=4000)
    if not rev["aprobado"]:
        raise ErrorCalidad("La revisión visual encontró problemas: " + " | ".join(rev["problemas"]))
    return "Revisión visual por IA: cada escena coincide con la narración"


# ================================================================ 5. video
def preparar_voces(guion, P):
    """Escenas finales (con el cierre si toca) + la voz de cada una. Devuelve (audios, trozos, tiempos, total)."""
    con_cierre = (guion.get("variante") or {}).get("final", "pregunta_y_cierre") == "pregunta_y_cierre"
    guion["_escenas"] = guion["escenas"] + ([_escena_cierre(guion)] if con_cierre else [])
    guion.pop("_primera", None)
    audios, trozos, tiempos, t0 = [], [], [], 0.0
    for i, esc in enumerate(guion["_escenas"]):
        mp3 = P.WORK / f"a{i}.mp3"
        palabras = P.generar_voz(esc["texto"], mp3)
        dur = P.duracion(mp3)
        trozos += P.trozos_subtitulos(esc["texto"], palabras, t0, dur)
        audios.append(mp3)
        tiempos.append((t0, dur))
        t0 += dur
    return audios, trozos, tiempos, t0


def terminar_video(guion, P, anim, audios, trozos, tiempos, t0, salida):
    """Subtítulos + efectos de sonido + música + voz sobre la animación ya hecha (2D o 3D)."""
    P.escribir_ass(trozos, guion.get("titulo", ""), P.WORK / "subs.ass", abajo=True)
    eventos = []  # (segundo, tipo, volumen)
    for k, esc in enumerate(guion["escenas"]):
        fx = esc.get("sfx") or {}
        tipo = fx.get("tipo", "ninguno")
        if tipo == "ninguno":
            continue
        s, dur = tiempos[k]
        if tipo == "riser":      # termina justo cuando empieza la escena siguiente (el giro)
            eventos.append((s + dur, "riser_fin", fx["volumen"]))
        elif tipo in ("whoosh", "swoosh"):
            eventos.append((s - 0.2, tipo, fx["volumen"]))
        elif tipo == "boom":
            eventos.append((0.0, tipo, fx["volumen"]))
        else:
            eventos.append((s + 0.12, tipo, fx["volumen"]))
    P.montar([anim], audios, salida, t0, sfx=eventos, mood=guion.get("musica_mood"))


def crear_video(guion, salida, P):
    """Voz + animación + subtítulos + barra. Devuelve (segundos, controles)."""
    audios, trozos, tiempos, t0 = preparar_voces(guion, P)
    controles = []
    if config.REVISION_VISUAL and guion.get("_client"):
        controles.append(revisar_visual(guion, tiempos))
        marcar_fase("revisión visual")

    anim = P.WORK / "anim.mp4"
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset",
                           "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-r", "30", str(anim)],
                          stdin=subprocess.PIPE)
    _cache.clear()
    try:
        for f in range(int(t0 * FPS) + 1):
            t = f / FPS
            idx = next((k for k, (s, dur) in enumerate(tiempos) if s <= t < s + dur), len(tiempos) - 1)
            s, dur = tiempos[idx]
            ff.stdin.write(cuadro(guion, idx, (t - s) / dur, t, dur).tobytes())
    finally:
        ff.stdin.close()
        ff.wait()
    if ff.returncode != 0:
        raise RuntimeError("ffmpeg falló al crear la animación")
    terminar_video(guion, P, anim, audios, trozos, tiempos, t0, salida)
    controles.append(f"Animación: {len(guion['escenarios'])} escenarios con profundidad y cámara en movimiento")
    return t0, controles
