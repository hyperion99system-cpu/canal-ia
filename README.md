# Canal automático de Shorts con IA

Todos los días a las 8:17 a. m. (hora Colombia) el sistema:

1. Escribe un guion de curiosidades nuevo con IA (no repite temas).
2. Genera la voz con IA (gratis; la voz se elige en `nucleo.yaml`, ahora Gonzalo de Colombia).
3. Busca clips verticales de stock (Pexels, gratis) para cada escena.
4. Edita el short 9:16 con subtítulos animados y música.
5. Lo sube a YouTube **programado para 4 horas después**.
6. Te avisa con un Issue en GitHub (te llega correo / notificación en el celular).

**Aprobar = no hacer nada.** **Rechazar = borrarlo en YouTube Studio** con el link del aviso.
Si algo falla, reintenta 3 veces y, si aun así falla, te avisa.

Costo aproximado: ~$1–3 USD/mes (solo el guion con la API de Anthropic). Voz, clips y servidor: gratis.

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

## Personalizar
Todo está en `src/config.py`: nicho, voz, duración, horas para aprobar, volumen de música.
Para cambiar la hora de subida edita el `cron` en `.github/workflows/short-diario.yml`
(está en hora UTC: Colombia + 5 horas).

Música: pon mp3 libres de derechos (YouTube Audio Library) en la carpeta `music/`.

## Para que el canal crezca y monetice
- YouTube desmonetiza el contenido repetitivo hecho en masa. Revisa los videos y, cada
  cierto tiempo, cambia el formato del gancho o los temas en `config.py`.
- Revisa los datos de los guiones: la IA puede equivocarse. El aviso diario trae el guion completo.
