"""Shorts en 3D de Neuroigma (como la "fábrica" del video: la IA escribe la escena en Three.js).

1. La historia y el plan de animación son los mismos que en 2D (animacion.generar_historia).
2. La IA escribe, para cada personaje y cada escenario, un trozo de código Three.js usando las
   ayudas M del motor (esferas, cápsulas, conos... con estilo de dibujo animado y borde).
3. El motor (motor3d/motor.html) pone cámaras, movimientos, caras con 6 expresiones, partículas,
   ambiente vivo, efectos y nombres. Se renderiza en Chromium sin pantalla (sin GPU, gratis en
   GitHub) cuadro a cuadro y se monta igual que el 2D: voz, subtítulos, efectos y música.
Si algo falla, el programa vuelve a intentarlo y, si no, hace el video en 2D (nunca se para el canal).
"""
import base64
import functools
import http.server
import io
import pathlib
import socket
import subprocess
import threading

from PIL import Image

import animacion as A
import config

MOTOR_DIR = pathlib.Path(__file__).resolve().parent / "motor3d"
FPS = 24
W, H = 1080, 1920
RENDER = [720, 1280]          # se renderiza a 720p y se escala (los bordes y la capa 2D van a 1080p)

AYUDAS = """AYUDAS DISPONIBLES (objeto M). Todas devuelven mallas con estilo de dibujo animado (sombreado en
3 tonos + borde oscuro automático). Colores en "#rrggbb". Medidas en metros.
- M.esfera(r, color, o)            - M.caja(ancho, alto, fondo, color, o)   - M.cajaRedonda(ancho, alto, fondo, color, o)
- M.cilindro(rArriba, rAbajo, alto, color, o)   - M.cono(r, alto, color, o)   - M.capsula(r, largo, color, o)
- M.toro(r, grosor, color, {arco})  - M.icosaedro(r, color, {detalle: 0})  (piedras, cristales, low-poly)
- M.plano(ancho, fondo, color)      (horizontal, para charcos, alfombras, caminos)
- M.torno([[radio, altura], ...], color)   (formas de revolución: jarrones, troncos, cuerpos de calamar)
- M.extruir([[x, y], ...], grosor, color)  (silueta 2D con grosor: hojas, aletas, alas, estrellas)
- M.grupo(...objetos)   - M.pos(obj, x, y, z)   - M.rot(obj, x, y, z) (radianes)   - M.esc(obj, x, y, z)
- M.dispersar(n, (i, azar) => objeto)  (repite: bosques, rocas, estrellas; azar() da 0..1)
- M.azar()   - THREE (la librería completa, por si hace falta)
Opciones o: {sinBorde: true} (detalles pequeños), {brillo: "#color"} (cosas que emiten luz),
{opacidad: 0.5} (agua, cristal, humo)."""

PROMPT_ACTOR = """Eres modelador 3D de dibujos animados del canal Neuroigma (estilo: {estilo}).
Escribe el CUERPO de este personaje en JavaScript con Three.js:
{actor}

{ayudas}

REGLAS:
- El código es el CUERPO de una función: usa M y THREE y termina con
  return {{ grupo: g, cabeza: {{ x, y, z, r }} }};
- Pies (o la base) en y = 0, altura total cerca de 2 metros, mirando hacia +Z (hacia la cámara).
- SIN ojos, boca ni cejas: la cara la pone el motor. En "cabeza" indica el centro de la zona donde va la cara
  (x, y, z) y su radio r (0.3 a 0.7). Si es un objeto sin cara (planeta, roca), pon cabeza: null.
- Que se reconozca al instante qué es: formas redondeadas, simpáticas, proporciones de caricatura
  (cabeza grande), colores vivos y saturados con 2 o 3 tonos, algún detalle propio (manchas, rayas, aletas).
- Entre 6 y 40 piezas. Sin bucles infinitos, sin texto, sin cargar archivos ni imágenes.
Devuelve SOLO el JSON pedido."""

