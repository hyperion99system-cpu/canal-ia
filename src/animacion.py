"""Shorts animados estilo "Mario el calamar".

1. La IA escribe una historia con un personaje y un plan de animación por escena.
2. La IA dibuja los personajes (3 expresiones) y el fondo en SVG.
3. Aquí se anima todo cuadro por cuadro (Pillow) y se pasa a ffmpeg.
4. Control de calidad: los SVG deben verse bien y una IA revisa los cuadros clave.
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


class ErrorCalidad(RuntimeError):
    """Algo no pasó el control de calidad: se reintenta con otro guion."""


EXPRESIONES = ["normal", "feliz", "asustado"]
ACCIONES = ["quieto", "nadar", "flotar", "caminar", "volar", "saltar", "temblar", "girar", "crecer",
            "encoger", "huir", "perseguir", "saludar", "comer", "aparecer", "desaparecer"]
EFECTOS = ["ninguno", "nube", "pregunta", "exclamacion", "corazones", "brillos", "velocidad",
           "explosion", "rayo", "zzz", "burbujas"]
PARTICULAS = ["burbujas", "estrellas", "polvo", "nieve", "chispas", "ninguna"]

# ---------------------------------------------------------------- 1. historia + plan
_PUNTO = {"type": "array", "items": {"type": "number"}}
ESQUEMA_HISTORIA = {
    "type": "object",
    "properties": {
        "tema": {"type": "string"},
        "titulo": {"type": "string"},
        "descripcion": {"type": "string"},
        "tags": {"type": "array", "items": {"type": "string"}},
        "fondo": {
            "type": "object",
            "properties": {"lugar": {"type": "string"}, "particulas": {"type": "string", "enum": PARTICULAS}},
            "required": ["lugar", "particulas"], "additionalProperties": False,
        },
        "actores": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "nombre": {"type": "string"},
                    "que_es": {"type": "string"},
                    "rol": {"type": "string", "enum": ["protagonista", "secundario", "objeto"]},
                },
                "required": ["id", "nombre", "que_es", "rol"], "additionalProperties": False,
            },
        },
        "escenas": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "texto": {"type": "string"},
                    "acciones": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "actor": {"type": "string"},
                                "expresion": {"type": "string", "enum": EXPRESIONES},
                                "accion": {"type": "string", "enum": ACCIONES},
                                "desde": _PUNTO,
                                "hasta": _PUNTO,
                                "tam": {"type": "number"},
                            },
                            "required": ["actor", "expresion", "accion", "desde", "hasta", "tam"],
                            "additionalProperties": False,
                        },
                    },
                    "efectos": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "tipo": {"type": "string", "enum": EFECTOS},
                                "x": {"type": "number"}, "y": {"type": "number"},
                                "color": {"type": "string"},
                            },
                            "required": ["tipo", "x", "y", "color"], "additionalProperties": False,
                        },
                    },
                },
                "required": ["texto", "acciones", "efectos"], "additionalProperties": False,
            },
        },
    },
    "required": ["tema", "titulo", "descripcion", "tags", "fondo", "actores", "escenas"],
    "additionalProperties": False,
}

PROMPT_HISTORIA = """Eres el guionista y director de animación de __CANAL__, un canal de YouTube Shorts
animados de __NICHO__, narrado en __IDIOMA__. Hoy toca la serie: "__SERIE__".

Crea UN short nuevo en formato PREGUNTA ("¿Por qué...?", "¿Qué pasaría si...?", "¿Cómo es posible...?")
contado como un CUENTO ANIMADO con un personaje con nombre propio. Ejemplo del estilo:
"¿Por qué los calamares lanzan tinta? Te lo cuento con Mario. Este es Mario, un calamar. Todas las
noches sale a cazar camarones. Pero hoy un pez enorme lo vigila... Mario se asusta tanto que cambia de
color... y entonces, ¡pum!, suelta una nube de tinta." Lo que le pasa al personaje es lo que pasa de
verdad en la naturaleza, la historia o la ciencia: la historia sirve para explicar el dato real.

PROHIBIDO repetir o parecerse a estos temas ya publicados:
__USADOS__

