# ===== Configuración del canal (edita aquí) =====

CANAL = "Neuroigma"
# Frase fija con la que termina SIEMPRE cada short (la agrega el programa, no la IA)
CIERRE = "Esto fue Neuroigma. Tu dosis diaria de curiosidad."
BUSQUEDA_CIERRE = "brain neurons glowing"

NICHO = "curiosidades y datos sorprendentes (ciencia, historia, animales, cuerpo humano, espacio, tecnología)"

# Una serie distinta en cada turno. Con 2 videos al día se usan 2 series distintas por día.
SERIES = [
    "Tu cerebro y tu cuerpo",
    "Misterios del espacio",
    "Animales increíbles",
    "Historia que no te contaron",
    "Mito o realidad",
    "Tecnología y futuro",
    "Enigmas sin resolver",
]
IDIOMA = "español neutro"

# Voz gratuita de Microsoft (edge-tts). Otras: es-CO-GonzaloNeural, es-MX-JorgeNeural, es-US-AlonsoNeural
VOZ = "es-ES-AlvaroNeural"
VELOCIDAD_VOZ = "+0%"

# Animación: cada cuántos segundos cambia el clip de fondo y cuánto zoom se hace (0.10 = 10 %)
SEGUNDOS_POR_CLIP = 3.0
ZOOM = 0.10
# Segundos que se muestra el título gancho arriba al inicio
SEGUNDOS_TITULO = 3.0

# Modelo de IA para el guion (API de Anthropic)
MODELO_GUION = "claude-sonnet-5-5"

# Duración aproximada: 120-150 palabras ≈ 45-55 segundos
PALABRAS_MIN = 120
PALABRAS_MAX = 150

# Horas que tienes para revisar antes de que el video se publique solo
HORAS_PARA_APROBAR = 4

# Volumen de la música de fondo (0.0 a 1.0). Pon mp3 libres de derechos en /music
VOLUMEN_MUSICA = 0.12

# Categoría de YouTube: 27 = Educación, 28 = Ciencia y tecnología
CATEGORIA = "27"

HASHTAGS = "#Shorts #Neuroigma #curiosidades #sabiasque #datoscuriosos"

# Control de calidad del video final
DURACION_MIN = 20   # segundos
DURACION_MAX = 75   # segundos
VOLUMEN_MIN_DB = -35  # si la voz está más baja que esto, se considera "silencio"
# Revisión de datos con una segunda IA antes de crear el video (True/False)
VERIFICAR_DATOS = True

# Estilo de los videos: "animado" (personajes dibujados por IA, estilo Mario el calamar)
# o "stock" (clips de video de Pixabay)
MODO = "animado"
# Una IA mira los cuadros del video animado y revisa que coincidan con la narración
REVISION_VISUAL = True
# Si la animación falla 3 veces, hacer ese día un video con clips de stock en vez de no subir nada
RESPALDO_STOCK = True

# Fuente de subtítulos (instalada en el servidor de GitHub)
FUENTE = "DejaVu Sans"