PROMPT_ESCENARIO = """Eres escenógrafo 3D de dibujos animados del canal Neuroigma (estilo: {estilo}).
Escribe el DECORADO de este escenario en JavaScript con Three.js:
{escenario}

{ayudas}

REGLAS:
- El código es el CUERPO de una función: usa M y THREE y termina con return {{ grupo: g }};
  (si el suelo debe ser otra cosa que un plano liso, constrúyelo tú y devuelve {{ grupo: g, sinSuelo: true }}).
- La cámara mira desde z = +7.5, a 1.7 m de altura, hacia el centro. Los personajes ocupan el centro
  (x de -2 a 2, z de -1.5 a 1.5): ahí NO pongas nada alto. Decora alrededor y al fondo: x de -7 a 7,
  z de -14 a -2, y algún detalle bajo en los lados del frente.
- Profundidad en 3 capas: cerca (detalles bajos a los lados), medio (elementos del lugar), lejos
  (montañas, edificios, planetas, rocas grandes). Entre 15 y 80 piezas (usa M.dispersar).
- Colores vivos pero un poco más suaves que los personajes, para que ellos resalten.
- "cielo_arriba" y "cielo_abajo": colores del fondo (degradado). "suelo": color del suelo.
Devuelve SOLO el JSON pedido."""

ESQ_ACTOR = {"type": "object", "properties": {"codigo": {"type": "string"}},
             "required": ["codigo"], "additionalProperties": False}
ESQ_ESCENARIO = {"type": "object",
                 "properties": {"codigo": {"type": "string"}, "cielo_arriba": {"type": "string"},
                                "cielo_abajo": {"type": "string"}, "suelo": {"type": "string"}},
                 "required": ["codigo", "cielo_arriba", "cielo_abajo", "suelo"], "additionalProperties": False}

ESTILO = ("dibujo animado 3D tipo juguete, formas redondeadas y simpáticas, colores vivos, low-poly suave, "
          "nada realista ni tenebroso")


# ================================================================ motor (Chromium sin pantalla)
class Motor:
    """Abre motor.html en Chromium (WebGL por software, sin GPU) y pide cuadros."""

    def __enter__(self):
        from playwright.sync_api import sync_playwright
        class Silencioso(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *a):
                pass
        manejador = functools.partial(Silencioso, directory=str(MOTOR_DIR))
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            puerto = s.getsockname()[1]
        self.http = http.server.ThreadingHTTPServer(("127.0.0.1", puerto), manejador)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.pw = sync_playwright().start()
        self.nav = self.pw.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader",
                                                 "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
        self.page = self.nav.new_page()
        self.errores_js = []
        self.page.on("pageerror", lambda e: self.errores_js.append(str(e)))
        self.page.goto(f"http://127.0.0.1:{puerto}/motor.html")
        self.page.wait_for_function("window.NEURO && window.NEURO.listoParaCargar", timeout=90000)
        return self

    def __exit__(self, *a):
        for cerrar in (self.nav.close, self.pw.stop, self.http.shutdown):
            try:
                cerrar()
            except Exception:  # noqa: BLE001
                pass

    def cargar(self, datos):
        r = self.page.evaluate("d => NEURO.cargar(d)", datos)
        if not r["ok"]:
            raise A.ErrorCalidad("El código 3D no funciona: " + " | ".join(r["errores"])[:600])

    def cuadro_jpg(self, t, calidad=0.9):
        url = self.page.evaluate("([t, q]) => NEURO.cuadro(t, q)", [t, calidad])
        return base64.b64decode(url.split(",", 1)[1])

    def cuadro(self, t):
        return Image.open(io.BytesIO(self.cuadro_jpg(t))).convert("RGB")


def _datos(guion, tiempos):
    esc3d, act3d = guion["_3d"]["escenarios"], guion["_3d"]["actores"]
    return {
        "W": W, "H": H, "render": RENDER,
        "escenarios": [{"id": e["id"], "cielo": [esc3d[e["id"]]["cielo_arriba"], esc3d[e["id"]]["cielo_abajo"]],
                        "suelo": esc3d[e["id"]]["suelo"], "particulas": e.get("particulas", "ninguna"),
                        "ambiente": e.get("ambiente", []), "codigo": esc3d[e["id"]]["codigo"]}
                       for e in guion["escenarios"]],
        "actores": [{"id": a["id"], "nombre": a["nombre"].strip(), "rol": a["rol"], "codigo": act3d[a["id"]]["codigo"]}
                    for a in guion["actores"]],
        "escenas": [{"escenario": e["escenario"], "camara": e["camara"], "acciones": e["acciones"],
                     "efectos": e.get("efectos", []), "inicio": s, "dur": d}
                    for e, (s, d) in zip(guion.get("_escenas") or guion["escenas"], tiempos)],
    }


