# ===== Configuración TÉCNICA del canal =====
# Lo creativo (identidad, estructura de la historia, estilo, series...) está en nucleo.yaml.
import pathlib

import yaml

NUCLEO = yaml.safe_load((pathlib.Path(__file__).resolve().parent.parent / "nucleo.yaml")
                        .read_text(encoding="utf-8"))

_ID = NUCLEO["identidad"]
CANAL = _ID["canal"]
# se dice SIEMPRE al final (lo agrega el programa); se arma con el canal y el lema del núcleo
CIERRE = _ID["cierre"].format(canal=CANAL, lema=_ID["lema"])
NICHO = _ID["nicho"]
IDIOMA = _ID["idioma"]
SERIES = NUCLEO["series"]  # le toca a la que hace más tiempo no sale
BUSQUEDA_CIERRE = "brain neurons glowing"  # solo para el modo "stock"

# Voz gratuita de Microsoft (edge-tts): se elige en el núcleo
VOZ = _ID["voz"]
# Velocidad de la voz: 1.2 = 20 % más rápida (más ritmo = más retención). Cartesia acepta 0.6 a 1.5.
VELOCIDAD = 1.2
VELOCIDAD_VOZ = f"{round((VELOCIDAD - 1) * 100):+d}%"   # lo mismo para la voz gratis (edge-tts)

# Voz de pago Cartesia: se usa sola si existe el secreto CARTESIA_API_KEY en GitHub. Si se acaba el
# saldo o falla, el canal sigue con la voz gratis de arriba (no se para).
CARTESIA_MODELO = "sonic-3.6"
CARTESIA_VOZ = ""          # id de una voz concreta; vacío = la mejor masculina en español automáticamente
CARTESIA_ACENTO = "es-ES"  # acento preferido al elegir sola (es-ES España, es-MX México, es-CO Colombia...)

# Cola: un mismo arranque hace videos seguidos hasta acabar recursos (cuota de YouTube, saldo, tiempo).
MAX_SUBIDAS_DIA = 6        # YouTube deja ~6 subidas al día por la API (10.000 unidades, 1.650 por video)
MINUTOS_MAX_COLA = 300     # no empezar un video nuevo pasado este tiempo (GitHub corta a los 360)
FALLOS_SEGUIDOS_MAX = 2    # si fallan 2 videos seguidos, se para (algo va mal y no hay que gastar más)
HORAS_ENTRE_VIDEOS = 3     # separación mínima entre publicaciones para no saturar al público

# Escenas por video (vienen del núcleo)
ESCENAS_MIN = NUCLEO["formato"]["escenas_min"]
ESCENAS_MAX = NUCLEO["formato"]["escenas_max"]

# Animación: cada cuántos segundos cambia el clip de fondo y cuánto zoom se hace (0.10 = 10 %)
SEGUNDOS_POR_CLIP = 3.0
ZOOM = 0.10
# Segundos que se muestra el título gancho arriba al inicio
SEGUNDOS_TITULO = 3.0

# Modelo de IA para el guion (API de Anthropic)
MODELO_GUION = "claude-sonnet-5-5"

# Largo del guion (viene del núcleo)
PALABRAS_MIN = NUCLEO["formato"]["palabras_min"]
PALABRAS_MAX = NUCLEO["formato"]["palabras_max"]

# True: cada video sale PÚBLICO en cuanto está listo. False: se programa (privado + publishAt)
PUBLICAR_YA = True
# Solo si PUBLICAR_YA = False: horas para revisar antes de que el video se publique solo
HORAS_PARA_APROBAR = 4

# Volumen de la música de fondo (0.0 a 1.0); viene del núcleo. Baja sola cuando habla la voz.
# Pon mp3 libres de derechos en music/chill y music/tension (la IA elige el ánimo de cada video)
VOLUMEN_MUSICA = NUCLEO["sonido"]["volumen_musica"]

# Categoría de YouTube: 27 = Educación, 28 = Ciencia y tecnología
CATEGORIA = "27"

HASHTAGS = _ID["hashtags"]  # vienen del núcleo

# Control de calidad del video final
DURACION_MIN = 20   # segundos
DURACION_MAX = 75   # segundos
VOLUMEN_MIN_DB = -35  # si la voz está más baja que esto, se considera "silencio"
# Revisión de datos con una segunda IA antes de crear el video (True/False)
VERIFICAR_DATOS = True
# Investigación en internet antes de escribir: máximo de búsquedas por video (cada una cuesta 0,01 $)
MAX_BUSQUEDAS = 8
# Cuánto "piensa" la IA al dibujar los SVG: "low" es lo más barato (el razonamiento se cobra como texto).
# Si los dibujos salen peor, prueba "medium". None = lo que venga por defecto (más caro).
ESFUERZO_DIBUJOS = "low"

# Estilo de los videos:
#   "3d"      -> la IA escribe personajes y escenarios en Three.js y el motor los anima (si falla 2 veces, sale en 2D)
#   "animado" -> dibujos 2D en SVG (estilo Mario el calamar)
#   "stock"   -> clips de video de Pixabay
MODO = "3d"
# Una IA mira los cuadros del video animado y revisa que coincidan con la narración
REVISION_VISUAL = True
# Si la animación falla 3 veces, hacer ese día un video con clips de stock en vez de no subir nada
RESPALDO_STOCK = True

# Palabras que se ven a la vez en los subtítulos (2 = estilo rápido, la que suena en amarillo)
PALABRAS_POR_SUBTITULO = 2

# Fuente de subtítulos (instalada en el servidor de GitHub)
FUENTE = "DejaVu Sans"
