# Bot Los Álamos del Huilo — WhatsApp Business Cloud API

Webhook modular en **FastAPI + httpx + python-dotenv** conectado a **Meta Graph API `v27.0`** para capturar solicitudes estructuradas de alojamiento (**Cabaña**, **Hospedaje** y **Camping**) minimizando los mensajes salientes y guardando cada solicitud en vivo en **Google Sheets** mediante Google Apps Script (ideal para despliegue en Render).

---

## Estructura del proyecto

```text
hackathon-2026---Bot-Los-Alamos-del-Huilo/
├── main.py                       # Entrypoint FastAPI (webhook WhatsApp + servidor de frontend)
├── render.yaml                   # Blueprint oficial para despliegue en Render
├── backend/
│   ├── __init__.py
│   └── bot/
│       ├── __init__.py
│       ├── config.py             # Variables de entorno, CORS y constantes de dominio
│       ├── whatsapp.py           # Conexión HTTP con Meta Graph API v27.0
│       ├── parsers.py            # Funciones puras: Caso 1 (Flow), Caso 2 (texto) y confirmación
│       ├── state.py              # Idempotencia (msg_id), cooldown anti-flooding y memoria
│       └── sheets_store.py       # Persistencia y disponibilidad en Google Sheets vía Apps Script
├── frontend/
│   ├── README.md                 # Guía rápida para enchufar la nueva landing page
│   ├── formulario_reserva.html   # Formulario web responsive conectado al bot por wa.me
│   └── assets/                   # Carpeta lista para CSS, JS e imágenes de la futura web
├── scripts/
│   └── google_apps_script.js     # Código para pegar en Google Sheets (Extensiones -> Apps Script)
├── tests/
│   └── test_webhook.py           # Suite de pruebas automatizadas end-to-end
├── flow_los_alamos.json          # Definición estática WhatsApp Flow JSON v7.0
├── requirements.txt              # Dependencias Python (sin librerías pesadas)
├── .env.example                  # Plantilla de variables de entorno
└── README.md                     # Esta documentación
```

---

## Endpoints HTTP

Al levantar el servidor puedes consultar la documentación OpenAPI interactiva en `http://127.0.0.1:8000/docs`.

### 1. `GET /health` — Verificación de salud
Endpoint ligero pensado para el Health Check de Render y monitoreo.
- **Respuesta:** `200 application/json` → `{"status": "ok", "service": "bot-los-alamos-del-huilo"}`

### 2. `GET /webhook` — Verificación inicial de Meta
Valida la suscripción del webhook desde Meta Developers.
- **Query params:** `hub.mode=subscribe`, `hub.verify_token` (`VERIFY_TOKEN`), `hub.challenge`.
- **Respuestas:** `200 text/plain` (`hub.challenge`) o `403 Forbidden`.

### 3. `POST /webhook` — Recepción de mensajes y respuestas de WhatsApp
Recibe eventos de WhatsApp Cloud API y responde siempre `200 {"status": "ok"}` rápido ante estados (`statuses`) o tipos de mensaje no soportados (`audio`, `image`, `sticker`, etc.).

Flujo interno de enrutamiento:
1. **Idempotencia:** ignora reintentos duplicados de Meta usando `msg["id"]`.
2. **Flow `nfm_reply` (si está activo):** parsea `response_json` del WhatsApp Flow, valida disponibilidad en Google Sheets y responde **1 solo mensaje**.
3. **Caso 2 / Camino A (texto estructurado `wa.me`):** detecta formularios enviados como texto **antes** de enviar el botón CTA (soporta tanto campos por línea como el formato con `|` de `frontend/src/reserva.js`), valida disponibilidad en Google Sheets y responde **1 solo mensaje**.
4. **Camino B (`BOT_TRIGGER_MODE=cta_url`, por defecto — sin error `139000`):** ante texto conversacional normal evalúa cooldown (`FLOW_COOLDOWN_SEGUNDOS`, bypass para `"cotizar"`, `"reservar"`, `"menú"`), genera un token temporal `tk_...` (24h) asociado al teléfono y envía **1 mensaje interactivo `cta_url`** con el botón `Abrir formulario` apuntando a `PUBLIC_FORM_URL?t=tk_...`.

### 4. `POST /api/reserva` — Recepción directa del formulario web (Camino B)
Recibe `{ session_token, nombre, correo, alojamiento, check_in, check_out, adultos, ninos, notas }` desde `frontend/formulario_reserva.html` o `frontend/src/components/Reserva.jsx`:
- Valida el `session_token` (24h, uso único; devuelve `404` si expiró o `409` si ya fue usado) y recupera el teléfono del cliente sin pedirlo en el formulario.
- Guarda y valida disponibilidad contra Google Sheets (`Alojamientos` + `Solicitudes`).
- Envía **1 burbuja** de confirmación automática por WhatsApp dentro de la ventana gratuita de 24h ($0 en plantillas).

