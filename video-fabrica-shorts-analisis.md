# "Claude Acaba De Cambiar YouTube Para Siempre": todo lo del video y cómo aplicarlo a Neuroigma

- **Video:** https://www.youtube.com/watch?v=2drvLH-3o0Q (Adrián Sáenz, 25 min)
- **Recursos del video:** https://recursos.skilio.com/fabrica-youtube
- **Fuente:** transcripción completa (190 fragmentos) + la página de recursos completa.
- **Ojo:** la transcripción automática se comió algunas cifras en dólares (dice "$ al mes"). Donde pasa, lo marco con ⚠️ y pongo el dato de la página de recursos o el que sale por cálculo.

---

## PARTE 1: Todo lo que dice el video, en orden

### 0:00 – 1:20 · El caso que abre el video
- Un canal de YouTube consiguió **260 millones de visitas en un solo mes** publicando Shorts, lo que según él son **más de 10.000 $ en un mes** (unos 0,04 $ por cada 1.000 vistas).
- **Antes** ese canal subía **memes con gameplays de fondo** y le iba mal. **Hace un mes cambió de tipo de contenido** a este formato y las visitas se dispararon. → **Lección: un cambio de formato puede cambiarlo todo.**
- Él montó un **sistema**: le das una idea o **cualquier referencia** (artículo, post…) y el sistema **investiga, escribe el guion, pone la voz, anima todas las escenas y monta el video**.
- Lo regala. "Con dos clics" genera los videos.

### 1:26 – 2:25 · Cómo se gana dinero con Shorts
- Entre Shorts salen anuncios; YouTube cobra por ellos y reparte una parte entre los creadores.
- Cada vista de Short paga **muy poco**. Con pocas vistas se gana muy poco; con **millones** de vistas, eso poco se vuelve mucho.
- Para llegar ahí hacen falta **dos cosas: 1) publicar mucho y 2) publicar con calidad.**
- Antes eso costaba mucho dinero (había que producir muchísimos videos). Hoy, con IA, se pueden hacer muchos videos de calidad, **baratos, rápidos y fáciles**.

### 2:26 – 6:10 · Recorrido por el sistema ("la fábrica")
- **Campo de texto:** escribes de qué quieres el Short (ejemplos: GTA 6, algo del espacio, negocios).
- **Botón "Generar video"**: antes de lanzarlo **muestra el coste aproximado**.
- **Idioma y acento** a elegir.
- **Configuración avanzada:**
  - qué **modelo de Claude** usa (Claude es el cerebro de todo);
  - la **voz** (en su caso, español de España);
  - opción de **revisar el guion (y la voz) antes de hacer el video**. Si la activas, primero genera guion + voz y tú das el visto bueno; si no, lo hace todo directo (como cada video sale barato, él lo hace directo).
- **Varios videos a la vez + cola:** mientras se hacen 2 en paralelo, puedes pedir más y quedan **en cola**. Cada video tarda **más o menos 1 hora**. Puedes dejar 10 o 20 en cola, irte a dormir y al día siguiente están todos.
- **Ficha de cada video:**
  - descargar el video;
  - **fuentes** usadas;
  - el **guion** exacto;
  - escuchar la voz;
  - **actividad**: qué está haciendo en ese momento (incluida la **descripción del video**, que la escribe al final);
  - **porcentaje** de avance, **hora a la que acaba**, tiempo que lleva;
  - **coste** de ese video (Claude + Vast + voz). Uno iba en "20" (céntimos): "prácticamente nada";
  - **tiempo invertido en cada fase**: historia → voz → sonido → animaciones → revisión.
- **Botón "Generar idea"**: si te da pereza, la idea la propone la IA. Escribir/generar idea + "Generar" = dos clics.
- **Las 5 fases que hace el sistema en cada video:**
  1. **Busca la historia en internet y comprueba cada dato en varias fuentes.**
  2. **Escribe el guion con la estructura de este formato.**
  3. **Pone voz, música y efectos de sonido.**
  4. **Construye las escenas en 3D: personajes y movimientos de cámara.**
  5. **Revisa el video terminado y corrige antes de darlo por bueno.**
- **"Tus videos"**: lista de videos terminados.