def _variedad(img):
    """Cuánto varía la imagen (un cuadro vacío o de un solo color da casi 0)."""
    peq = img.resize((54, 96)).convert("L")
    px = list(peq.getdata())
    m = sum(px) / len(px)
    return (sum((p - m) ** 2 for p in px) / len(px)) ** 0.5


# ================================================================ 1. historia + escena 3D
def generar(historial, serie, P):
    data = A.generar_historia(historial, serie, P)
    client, controles = data["_client"], data["controles"]
    act3d, esc3d = {}, {}
    for a in data["actores"]:
        desc = f"id \"{a['id']}\": {a['que_es']}" + (f", llamado {a['nombre']}" if a["nombre"].strip() else "") + \
               f" (rol: {a['rol']})"
        act3d[a["id"]] = A._pedir_json_largo(
            client, PROMPT_ACTOR.format(estilo=ESTILO, actor=desc, ayudas=AYUDAS), ESQ_ACTOR,
            max_tokens=24000, esfuerzo=config.ESFUERZO_DIBUJOS)
    A.marcar_fase("personajes")
    for e in data["escenarios"]:
        desc = f"id \"{e['id']}\": {e['lugar']} (partículas: {e.get('particulas')}, ambiente: {', '.join(e.get('ambiente', []))})"
        esc3d[e["id"]] = A._pedir_json_largo(
            client, PROMPT_ESCENARIO.format(estilo=ESTILO, escenario=desc, ayudas=AYUDAS), ESQ_ESCENARIO,
            max_tokens=24000, esfuerzo=config.ESFUERZO_DIBUJOS)
    A.marcar_fase("fondos")
    data["_3d"] = {"actores": act3d, "escenarios": esc3d}
    # comprobación rápida ANTES de gastar en voces: que todo el código 3D cargue y se vea algo
    tiempos = [(k * 3.0, 3.0) for k in range(len(data["escenas"]))]
    with Motor() as m:
        m.cargar(_datos(data, tiempos))
        vacios = [k + 1 for k, (s, d) in enumerate(tiempos) if _variedad(m.cuadro(s + d * 0.5)) < 6]
        if vacios:
            raise A.ErrorCalidad(f"Escenas 3D vacías o de un solo color: {vacios}")
        if m.errores_js:
            raise A.ErrorCalidad("Errores en el código 3D: " + " | ".join(m.errores_js)[:400])
    controles.append(f"Escena 3D: {len(act3d)} personajes y {len(esc3d)} escenarios escritos en Three.js, todos cargan")
    return data


# ================================================================ 2. video
def crear_video(guion, salida, P):
    audios, trozos, tiempos, t0 = A.preparar_voces(guion, P)
    controles = []
    anim = P.WORK / "anim3d.mp4"
    with Motor() as m:
        m.cargar(_datos(guion, tiempos))
        if config.REVISION_VISUAL and guion.get("_client"):
            imgs = [m.cuadro(s + d * 0.6) for s, d in tiempos[:len(guion["escenas"])]]
            controles.append(A.revisar_imagenes(guion, imgs))
            A.marcar_fase("revisión visual")
        ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-c:v", "mjpeg",
                               "-r", str(FPS), "-i", "-", "-vf", f"scale={W}:{H}", "-c:v", "libx264",
                               "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-r", "30", str(anim)],
                              stdin=subprocess.PIPE)
        try:
            for f in range(int(t0 * FPS) + 1):
                ff.stdin.write(m.cuadro_jpg(f / FPS, 0.9))
        finally:
            ff.stdin.close()
            ff.wait()
        if ff.returncode != 0:
            raise RuntimeError("ffmpeg falló al crear la animación 3D")
    A.terminar_video(guion, P, anim, audios, trozos, tiempos, t0, salida)
    controles.append(f"Animación 3D: {len(guion['escenarios'])} escenarios, cámaras, caras con expresiones y partículas")
    return t0, controles