### 5. `GET /` y `GET /formulario` — Frontend integrado
- `GET /`: sirve el build de producción `frontend/dist/index.html` si existe; mientras tanto muestra `frontend/formulario_reserva.html`.
- `GET /formulario`: sirve siempre el formulario standalone (`frontend/formulario_reserva.html`), listo para Camino B (`?t=tk_...`) y Camino A (sin `?t=`).

---

## Documentación de módulos y funciones (`backend/bot/`)

### `backend/bot/config.py`
Centraliza la carga de `.env` y constantes del proyecto:
- Variables de entorno: `VERIFY_TOKEN`, `ACCESS_TOKEN` (`WHATSAPP_TOKEN`), `PHONE_NUMBER_ID`, `WHATSAPP_FLOW_ID`, `WHATSAPP_FLOW_MODE`, `FLOW_COOLDOWN_SEGUNDOS` (default `1800`), `GOOGLE_SHEETS_WEBHOOK_URL`, `GOOGLE_SHEETS_SECRET`.
- Constantes: `GRAPH_API_VERSION` (`"v27.0"`), `API_URL`, `MAX_MENSAJES_IDEMPOTENCIA` (`10_000`), `PALABRAS_REENVIO_FLOW` (`{"cotizar", "reservar", "menu"}`), `ALOJAMIENTOS_CANONICOS`.

### `backend/bot/whatsapp.py` (Conexión con Meta)
| Función | Firma | Descripción |
| --- | --- | --- |
| `enviar_a_meta` | `async (payload: dict) -> bool` | Hace `POST` al endpoint `/messages` de Meta Graph API v27.0 usando `httpx.AsyncClient(timeout=15.0)` y registra `[META OK]` o `[META ERROR]`. |
| `enviar_texto` | `async (telefono: str, texto: str) -> bool` | Envía **1 burbuja** de texto Markdown al cliente. |
| `construir_payload_flow` | `(telefono: str) -> dict` | Arma el payload `interactive` tipo `flow` v3 apuntando a `"COTIZACION"`. Incluye `"mode": "draft"` solo si `WHATSAPP_FLOW_MODE=draft`. |
| `enviar_flow_cotizacion` | `async (telefono: str) -> bool` | Verifica que `WHATSAPP_FLOW_ID` esté configurado y envía el Flow mediante `enviar_a_meta`. |
| `construir_payload_cta_url` | `(telefono: str, url_formulario: str) -> dict` | Arma el payload `interactive` tipo `cta_url` (**Camino B**, libre de error `139000`) con el botón `Abrir formulario`. |
| `enviar_cta_url_formulario` | `async (telefono: str, url_formulario: str) -> bool` | Valida la URL y envía el botón interactivo `cta_url` mediante `enviar_a_meta`. |

### `backend/bot/parsers.py` (Funciones puras de parseo y formato)
| Función | Firma | Descripción |
| --- | --- | --- |
| `normalizar_texto_simple` | `(texto: str) -> str` | Minúsculas ASCII sin tildes ni espacios extremos. |
| `normalizar_alojamiento` | `(valor: str \| None) -> str \| None` | Mapea variantes (`cabana`, `hostal`, etc.) a `Cabaña`, `Hospedaje` o `Camping`. |
| `normalizar_fecha_datepicker` | `(valor: object) -> str \| None` | Convierte fechas `YYYY-MM-DD`, ISO-8601 o timestamps en ms/s a `YYYY-MM-DD`. |
| `calcular_noches` | `(check_in: str \| None, check_out: str \| None) -> int \| None` | Calcula noches entre dos fechas válidas si `check_out > check_in`. |
| `parsear_respuesta_flow` | `(response_json_raw, telefono, msg_id) -> dict \| None` | **Caso 1:** parsea `nfm_reply.response_json` extrayendo `nombre`, `correo`, `alojamiento`, `check_in`, `check_out`, `noches`, `adultos`, `ninos`, `personas` y `notas`. |
| `parsear_formulario_texto` | `(texto, telefono, msg_id) -> dict \| None` | **Caso 2:** detecta y extrae formularios enviados como texto estructurado (devuelve `None` para mensajes conversacionales normales). |
| `formatear_confirmacion` | `(solicitud: dict) -> str` | Construye 1 solo mensaje consolidado saludando por nombre y resumiendo los datos capturados. |