### 6:16 – 7:11 · El Short de ejemplo (Sony / PlayStation 3)
Guion, contado en sus palabras:
1. **Gancho con una paradoja:** "Sony protegió millones de consolas con un número al azar que siempre era el mismo."
2. **"Verás…"** + contexto: la PS3 solo arranca programas con la firma secreta de Sony; sin firma no arranca ni un juego pirata, y lleva **más de 3 años** aguantando a todos los hackers.
3. **Chiste con un personaje:** el jefe de Sony diciendo que antes les toca la lotería que alguien falsifique su firma.
4. **Giro en el tiempo:** "Pero en 2010 unos hackers se ponen a estudiar esas firmas." Cada una lleva un número que tiene que ser al azar y nuevo.
5. **Diálogo entre personajes:** "Tío, este número es el mismo en todas." / "Espera, ¿y qué tiene de malo repetir un número?" (un personaje hace la pregunta que se haría el espectador).
6. **Analogía cotidiana:** firmar es como mezclar tu PIN con cada ticket y sumarle un número sorpresa. Con un solo ticket no hay forma de sacarlo; pero si la sorpresa nunca cambia, restas dos tickets, la sorpresa desaparece y despejas el PIN **"como en un problema del cole"**.
7. **Consecuencia:** así sacan la clave secreta de Sony; otro hacker la publica en su web, Sony los demanda a todos, y las consolas ya vendidas (decenas de millones) **se quedan con "la cerradura vieja" para siempre.** Final seco, sin despedida.

### 7:11 – 7:46 · Feedback
- Hay una **zona de feedback**: le dices "hay un error aquí" y aplica los cambios.
- Su opinión: en una estrategia de **mucho volumen** casi **no vale la pena hacer feedback** salvo que sea totalmente necesario; si no, te vuelves loco. **Prioriza volumen.**
- Repite: el estilo de estos videos "**está más que validado**" y es viral.

### 8:02 – 11:16 · Montarlo: el servidor (VPS)
- Hace falta una **VPS** (un ordenador en la nube). El sistema vive ahí; entras por un enlace como a una web, desde el ordenador o el móvil. Funciona **24/7 aunque apagues tu ordenador**.
- Usa **Hostinger** (con enlace de afiliado y descuentos de Black Friday).
- **Planes y videos a la vez:** KVM 2 → **2** a la vez; KVM 4 → **4**; KVM 8 → **8**. (La página de recursos: "uno por núcleo"; el KVM 2 tiene 2 núcleos y 8 GB y "va sobrado" porque el render pesado se hace fuera.)
- Él coge **KVM 2 por 12 meses**. Cupón "ADRIAN" (10 %, solo cuentas nuevas).
- Sistema operativo: **Ubuntu 24.04**. Crea una **contraseña root** y la guarda (se puede recuperar). Elige una opción gratuita extra y finaliza.

### 11:16 – 13:18 · Instalar la fábrica
- En el panel de Hostinger → **Consola web** → pegar **un comando** del documento de recursos → Intro. Descarga e instala el sistema en tu VPS (página de recursos: unos **7 minutos**).
  - El comando es: `curl -fsSL https://recursos.skilio.com/fabrica-youtube/instalar.sh | bash` (la página dice que puedes leer el instalador y el código antes).
- Al terminar te da un **enlace personal a tu fábrica**: guárdalo. Creas una **contraseña** para que nadie más entre.
- Mientras tanto, en su otra fábrica el video de GTA terminó y entró el siguiente de la cola.

### 13:18 – 14:10 · Las piezas del sistema
| Fase | Quién lo hace |
|---|---|
| Idea | Tú o Claude |
| Guion | **Claude** (necesitas cuenta) |
| Voz | **Cartesia** |
| Escenas 3D | **Claude con Three.js** |
| Música | Claude, con una **biblioteca incluida** (la página dice **1.023 temas y 8.433 efectos con licencias que permiten monetizar**) |
| Render | **HyperFrames + Vast.ai** |

