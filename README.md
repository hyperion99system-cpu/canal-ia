# Canal automático de Shorts con IA

Tres veces al día (8:17 a. m., 12:17 p. m. y 5:17 p. m., hora Colombia) el sistema:

1. Investiga en internet una historia real (cada dato en 2+ fuentes) y escribe el guion con IA (no repite temas).
2. Genera la voz con IA (gratis; la voz se elige en `nucleo.yaml`, ahora Álvaro).
3. Busca clips verticales de stock (Pexels, gratis) para cada escena.
4. Edita el short 9:16 con subtítulos animados y música.
5. Lo publica en YouTube **en cuanto está listo** (`PUBLICAR_YA` en `config.py`; `False` = programado 4 h después).
6. Te avisa con un Issue en GitHub (te llega correo / notificación en el celular).

**Si un video no te gusta, bórralo en YouTube Studio** con el link del aviso.
Si algo falla, reintenta 3 veces y, si aun así falla, te avisa.

Costo: solo la API de Anthropic (guion, dibujos, investigación y revisiones). El coste real de cada video sale
en el aviso y en `history.json` (`coste_usd`). Voz, clips y servidor: gratis.

---

## Configuración (una sola vez, ~40 min)

### 1. Canal de YouTube
Crea el canal en youtube.com con tu cuenta de Google y verifica tu teléfono en
youtube.com/verify (sin eso no puedes subir videos programados).

### 2. Claves de IA
- **Anthropic** (guion): console.anthropic.com → API Keys → crea una y recarga $5.
- **Pixabay** (clips): crea una cuenta en pixabay.com y copia tu clave en pixabay.com/api/docs/
  y guárdala en GitHub como `PIXABAY_API_KEY`. (Pexels pausó la entrega de claves nuevas;
  si ya tienes una de Pexels, `PEXELS_API_KEY` también sirve.)

### 3. Acceso a la API de YouTube
1. console.cloud.google.com → crea un proyecto llamado "Canal IA".
2. "APIs y servicios" → Biblioteca → activa **YouTube Data API v3**.
3. "Pantalla de consentimiento OAuth" → Externo → llena nombre y correo →
   agrega tu correo como usuario de prueba → **Publicar app ("En producción")**.
   (Si la dejas en "Prueba", el acceso caduca cada 7 días y deja de subir.)
4. "Credenciales" → Crear → ID de cliente OAuth → tipo **App de escritorio** →
   descarga el JSON y renómbralo `client_secret.json`.
5. En tu computador, en esta carpeta:
   ```
   pip install google-auth-oauthlib
   python get_token.py
   ```
   Se abre el navegador: elige tu canal y acepta (sale una advertencia de "app no verificada":
   dale a Avanzado → Continuar, la app es tuya). Copia los 3 valores que imprime.

> ⚠️ **Importante – auditoría de YouTube:** los proyectos nuevos de la API suben los videos
> **bloqueados en privado** hasta que Google los audite. Llena el formulario
> "YouTube API Services – Audit and Quota Extension" (es gratis; tarda de días a semanas).
> Mientras tanto el sistema funciona igual, pero los videos quedan privados.

### 4. GitHub
1. Crea un repositorio **privado** en github.com y sube todos estos archivos.
2. Settings → Secrets and variables → Actions → New repository secret. Crea estos 5:
   `ANTHROPIC_API_KEY`, `PEXELS_API_KEY`, `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`
3. Pestaña Actions → "Short diario" → **Run workflow** para probarlo ya.
4. Activa notificaciones: arriba en el repo, botón **Watch → All activity**.

---

## Método "fábrica de shorts" (añadido el 2026-12-02)
Aplicado del video "Claude Acaba De Cambiar YouTube Para Siempre" (análisis completo en
`video-fabrica-shorts-analisis.md`):

- **Investigación en internet antes de escribir.** La IA busca la historia y solo se quedan los datos que
  aparecen en **2 o más sitios distintos** que la búsqueda devolvió de verdad (mínimo 3 datos). Las fuentes
  van en la descripción del Short, en `history.json` y en el aviso. Cuesta unos céntimos por video
  (búsquedas a 0,01 $; máximo en `MAX_BUSQUEDAS` de `config.py`).
- **Idea o enlace propio.** Actions → "Short diario" → Run workflow → campo **idea**: escribe un tema o
  pega el enlace de un artículo/post. Vacío = la IA elige según la serie.
- **Guion más fuerte:** diálogo (un personaje hace la pregunta del espectador) + una comparación de la vida
  diaria. Nueva serie **"Historias reales que parecen inventadas"**.
- **Pruebas A/B automáticas** (`variantes` en `nucleo.yaml`): gancho con *pregunta* o con *paradoja*, y final
  con *pregunta + cierre del canal* o *seco*. Rotan solas; cada video guarda su variante en `history.json` y el
  aviso la muestra. Cada 2 semanas compara en YouTube Studio y borra la opción que pierda.
- **Más volumen:** 3 shorts al día (8:17 a. m., 12:17 p. m. y 5:17 p. m. hora Colombia).
- **Coste por video** en el aviso y en `history.json` (`coste_usd`).

## Videos en 3D (añadido el 2026-12-02)
Como la fábrica del video: la IA escribe en **Three.js** cada personaje y cada escenario, y el motor
`src/motor3d/motor.html` los anima (11 movimientos de cámara, 16 acciones, caras con 6 expresiones,
partículas, ambiente vivo, efectos, nombres y transiciones). Se renderiza en GitHub con Chromium sin
pantalla (WebGL por software, ~2 min por video): **no hace falta alquilar GPU** (Vast.ai) ni pagar más.
- Se activa con `MODO = "3d"` en `src/config.py` (`"animado"` vuelve al 2D).
- Si el 3D falla 2 veces, ese video se hace en 2D: el canal nunca se para. El aviso lo indica.
- Probar el motor en local: `python -m http.server 8765 --directory src/motor3d`, abrir `motor.html`
  y cargar `ejemplo.js` (escena de ejemplo).

## Personalizar
Todo está en `src/config.py`: nicho, voz, duración, horas para aprobar, volumen de música.
Para cambiar la hora de subida edita el `cron` en `.github/workflows/short-diario.yml`
(está en hora UTC: Colombia + 5 horas).

Música: pon mp3 libres de derechos (YouTube Audio Library) en `music/chill` y `music/tension`.
La IA elige el ánimo de cada video y la música baja sola cuando habla la voz.

Efectos de sonido: están en `sfx/` (boom, riser, whoosh, swoosh, pop, suction_pop). La IA decide
dónde va cada uno con las reglas de la sección 15 de `nucleo.yaml`, y el programa las vuelve a
revisar para que nunca se sature (máximo 8 por video, giro y final sin efecto).

## Para que el canal crezca y monetice
- YouTube desmonetiza el contenido repetitivo hecho en masa. Revisa los videos y, cada
  cierto tiempo, cambia el formato del gancho o los temas en `config.py`.
- Revisa los datos de los guiones: la IA puede equivocarse. El aviso diario trae el guion completo.