Estructura obligatoria (5 a 7 escenas):
1. Escena 1: haz LA PREGUNTA y presenta al personaje por su nombre.
2. Escenas del medio: la historia que responde la pregunta con datos reales, paso a paso.
3. Penúltima escena: un dato extra todavía más sorprendente ("y lo más loco es que...").
4. Última escena: una pregunta corta para comentar.
NO escribas despedida ni el nombre del canal: el cierre lo agrega el programa.

Reglas del texto:
- Narración total entre __MIN__ y __MAX__ palabras, frases cortas, tono de cuento, cercano y enérgico.
- Solo datos verificables y ampliamente aceptados. Nada inventado, ni cifras dudosas, ni consejos
  médicos, ni política, ni personas reales vivas.
- Lo lee una voz sintética: TODOS los números con letras, sin siglas, símbolos ni palabras en inglés,
  sin paréntesis ni comillas. Usa comas para pausas.
- "titulo": LA PREGUNTA, empieza con ¿ y termina con ?, máximo 70 caracteres.

Reglas de la animación (formato vertical 9:16):
- "actores": máximo 3. Uno es el protagonista. Los otros pueden ser otro animal, persona, planeta,
  objeto... TODO personaje (protagonista y secundarios) lleva un NOMBRE PROPIO corto, simpático y fácil
  de recordar (ej.: Mario el calamar, Bruno el pez, Luna la tortuga); preséntalo por su nombre en el
  texto la primera vez que aparece. Solo los objetos sin vida llevan nombre "". "id" corto sin espacios.
- En cada escena, "acciones" dice qué hace cada actor que aparece: SU MOVIMIENTO DEBE COINCIDIR CON
  LO QUE DICE EL TEXTO de esa escena (si el texto dice que se asusta: expresion "asustado" y accion
  "temblar"; si escapa: "huir"; si come: "comer"; etc.). Solo actores que deban verse en esa escena.
- "desde"/"hasta": posición [x, y] relativa (0 a 1) al inicio y al final de la escena. Mantén a los
  personajes entre x 0.15-0.85 e y 0.2-0.7 (abajo van los subtítulos). Continuidad: donde termina un
  actor en una escena es donde empieza en la siguiente.
- "girar" es SOLO para objetos que giran de verdad (planetas, ruedas, monedas...), nunca para animales
  ni personas. Para un animal contento usa "saltar" o "quieto"; pensando, "quieto" con efecto "pregunta".