### 14:10 – 15:06 · Conectar Claude
- Claude funciona con **uso semanal**: tienes 100 % por semana y se reinicia cada semana. **Cuantos más videos, más plan de Claude necesitas.**
- Con su plan "Ultra" (**Max 20x**) hace **40 videos a la semana = 160 al mes**.
- Conexión: "Conectar con Claude" → abrir Claude → iniciar sesión → **Autorizar** → copias un código → lo pegas en la fábrica. **Sin claves de API**: usa tu suscripción. Claude es "el pensamiento" de la fábrica.

### 15:06 – 16:08 · Conectar Cartesia (voz)
- Te registras con email + código. Contratas el **plan de 5 $/mes** ⚠️ (la transcripción se lo come; la página de recursos confirma **5 $/mes ≈ 70 videos**, **57 acentos de 40 idiomas, cada uno con su narrador nativo**).
- **API Keys → Crear** → la llama "fábrica de shorts" → la copias y la pegas en la fábrica.

### 16:08 – 18:07 · Conectar Vast.ai (render)
- La VPS **no sirve para renderizar video** (no tiene gráfica). Vast.ai **alquila ordenadores con gráficas potentes por minutos** y se apaga sola.
- Coste: **unos 0,15 $ por video**.
- Funciona con **saldo recargable** (no es suscripción): recargas, se va gastando, cuando llega a cero recargas. Él recarga **5 $**.
- Crear cuenta → **verificar el email** (obligatorio antes de recargar) → Billing → Add Credits → Other → 5 → tarjeta.
- **Keys → API Keys** → nueva clave "fábrica de shorts" → Save → copiar → pegar en la fábrica. Solo vuelves a Vast para recargar.
- Comentario: la web de Vast "es una locura" para quien no sabe, pero con IA solo tienes que hacer eso.

### 18:07 – 20:58 · El panel con todo conectado
- Cada persona tiene **su propia fábrica en su propia VPS**.
- Prueba: "el mayor robo de la historia de España". Él no sabe cuál es: **la fábrica investiga, busca fuentes y prepara un guion con "estructura viral"**.
- **Panel derecho:** cuántos videos te quedan esta semana con tu plan de Claude; uso de Claude; uso de Cartesia (le quedan **71** videos); uso de Vast (**33**). **Lo que siempre limita es Claude**; lo demás sobra.
- **Gasto de los últimos 30 días** y **coste de cada video** (algunos alrededor de 50, otros 130, 138 ⚠️ unidad no clara en el audio). El coste de Claude **no es dinero extra**: calcula cuánto de tu suscripción se lleva cada video.
- **Ajustes:** todas las conexiones.
- Dos videos en paralelo **no se ralentizan** entre sí.
- Su forma de usarlo: **meter 10 videos en cola, irse a dormir, y en ~5 horas tiene los 10.**

### 20:58 – 23:18 · Costes por plan
| Plan de Claude | Videos | Cartesia | Vast.ai | Total/mes (con VPS) |
|---|---|---|---|---|
| **Pro** (20 $/mes) | 4/semana = **16/mes** | 5 $ (sobra) | ~2,5 $ | **37 $** (dicho en el video) |
| **Max** (100 $/mes) | **80/mes** | 5 $ (justo) | ~12 $ | ⚠️ audio dice "16"; por cálculo ≈ **126 $** |
| **Ultra / Max 20x** (200 $/mes) | 40/semana = **160/mes** | 5 $ + 6 $ extra ≈ 11 $ | ~24 $ | ⚠️ audio dice "24"; por cálculo ≈ **245 $** |
- La VPS cuesta lo mismo en todos (depende solo del KVM; con KVM 2 "vamos tranquilos"). Del caso Pro sale que la VPS ronda **9–10 $/mes**.
- Con el plan Max (80/mes) "ya tiene más sentido para un proyecto así".

### 23:18 – 25:00 · Mensaje final (lo más importante)
- Lo que antes costaba tiempo, dinero y complejidad hoy se hace con un par de clics: "momento histórico", muchas oportunidades.
- **PERO: no copies a ciegas.** La gracia no es hacer el mismo contenido que todos, sino **pensar cómo innovar: otro ángulo, otro nicho.** Es un juego de **probar, probar y probar hasta encontrar un formato que funcione.**
- **Ir más allá:** en el documento de recursos hay un **prompt** para que Claude se conecte por SSH a tu VPS y **modifique la fábrica a tu gusto** (cambiar el nombre, el tipo de contenido, el estilo de los dibujos, que publique solo en tu canal, adaptarla a videos largos…). "Ahí entra la magia: innovar sobre algo que ya sabemos que funciona."

