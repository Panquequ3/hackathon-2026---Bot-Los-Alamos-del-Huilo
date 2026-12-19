# Bot Los Álamos del Huilo — WhatsApp Business Cloud API

Webhook modular en **FastAPI + httpx + python-dotenv + openpyxl** conectado a **Meta Graph API `v27.0`** para capturar solicitudes estructuradas de alojamiento (**Cabaña**, **Hospedaje** y **Camping**) minimizando los mensajes salientes y guardando automáticamente cada solicitud en Excel (`.xlsx`).

---

## Estructura del proyecto

```text
hackathon-2026---Bot-Los-Alamos-del-Huilo/
├── main.py                      # Entrypoint FastAPI (rutas HTTP y orquestación)
├── backend/
│   ├── __init__.py
│   └── bot/
│       ├── __init__.py
│       ├── config.py            # Variables de entorno y constantes de dominio
│       ├── whatsapp.py          # Conexión HTTP con Meta Graph API v27.0
│       ├── parsers.py           # Funciones puras: Caso 1 (Flow), Caso 2 (texto) y confirmación
│       ├── state.py             # Idempotencia (msg_id), cooldown anti-flooding y memoria
│       └── excel_store.py       # Guardado, migración de columnas y exportación .xlsx
├── tests/
│   └── test_webhook.py          # Suite de pruebas automatizadas (12 pruebas end-to-end)
├── flow_los_alamos.json         # Definición estática WhatsApp Flow JSON v7.0
├── requirements.txt             # Dependencias Python
├── .env.example                 # Plantilla de variables de entorno
└── README.md                    # Esta documentación
```

---

## Endpoints HTTP

Una vez levantado el servidor, también puedes consultar la documentación interactiva OpenAPI en `http://127.0.0.1:8000/docs`.

### 1. `GET /webhook` — Verificación inicial de Meta
Valida la suscripción del webhook desde Meta Developers.

- **Query params:**
  - `hub.mode`: debe ser `subscribe`
  - `hub.verify_token`: debe coincidir con `VERIFY_TOKEN`
  - `hub.challenge`: cadena enviada por Meta
- **Respuestas:**
  - `200 text/plain`: devuelve `hub.challenge`
  - `403 Forbidden`: token inválido o modo distinto de `subscribe`

### 2. `POST /webhook` — Recepción de mensajes y respuestas de WhatsApp
Recibe eventos de WhatsApp Cloud API y responde siempre `200 {"status": "ok"}` de forma rápida ante estados (`statuses`) o tipos de mensaje no soportados (`audio`, `image`, `sticker`, etc.).

Flujo interno de enrutamiento:
1. **Idempotencia:** ignora reintentos duplicados de Meta usando `msg["id"]`.
2. **Caso 1B (`type == "interactive"` y `interactive.type == "nfm_reply"`):** parsea `response_json` del WhatsApp Flow (fechas en `YYYY-MM-DD` o timestamp ms/s), guarda la fila en Excel y responde **1 solo mensaje** consolidado confirmando el resumen.
3. **Caso 2 (texto estructurado pre-llenado):** detecta formularios enviados como texto **antes** de disparar el Flow (`Nombre`, `Correo`, `Alojamiento`, `Fechas`, `Adultos / Niños` o `Personas`, `Notas`), guarda la fila en Excel y responde **1 solo mensaje** confirmando recepción.
4. **Caso 1A (texto conversacional normal):** evalúa cooldown (`FLOW_COOLDOWN_SEGUNDOS`, con bypass para `"cotizar"`, `"reservar"` o `"menú"`) y envía **1 solo mensaje** interactivo de WhatsApp Flow (`flow_message_version: "3"`, CTA `"Cotizar estadía"`, pantalla `"COTIZACION"`).

- **Respuesta:** `200 application/json` → `{"status": "ok"}`

### 3. `GET /export/excel` — Descarga de solicitudes en Excel (`.xlsx`)
Descarga el archivo `solicitudes_los_alamos.xlsx` con todas las solicitudes recibidas (si no existe todavía, crea el libro vacío con encabezados estilizados).

- **Respuesta:** `200 application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`

---

## Documentación de módulos y funciones (`backend/bot/`)

### `backend/bot/config.py`
Centraliza la carga de `.env` y constantes del proyecto:
- Variables de entorno: `VERIFY_TOKEN`, `ACCESS_TOKEN` (`WHATSAPP_TOKEN`), `PHONE_NUMBER_ID`, `WHATSAPP_FLOW_ID`, `WHATSAPP_FLOW_MODE`, `FLOW_COOLDOWN_SEGUNDOS` (default `1800`), `EXCEL_PATH` (default `solicitudes_los_alamos.xlsx`).
- Constantes: `GRAPH_API_VERSION` (`"v27.0"`), `API_URL`, `MAX_MENSAJES_IDEMPOTENCIA` (`10_000`), `PALABRAS_REENVIO_FLOW` (`{"cotizar", "reservar", "menu"}`), `ALOJAMIENTOS_CANONICOS`.