### `backend/bot/state.py` (Idempotencia y cooldown)
| Función | Firma | Descripción |
| --- | --- | --- |
| `registrar_mensaje_idempotente` | `(msg_id: str) -> bool` | Devuelve `True` si el `msg_id` es nuevo; `False` si ya fue procesado (cola acotada de 10.000 IDs). |
| `solicita_reenvio_explicito` | `(texto: str) -> bool` | Detecta palabras clave (`cotizar`, `reservar`, `menu`/`menú`) que permiten saltar el cooldown. |
| `puede_enviar_flow` | `(telefono: str, texto: str, ahora: float \| None = None) -> bool` | Evalúa si se puede enviar el Flow respetando `FLOW_COOLDOWN_SEGUNDOS`. |
| `registrar_flow_enviado` | `(telefono: str, ahora: float \| None = None) -> None` | Registra la hora de envío del último Flow al número indicado. |
| `registrar_solicitud` | `(solicitud: dict) -> None` | Agrega la solicitud al historial en memoria (`solicitudes_recibidas`). |
| `reset_state` | `() -> None` | Limpia todas las estructuras en memoria (usado en pruebas). |

### `backend/bot/sheets_store.py` (Persistencia en Google Sheets)
| Función | Firma | Descripción |
| --- | --- | --- |
| `guardar_en_sheets` | `async (solicitud: dict) -> dict \| None` | Envía `{"solicitud": ..., "secret": ...}` por `POST` a `GOOGLE_SHEETS_WEBHOOK_URL` con `follow_redirects=True` (para la redirección `302` de Apps Script). Nunca lanza excepciones que rompan el webhook. |

Columnas creadas automáticamente en la hoja `Solicitudes` de Google Sheets:
`ID | Fecha recepción | Origen | Teléfono | Nombre | Correo | Alojamiento | Check-in | Check-out | Noches | Fechas (texto) | Adultos | Niños | Personas | Notas | Estado | JSON completo`

---

## Configurar Google Sheets (5 minutos)

1. Crea una hoja de cálculo nueva en [sheets.new](https://sheets.new).
2. Ve a **Extensiones → Apps Script**.
3. Borra el código por defecto y pega el contenido completo de `scripts/google_apps_script.js`.
4. *(Opcional)* Define un texto cualquiera en `SHARED_SECRET` (y usa el mismo valor en `GOOGLE_SHEETS_SECRET`).
5. Guarda y haz clic en **Implementar → Nueva implementación → Tipo: Aplicación web**:
   - **Ejecutar como:** `Yo`
   - **Quién tiene acceso:** `Cualquier persona`
6. Autoriza los permisos y copia la **URL de la aplicación web** (`https://script.google.com/macros/s/.../exec`) en `GOOGLE_SHEETS_WEBHOOK_URL`.

---

## Despliegue en Render (gratis, HTTPS fijo)

1. Sube tus cambios a GitHub (`git add . && git commit && git push`).
2. En [render.com](https://render.com) → **New + → Web Service** → conecta este repositorio.
3. Configura:
   - **Runtime:** `Python 3`
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn main:app --host 0.0.0.0 --port $PORT`
   - **Health Check Path:** `/health`
4. En **Environment Variables**, agrega las variables de `.env.example` (`VERIFY_TOKEN`, `WHATSAPP_TOKEN`, `PHONE_NUMBER_ID`, `WHATSAPP_FLOW_ID`, `WHATSAPP_FLOW_MODE`, `FLOW_COOLDOWN_SEGUNDOS`, `GOOGLE_SHEETS_WEBHOOK_URL` y opcionalmente `GOOGLE_SHEETS_SECRET`).
5. Una vez publicado, cambia en Meta Developers → **WhatsApp → Configuración → Webhook** la URL de `ngrok` por:
   `https://<tu-servicio>.onrender.com/webhook`

---

## Scripts y comandos locales

### Instalar dependencias y levantar en desarrollo
```bash
uv venv .venv --seed
uv pip install --python .venv/bin/python -r requirements.txt
source .venv/bin/activate
uvicorn main:app --reload
```

### Ejecutar pruebas automatizadas y validación de sintaxis
```bash
.venv/bin/python -m py_compile main.py backend/__init__.py backend/bot/*.py tests/test_webhook.py
.venv/bin/python -m json.tool flow_los_alamos.json > /dev/null
.venv/bin/python tests/test_webhook.py
```

### Probar la URL de Google Apps Script con `curl`
```bash
curl -L -X POST "https://script.google.com/macros/s/TU_ID/exec" \
  -H "Content-Type: application/json" \
  -d '{"solicitud":{"origen":"prueba_curl","telefono":"56912345678","nombre":"Camila Rojas","alojamiento":"Cabaña","check_in":"2027-01-15","check_out":"2027-01-18","noches":3,"personas":4,"notas":"con mascota"}}'
```