### Extra de la página de recursos (no está en el audio)
- 4 pasos: 1) Consola web, 2) clic derecho → Pegar → Intro y esperar, 3) abrir el enlace final y crear contraseña, 4) conectar Claude y pegar las dos claves.
- Claude hace falta en **Pro o superior**; es "el director de cada video".
- Comandos útiles en la consola de la VPS: `fabrica enlace` (tu dirección), `fabrica clave` (resetear contraseña), `fabrica actualizar` (última versión sin tocar tus videos/claves/ajustes), `fabrica estado`.
- La fábrica vive en `/opt/fabrica-youtube`: código en `app/`, tus datos en `datos/`. `fabrica actualizar` **deja `app/` como venía**, así que todo cambio tuyo hay que guardarlo también en local.
- El prompt de SSH: genera una clave ed25519 en `secret/`, crea `.gitignore`, `scripts/vps.sh`, `CLAUDE.md` con el manual de conexión, imprime la clave pública para pegarla en hPanel → VPS → Clave SSH, y verifica la conexión.

---

## PARTE 2: Su fábrica vs. Neuroigma

| | Su fábrica | Neuroigma hoy |
|---|---|---|
| **Formato** | Historias reales contadas como mini-película (empresas, hackeos, robos, videojuegos) | Pregunta curiosa contada como cuento con personajes animales/objetos |
| **Investigación** | **Busca en internet y comprueba cada dato en varias fuentes**; guarda las fuentes | Lo que sabe el modelo + una segunda IA que verifica. **Sin búsqueda web ni fuentes.** |
| **Gancho** | Afirmación paradójica ("protegió millones… con un número al azar que siempre era el mismo") | Onomatopeya + pregunta + nombre del protagonista |
| **Explicación** | Diálogo entre personajes + **analogía de la vida diaria** | Lo que le pasa al personaje = el dato; escalera de 3 ejemplos |
| **Final** | Consecuencia seca, sin despedida | Pregunta para comentar + cierre "Esto fue Neuroigma…" |
| **Visual** | 3D (Three.js), personajes y cámaras, render en GPU (Vast.ai) | 2D SVG con cámaras, 3 capas, ambiente y partículas (GitHub Actions, gratis) |
| **Voz** | Cartesia (narradores nativos, 57 acentos) | edge-tts Álvaro (gratis) |
| **Música** | Biblioteca de 1.023 temas + 8.433 efectos con licencia para monetizar | `music/` y `sfx/` propios |
| **Volumen** | 16–160 videos/mes, cola, varios a la vez | Programado por GitHub Actions |
| **Revisión** | Revisa el video terminado; feedback opcional | Revisión visual con IA + 3 reintentos; aprobar = no hacer nada |
| **Coste** | 37–245 $/mes | ~1–3 $/mes |
| **Entrada** | Idea, **referencia (artículo/post)** o "Generar idea" | Rotación automática de 7 series |

**Conclusión:** la base de Neuroigma ya está muy cerca de lo que enseña (guion con estructura fija, animación con cámaras, sonido con reglas, revisión con IA, publicación automática), y cuesta 10–100 veces menos. Lo que nos falta de verdad es: **investigación con fuentes reales, un gancho más fuerte, más volumen y probar formatos.**

---

## PARTE 3: Qué aplicar a Neuroigma (ordenado por impacto)

### 1. Investigación con fuentes reales (la fase 1 del video)
- Pedir a Claude que **busque en internet** (herramienta de búsqueda web de la API de Anthropic) antes de escribir y **contraste cada dato en 2–3 fuentes**.
- Guardar las **fuentes** en `history.json` y ponerlas en el aviso del Issue (como su ficha "fuentes") y, si quieres, en la descripción del Short.
- Esto también deja hacer **temas actuales** (noticias de ciencia, lanzamientos espaciales, descubrimientos) que hoy no podemos hacer con lo que el modelo sabe de memoria.
- Dónde: `generar_guion` en `src/pipeline.py` y `prompt_historia` en `src/animacion.py`.