### `backend/bot/whatsapp.py` (Conexión con Meta)
| Función | Firma | Descripción |
| --- | --- | --- |
| `enviar_a_meta` | `async (payload: dict) -> bool` | Hace `POST` al endpoint `/messages` de Meta Graph API v27.0 usando `httpx.AsyncClient(timeout=15.0)` y registra `[META OK]` o `[META ERROR]`. |
| `enviar_texto` | `async (telefono: str, texto: str) -> bool` | Envía **1 burbuja** de texto Markdown al cliente. |
| `construir_payload_flow` | `(telefono: str) -> dict` | Arma el payload `interactive` tipo `flow` v3 apuntando a `"COTIZACION"`. Incluye `"mode": "draft"` solo si `WHATSAPP_FLOW_MODE=draft`. |
| `enviar_flow_cotizacion` | `async (telefono: str) -> bool` | Verifica que `WHATSAPP_FLOW_ID` esté configurado y envía el Flow mediante `enviar_a_meta`. |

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

### `backend/bot/excel_store.py` (Persistencia Excel)
| Función | Firma | Descripción |
| --- | --- | --- |
| `asegurar_excel` | `(ruta: Path \| None = None) -> Path` | Garantiza la existencia del `.xlsx` con encabezados verde bosque (`#1B4332`), filtro automático y fila congelada. |
| `guardar_en_excel` | `(solicitud: dict, ruta: Path \| None = None) -> int \| None` | Agrega una fila de forma segura (`threading.Lock`), migra columnas si el archivo previo tiene esquema antiguo y devuelve el ID incremental. |

Columnas generadas en la hoja `Solicitudes`:
`ID | Fecha recepción | Origen | Teléfono | Nombre | Correo | Alojamiento | Check-in | Check-out | Noches | Fechas (texto) | Adultos | Niños | Personas | Notas | Estado | JSON completo`

---

## WhatsApp Flow (`flow_los_alamos.json`)

Definición estática **WhatsApp Flow JSON v7.0** (sin endpoint encriptado, sin strings vacíos, `terminal: true`, `success: true`, pantalla `COTIZACION`):
- `nombre`: `TextInput` (`text`, obligatorio)
- `correo`: `TextInput` (`email`, opcional)
- `alojamiento`: `RadioButtonsGroup` obligatorio (`Cabaña`, `Hospedaje`, `Camping`)
- `check_in` y `check_out`: `DatePicker` obligatorios
- `adultos`: `Dropdown` obligatorio (`1` a `7+`)
- `ninos`: `Dropdown` obligatorio (`0` a `5+`)
- `notas`: `TextInput` opcional
- `Footer`: acción `complete` enviando todos los campos vía `${form.<campo>}`

---

## Scripts y comandos útiles

### 1. Instalar dependencias
```bash
uv venv .venv --seed
uv pip install --python .venv/bin/python -r requirements.txt
source .venv/bin/activate
```

### 2. Configurar variables de entorno
Copia `.env.example` a `.env` y completa tus valores:
```bash
cp .env.example .env
```

### 3. Levantar el servidor en desarrollo
```bash
source .venv/bin/activate
uvicorn main:app --reload
```

### 4. Exponer el webhook localmente con `ngrok` (otra terminal)
```bash
ngrok http 8000
```
Luego configurar `https://<tu-dominio-ngrok>/webhook` en Meta Developers → **WhatsApp → Configuración → Webhook** y suscribirse al campo `messages`.

### 5. Ejecutar pruebas automatizadas y validación de sintaxis
```bash
.venv/bin/python -m py_compile main.py backend/bot/*.py tests/test_webhook.py
.venv/bin/python -m json.tool flow_los_alamos.json > /dev/null
.venv/bin/python tests/test_webhook.py
```

### 6. Probar verificación del webhook vía `curl`
```bash
curl "http://127.0.0.1:8000/webhook?hub.mode=subscribe&hub.verify_token=TU_VERIFY_TOKEN&hub.challenge=12345"
```

### 7. Ejemplo de mensaje para probar Caso 2 por WhatsApp
```text
📋 Formulario enviado
• Nombre: Camila Rojas
• Correo: camila@ejemplo.cl
• Alojamiento: Cabaña
• Fechas: 2027-01-15 al 2027-01-18 (3 noches)
• Adultos: 2 / Niños: 1
• Notas: con mascota y tinaja
```