- "tam": tamaño relativo al ancho (protagonista 0.35-0.5, secundarios 0.25-0.45, objetos 0.1-0.25).
- "efectos": 0 a 2 por escena, que refuercen lo que pasa (nube de tinta/humo con su color, "pregunta"
  sobre alguien confundido, "exclamacion" en un susto, "corazones", "brillos", "velocidad" al huir,
  "explosion", "rayo", "zzz" al dormir, "burbujas"). "color" en hexadecimal (#rrggbb).
- "fondo.lugar": dónde ocurre (ej.: "fondo del mar de noche", "espacio con planetas", "selva").
"""

ESQUEMA_DIBUJOS = {
    "type": "object",
    "properties": {
        "fondo_svg": {"type": "string"},
        "actores": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "svg_normal": {"type": "string"},
                    "svg_feliz": {"type": "string"},
                    "svg_asustado": {"type": "string"},
                },
                "required": ["id", "svg_normal", "svg_feliz", "svg_asustado"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["fondo_svg", "actores"],
    "additionalProperties": False,
}

PROMPT_DIBUJOS = """Eres ilustrador de dibujos animados infantiles. Dibuja en SVG los personajes y el fondo
de este short, en estilo caricatura plana y simpática (como un dibujo animado para niños): formas
redondeadas, colores vivos, contorno oscuro grueso (stroke-width 6 a 10), ojos grandes y expresivos con
brillo blanco en las pupilas.

Fondo: __LUGAR__
Actores:
__ACTORES__

Reglas para cada actor (svg_normal, svg_feliz, svg_asustado):
- viewBox="0 0 400 400", fondo TRANSPARENTE, el dibujo centrado y ocupando entre el 50 y el 90 % del cuadro.
- De cuerpo entero, mirando hacia la DERECHA (vista de lado o tres cuartos).
- Las tres versiones son el MISMO dibujo; solo cambia la cara: normal (ojos abiertos, sonrisa leve),
  feliz (ojos cerrados en arco ^ ^, gran sonrisa, mejillas rosadas), asustado (ojos muy abiertos con
  pupilas pequeñas, boca en O, gotas de sudor, colores un poco más pálidos).
- Si el actor es un objeto sin cara, repite el mismo SVG en las tres.
- Debe reconocerse al instante qué es (un calamar debe parecer calamar, un planeta un planeta, etc.).
Reglas para fondo_svg:
- viewBox="0 0 1080 1920", cubre TODO el cuadro (empieza con un rect de fondo o degradado completo).
- Solo el escenario, SIN personajes ni texto. Detalles en los bordes y abajo; el centro más despejado.
Reglas técnicas: SVG válido y autocontenido (sin <image>, sin enlaces externos, sin <text>, sin
scripts, sin fuentes). Usa solo path, circle, ellipse, rect, polygon, line, g y gradientes.
"""

ESQUEMA_REVISION_VISUAL = {
    "type": "object",
    "properties": {
        "aprobado": {"type": "boolean"},
        "problemas": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["aprobado", "problemas"],
    "additionalProperties": False,
}

PROMPT_REVISION_VISUAL = """Eres el control de calidad de un canal de dibujos animados educativos.
La imagen muestra un cuadro de cada escena de un short (en orden, de izquierda a derecha y de arriba
abajo). El protagonista es __PROTA__. Esto dice la voz en cada escena:
__ESCENAS__

Aprueba (aprobado=true) si: los dibujos se ven bien (no rotos, no vacíos, no manchas sin sentido), los
personajes se reconocen, y lo que se ve en cada cuadro es coherente con lo que dice la voz. Sé
razonable: es una caricatura sencilla, no tiene que ser perfecta. En "problemas" explica cada fallo.
"""


def _pedir_json_largo(client, contenido, esquema, max_tokens=32000):
    """Petición larga con streaming (los SVG ocupan mucho)."""
    with client.messages.stream(
        model=config.MODELO_GUION,
        max_tokens=max_tokens,
        messages=[{"role": "user", "content": contenido}],
        output_config={"format": {"type": "json_schema", "schema": esquema}},
    ) as stream:
        msg = stream.get_final_message()
    if msg.stop_reason == "refusal":
        raise ErrorCalidad("La IA rechazó la petición.")
    if msg.stop_reason == "max_tokens":
        raise ErrorCalidad("La respuesta de la IA quedó cortada.")
    return json.loads(next(b.text for b in msg.content if b.type == "text"))


def _validar_plan(data):
    ids = {a["id"] for a in data["actores"]}
    problemas = []
    if not 1 <= len(data["actores"]) <= 3:
        problemas.append(f"{len(data['actores'])} actores (deben ser 1 a 3)")
    if not any(a["rol"] == "protagonista" for a in data["actores"]):
        problemas.append("no hay protagonista")
    for a in data["actores"]:
        if a["rol"] != "objeto" and not a["nombre"].strip():
            problemas.append(f"el personaje {a['id']} no tiene nombre")
    for i, esc in enumerate(data["escenas"]):
        if not esc["acciones"]:
            problemas.append(f"la escena {i + 1} no tiene acciones")
        for ac in esc["acciones"]:
            if ac["actor"] not in ids:
                problemas.append(f"la escena {i + 1} usa un actor que no existe: {ac['actor']}")
            if len(ac["desde"]) != 2 or len(ac["hasta"]) != 2:
                problemas.append(f"posición mal escrita en la escena {i + 1}")
    if problemas:
        raise ErrorCalidad("Plan de animación rechazado: " + "; ".join(problemas))


def generar(historial, serie, P):
    """Historia + plan de animación + dibujos. Devuelve el guion completo con los sprites."""
    import anthropic

    usados = "\n".join(f"- {h['tema']} | {h.get('titulo', '')}" for h in historial[-400:]) or "- (ninguno)"
    prompt = (PROMPT_HISTORIA.replace("__CANAL__", config.CANAL).replace("__SERIE__", serie)
              .replace("__NICHO__", config.NICHO).replace("__IDIOMA__", config.IDIOMA)
              .replace("__USADOS__", usados).replace("__MIN__", str(config.PALABRAS_MIN))
              .replace("__MAX__", str(config.PALABRAS_MAX)))
    client = anthropic.Anthropic()
    data = P._pedir_json(client, prompt, ESQUEMA_HISTORIA)
    controles = P.validar_guion(data)
    _validar_plan(data)
    P.revisar_tema_nuevo(data, historial)
    controles.append("Tema nuevo: no se parece a ninguno publicado")

    if config.VERIFICAR_DATOS:
        guion_txt = data["titulo"] + "\n" + "\n".join(e["texto"] for e in data["escenas"])
        rev = P._pedir_json(client, P.REVISION.replace("__GUION__", guion_txt), P.ESQUEMA_REVISION)
        if not rev["aprobado"]:
            raise P.ErrorCalidad("La verificación de datos encontró problemas: " + " | ".join(rev["problemas"]))
        controles.append("Datos revisados por una segunda IA: aprobados")

    actores_txt = "\n".join(f"- id \"{a['id']}\": {a['que_es']}" + (f" llamado {a['nombre']}" if a["nombre"] else "")
                            for a in data["actores"])
    dibujos = _pedir_json_largo(client, PROMPT_DIBUJOS.replace("__LUGAR__", data["fondo"]["lugar"])
                                .replace("__ACTORES__", actores_txt), ESQUEMA_DIBUJOS)
    data["sprites"] = preparar_sprites(dibujos, data)
    controles.append(f"Dibujos: {len(data['actores'])} personajes x 3 expresiones + fondo, todos válidos")
    data["controles"] = controles
    data["serie"] = serie
    data["_client"] = client
    return data


# ---------------------------------------------------------------- 2. dibujos → imágenes
def _svg_a_imagen(svg, ancho, alto):
    if re.search(r"<\s*(script|image|foreignObject)|href\s*=\s*[\"']https?:", svg, re.I):
        raise ErrorCalidad("Un dibujo trae elementos no permitidos")
    try:
        png = resvg_png(svg, ancho, alto)
        return Image.open(io.BytesIO(png)).convert("RGBA")
    except Exception as e:  # noqa: BLE001
        raise ErrorCalidad(f"Un dibujo SVG no se pudo dibujar: {e}") from e


def resvg_png(svg, ancho, alto):
    import resvg_py
    b = resvg_py.svg_to_bytes(svg_string=svg, width=ancho, height=alto)
    return bytes(b)


def _cobertura(img):
    alfa = img.getchannel("A").resize((100, 100))
    return sum(1 for p in alfa.getdata() if p > 30) / 10000


def preparar_sprites(dibujos, data):
    fondo = _svg_a_imagen(dibujos["fondo_svg"], W, H)
    if _cobertura(fondo) < 0.9:
        raise ErrorCalidad("El fondo no cubre toda la pantalla")
    sprites = {"__fondo__": fondo}
    por_id = {d["id"]: d for d in dibujos["actores"]}
    for a in data["actores"]:
        d = por_id.get(a["id"])
        if not d:
            raise ErrorCalidad(f"Falta el dibujo del actor {a['id']}")
        for expr in EXPRESIONES:
            img = _svg_a_imagen(d[f"svg_{expr}"], 600, 600)
            cob = _cobertura(img)
            if not 0.04 <= cob <= 0.97:
                raise ErrorCalidad(f"El dibujo de {a['id']} ({expr}) está vacío o mal hecho ({cob:.0%})")
            caja = img.getbbox()
            sprites[(a["id"], expr)] = img.crop(caja) if caja else img
    return sprites


# ---------------------------------------------------------------- 3. animación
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
_rnd = random.Random(11)
PARTS = [(_rnd.uniform(0, W), _rnd.uniform(0, H), _rnd.uniform(4, 16), _rnd.uniform(30, 110), _rnd.uniform(0, 6))
         for _ in range(34)]


def _color(hexa, defecto=(20, 15, 30)):
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", (hexa or "").strip())
    return tuple(int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4)) if m else defecto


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


def _efecto(img, d, ef, u, t):
    """Dibuja un efecto. Devuelve la imagen (algunos efectos componen capas)."""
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
    elif tipo == "burbujas":
        for k in range(8):
            yy = y - ((u * 600 + k * 70) % 600)
            xx = x + 40 * math.sin(k + t * 3)
            r = 10 + k * 2
            d.ellipse((xx - r, yy - r, xx + r, yy + r), outline=(230, 250, 255, 200), width=4)
    return img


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


def _actor(img, sprites, ac, u, t):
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


FUENTE_NOMBRE = _fuente(58)


def _etiqueta(d, nombre, x, y_pie, alfa):
    """Etiqueta con el nombre del personaje, como en las caricaturas."""
    txt = nombre.upper()
    caja = d.textbbox((0, 0), txt, font=FUENTE_NOMBRE)
    ancho, alto = caja[2] - caja[0] + 50, caja[3] - caja[1] + 30
    x0 = max(10, min(W - ancho - 10, x - ancho / 2))
    y0 = min(H - 420, y_pie + 15)
    a = int(255 * alfa)
    d.rounded_rectangle((x0 + 6, y0 + 8, x0 + ancho + 6, y0 + alto + 8), 22, fill=(0, 0, 0, int(a * 0.35)))
    d.rounded_rectangle((x0, y0, x0 + ancho, y0 + alto), 22, fill=(255, 212, 0, a), outline=(20, 20, 30, a), width=6)
    d.text((x0 + ancho / 2, y0 + alto / 2), txt, font=FUENTE_NOMBRE, fill=(20, 20, 30, a), anchor="mm")


def cuadro(guion, idx, u, t):
    sprites = guion["sprites"]
    fondo = sprites["__fondo__"]
    esc = guion["_escenas"][idx]
    img = fondo.copy()
    d = ImageDraw.Draw(img, "RGBA")
    _particulas(d, guion["fondo"]["particulas"], t)
    efectos = [e for e in esc["efectos"] if e["tipo"] != "ninguno"]
    for ef in efectos:  # las nubes van detrás de los personajes
        if ef["tipo"] == "nube":
            img = _efecto(img, d, ef, u, t)
            d = ImageDraw.Draw(img, "RGBA")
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
        img = _actor(img, sprites, ac2, u, t)
        if nombres.get(ac["actor"]) and guion["_primera"].get(ac["actor"]) == idx and "_pos" in ac2:
            etiquetas.append((nombres[ac["actor"]], ac2["_pos"]))
    d = ImageDraw.Draw(img, "RGBA")
    for nombre, (x, y, alto, alfa) in etiquetas:  # nombre en pantalla al presentarlo
        vis = min(1.0, u / 0.08, (0.75 - u) / 0.1) * alfa
        if vis > 0.02:
            _etiqueta(d, nombre, x, y + alto / 2, vis)
    for ef in efectos:
        if ef["tipo"] != "nube":
            img = _efecto(img, d, ef, u, t)
    return img.convert("RGB")


def _escena_cierre(guion):
    prota = next(a for a in guion["actores"] if a["rol"] == "protagonista")
    ult = guion["escenas"][-1]["acciones"]
    pos = next((a["hasta"] for a in ult if a["actor"] == prota["id"]), [0.5, 0.45])
    return {"texto": config.CIERRE, "efectos": [{"tipo": "corazones", "x": 0.5, "y": 0.3, "color": "#ff5078"}],
            "acciones": [{"actor": prota["id"], "expresion": "feliz", "accion": "saludar",
                          "desde": pos, "hasta": [0.5, 0.45], "tam": 0.45}]}


def revisar_visual(guion, tiempos):
    """Una IA mira un cuadro de cada escena y confirma que se ve bien y coincide con la voz."""
    hoja = Image.new("RGB", (270 * 4, 480 * 2), "white")
    for k in range(min(8, len(guion["escenas"]))):
        s, dur = tiempos[k]
        im = cuadro(guion, k, 0.6, s + dur * 0.6).resize((270, 480))
        hoja.paste(im, ((k % 4) * 270, (k // 4) * 480))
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


def crear_video(guion, salida, P):
    """Voz + animación + subtítulos + barra. Devuelve (segundos, controles)."""
    guion["_escenas"] = guion["escenas"] + [_escena_cierre(guion)]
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
    controles = []
    if config.REVISION_VISUAL and guion.get("_client"):
        controles.append(revisar_visual(guion, tiempos))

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
            ff.stdin.write(cuadro(guion, idx, (t - s) / dur, t).tobytes())
    finally:
        ff.stdin.close()
        ff.wait()
    if ff.returncode != 0:
        raise RuntimeError("ffmpeg falló al crear la animación")
    P.escribir_ass(trozos, guion.get("titulo", ""), P.WORK / "subs.ass", abajo=True)
    P.montar([anim], audios, salida, t0)
    return t0, controles