### 2. Gancho con paradoja (como el de Sony)
- Añadir en `nucleo.yaml` (sección 4) una variante de gancho: **afirmación que parece imposible** en vez de pregunta. Ej.: "Hay un planeta donde un día dura más que un año." / "El pulpo tiene tres corazones y aun así se cansa nadando."
- Alternar gancho-pregunta y gancho-paradoja y ver cuál retiene más en YouTube Studio.

### 3. Explicación con diálogo y analogía cotidiana
- En el paso "Explicación": un segundo personaje **hace la pregunta que se haría el espectador** ("Espera, ¿y eso qué tiene de malo?") y la respuesta usa **una comparación de la vida diaria** ("como en un problema del cole", "como el PIN del banco").
- Encaja perfecto con nuestro sistema de personajes con nombre (máx. 3).

### 4. Nueva serie de historias reales
- El canal del caso creció con **historias reales**, no con datos sueltos. Propuesta de serie nueva en `nucleo.yaml`: **"Historias reales que parecen inventadas"** (hackeos famosos, robos, errores de empresas, inventos por accidente).
- Choca con nuestra regla "nada de personas reales vivas". Opción: permitir **hechos históricos y empresas con fuentes verificadas**, sin acusar a personas concretas vivas.

### 5. Final que deja el bucle limpio
- Su Short termina seco, en la consecuencia. Nosotros añadimos pregunta + "Esto fue Neuroigma. Tu dosis diaria de curiosidad." que alarga el final.
- Prueba A/B: unos videos sin cierre de canal (o solo con el lema en pantalla) y comparar cuánta gente lo ve completo / lo repite.

### 6. Más volumen (sin caer en "contenido repetitivo")
- Su regla: **publicar mucho y con calidad**. Subir poco a poco: 1/día → 2/día → 3/día, viendo que la retención no baje.
- Recordatorio que ya está en el README: YouTube desmonetiza lo hecho en masa y repetitivo. Las frases que cambian, las 7 series y la variedad de escenarios ya ayudan; las ideas 2–5 dan más variedad.

### 7. Entrada por idea o referencia
- Igual que su campo de texto: poder lanzar el workflow con **un tema o un enlace** (artículo, post) en vez de solo la rotación. En GitHub Actions es un `workflow_dispatch` con un campo de texto.

### 8. Medir el coste por video
- Su panel enseña el coste de cada video. Guardar en `history.json` los tokens usados y el coste aproximado de cada short.

### 9. Mejoras opcionales que cuestan dinero (decidir después)
- **Voz Cartesia (5 $/mes ≈ 70 videos):** más natural que edge-tts y con narradores nativos. Es la mejora de calidad más barata del video.
- **Biblioteca de música con licencia:** asegurarse de que todo en `music/` y `sfx/` permita monetizar (YouTube Audio Library).
- **3D con Three.js + render en GPU (Vast.ai, ~0,15 $/video):** salto visual grande pero es rehacer el motor de animación. No tiene sentido antes de validar formato y volumen.

### 10. El mensaje que más importa
> No copiar a ciegas: innovar sobre lo que ya funciona, buscar otro ángulo u otro nicho, y **probar, probar y probar** hasta dar con el formato.

Aplicado: cada 2 semanas revisar en YouTube Studio qué series y qué tipo de gancho retienen más, y quitar o cambiar lo que no funciona en `nucleo.yaml`.

---

## Sobre instalar su fábrica tal cual
- Necesita VPS (~10 $/mes) + suscripción de Claude (mín. 20 $/mes, solo ~16 videos/mes) + Cartesia + Vast. Para 80+ videos/mes son más de 120 $/mes, contra 1–3 $/mes de Neuroigma.
- Se instala con `curl … | bash` desde un servidor de otra persona: si algún día se instala, leer antes el script.
- Recomendación: **no hace falta**. Lo valioso del video es el método (investigación con fuentes, estructura de historia, volumen, probar formatos), y eso se puede meter en nuestro sistema.
