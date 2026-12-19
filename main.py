"""Entrypoint FastAPI para Los Álamos del Huilo (Webhook WhatsApp + Camino B + Frontend).

Orquesta las rutas HTTP y sirve los archivos estáticos en Render, delegando la
lógica de negocio a los módulos encapsulados en `backend/bot/`:
- `backend.bot.config`: variables de entorno, modo `cta_url`/`flow`, CORS y constantes.
- `backend.bot.whatsapp`: conexión HTTP con Meta Graph API v27.0 (`cta_url`, texto, Flow).
- `backend.bot.parsers`: parseo de Camino B, Caso 2 (texto), Flow y confirmación.
- `backend.bot.state`: idempotencia por `msg_id`, cooldown y tokens de sesión de 24h.
- `backend.bot.sheets_store`: persistencia y disponibilidad en Google Sheets.
"""

from datetime import date
import json
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator, model_validator

from backend.bot import config, parsers, sheets_store, state, whatsapp

BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BASE_DIR / "frontend"
FRONTEND_DIST_DIR = FRONTEND_DIR / "dist"


class ReservaDirectaRequest(BaseModel):
    """Payload enviado por el formulario web en Camino B (`POST /api/reserva`)."""

    session_token: str = Field(..., min_length=4, description="Token temporal `?t=tk_...` recibido desde WhatsApp.")
    nombre: str = Field(..., min_length=1, max_length=120, description="Nombre completo del huésped.")
    correo: str | None = Field(default=None, max_length=160, description="Correo opcional del huésped.")
    alojamiento: str = Field(..., min_length=1, description="Cabaña, Hospedaje o Camping.")
    check_in: date = Field(..., description="Fecha de entrada en formato YYYY-MM-DD.")
    check_out: date = Field(..., description="Fecha de salida en formato YYYY-MM-DD (posterior a check_in).")
    adultos: int | str = Field(..., description="Cantidad de adultos (entero >= 1 o '7+').")
    ninos: int | str = Field(default=0, description="Cantidad de niños (entero >= 0 o '5+').")
    notas: str | None = Field(default=None, max_length=400, description="Notas adicionales opcionales.")

    @field_validator("nombre", "alojamiento")
    @classmethod
    def _no_vacio(cls, v: str) -> str:
        limpio = v.strip()
        if not limpio:
            raise ValueError("Este campo es obligatorio.")
        return limpio

    @field_validator("adultos")
    @classmethod
    def _validar_adultos(cls, v: int | str) -> int | str:
        if isinstance(v, int):
            if v < 1:
                raise ValueError("Debe haber al menos 1 adulto.")
            return v
        limpio = v.strip()
        if limpio.isdigit() and int(limpio) >= 1:
            return int(limpio)
        if limpio.endswith("+") and limpio[:-1].isdigit() and int(limpio[:-1]) >= 1:
            return limpio
        raise ValueError("Cantidad de adultos inválida.")

    @field_validator("ninos")
    @classmethod
    def _validar_ninos(cls, v: int | str) -> int | str:
        if isinstance(v, int):
            if v < 0:
                raise ValueError("La cantidad de niños no puede ser negativa.")
            return v
        limpio = v.strip()
        if limpio.isdigit() and int(limpio) >= 0:
            return int(limpio)
        if limpio.endswith("+") and limpio[:-1].isdigit() and int(limpio[:-1]) >= 0:
            return limpio
        raise ValueError("Cantidad de niños inválida.")

    @model_validator(mode="after")
    def _validar_fechas(self) -> "ReservaDirectaRequest":
        if self.check_out <= self.check_in:
            raise ValueError("La fecha de Check-out debe ser posterior al Check-in.")
        return self


def _construir_url_formulario_con_token(request: Request, token: str) -> str:
    """Resuelve la URL pública del formulario y agrega `?t=<token>` sin `#fragment`.

    Meta WhatsApp Cloud API rechaza URLs con fragmentos `#...` en botones
    interactivos `cta_url`. El frontend (`Reserva.jsx`) detecta `?t=<token>`
    y hace scroll automático directo a `#contacto`.
    """
    base_url = (config.PUBLIC_FORM_URL or config.DEFAULT_PUBLIC_FORM_URL).strip()
    if not base_url:
        proto = request.headers.get("x-forwarded-proto") or request.url.scheme or "https"
        host = request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc
        if host:
            base_url = f"{proto}://{host}/formulario"

    if not base_url:
        return ""

    partes = urlsplit(base_url)
    query_items = [(k, v) for k, v in parse_qsl(partes.query, keep_blank_values=True) if k != "t"]
    query_items.append(("t", token))
    path = partes.path or "/"
    return urlunsplit((partes.scheme, partes.netloc, path, urlencode(query_items), ""))


app = FastAPI(
    title="Bot Los Álamos del Huilo — WhatsApp Webhook (Camino B cta_url)",
    description=(
        "Webhook de WhatsApp Business Cloud API (Meta Graph API v27.0) para "
        "Los Álamos del Huilo (Cabaña, Hospedaje y Camping). Soporta:\n"
        "- **Camino B (`cta_url` -> `POST /api/reserva`):** sin error `139000`, con token de sesión de 24h y confirmación automática por WhatsApp.\n"
        "- **Caso 2 (texto estructurado / Camino A `wa.me`):** para visitantes directos desde la web.\n"
        "- **Google Sheets:** persistencia y validación automática de disponibilidad contra la hoja `Alojamientos`."
    ),
    version="2.3.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get(
    "/health",
    tags=["Sistema"],
    summary="Verificación de salud del servicio",
    description="Endpoint ligero para Render y monitoreo de disponibilidad.",
    responses={200: {"description": "Servicio activo."}},
)
async def health_check() -> dict[str, str]:
    """Devuelve estado saludable del servicio y el modo activo."""
    return {
        "status": "ok",
        "service": "bot-los-alamos-del-huilo",
        "trigger_mode": config.BOT_TRIGGER_MODE,
    }


@app.post(
    "/api/reserva",
    tags=["Camino B (Formulario Web)"],
    summary="Recibir reserva directa desde formulario web (`cta_url`)",
    description=(
        "Valida el `session_token` temporal (`?t=tk_...`) generado cuando el cliente "
        "escribió en WhatsApp, guarda la solicitud y consulta disponibilidad en Google "
        "Sheets, y envía **1 sola burbuja** de confirmación automática al WhatsApp del "
        "cliente dentro de la ventana gratuita de 24 horas."
    ),
    responses={
        200: {"description": "Reserva registrada, disponibilidad evaluada y confirmación enviada por WhatsApp."},
        404: {"description": "Token de sesión inexistente o expirado."},
        409: {"description": "Este enlace ya fue utilizado para enviar una solicitud."},
        422: {"description": "Datos del formulario inválidos (ej. `check_out <= check_in`)."},
    },
)
async def crear_reserva_directa(body: ReservaDirectaRequest) -> dict:
    """Endpoint del Camino B: POST directo desde el formulario web al backend."""
    telefono, err = state.resolver_token_sesion(body.session_token, consumir=False)
    if err == "already_used":
        raise HTTPException(
            status_code=409,
            detail="Esta solicitud ya fue enviada anteriormente. Si deseas cotizar de nuevo, escribe 'cotizar' en WhatsApp.",
        )
    if err or not telefono:
        raise HTTPException(
            status_code=404,
            detail="El enlace de sesión expiró o no es válido. Puedes enviar tu consulta directamente por WhatsApp.",
        )

    solicitud = parsers.construir_solicitud_web(
        telefono=telefono,
        session_token=body.session_token,
        nombre=body.nombre,
        correo=body.correo,
        alojamiento=body.alojamiento,
        check_in=body.check_in.isoformat(),
        check_out=body.check_out.isoformat(),
        adultos=body.adultos,
        ninos=body.ninos,
        notas=body.notas,
    )

    # Consumir token para evitar duplicados por doble clic
    state.resolver_token_sesion(body.session_token, consumir=True)
    state.registrar_solicitud(solicitud)
    print(f"[SOLICITUD CAMINO B] {json.dumps(solicitud, ensure_ascii=False)}")

    disponibilidad = await sheets_store.guardar_en_sheets(solicitud)
    mensaje_confirmacion = parsers.formatear_confirmacion(solicitud, disponibilidad=disponibilidad)
    whatsapp_ok = await whatsapp.enviar_texto(telefono, mensaje_confirmacion)

    return {
        "ok": True,
        "solicitud_id": disponibilidad.get("id") if isinstance(disponibilidad, dict) else None,
        "disponible": disponibilidad.get("disponible") if isinstance(disponibilidad, dict) else None,
        "unidad_sugerida": disponibilidad.get("unidad_sugerida") if isinstance(disponibilidad, dict) else "",
        "motivo": disponibilidad.get("motivo") if isinstance(disponibilidad, dict) else "",
        "alternativas": disponibilidad.get("alternativas") if isinstance(disponibilidad, dict) else [],
        "whatsapp_enviado": whatsapp_ok,
        "mensaje_confirmacion": mensaje_confirmacion,
    }


@app.get(
    "/webhook",
    tags=["Webhook Meta"],
    summary="Verificación inicial del webhook de Meta",
    description=(
        "Valida el handshake de suscripción de Meta comparando `hub.mode=subscribe` "
        "y `hub.verify_token` contra `VERIFY_TOKEN`. Devuelve `hub.challenge` en texto plano."
    ),
    responses={
        200: {"description": "Token válido; retorna `hub.challenge` en texto plano."},
        403: {"description": "Token inválido o modo distinto de `subscribe`."},
    },
)
async def verificar_webhook(request: Request) -> Response:
    """Responde al desafío GET de verificación de Meta Developers."""
    params = request.query_params
    if (
        params.get("hub.mode") == "subscribe"
        and params.get("hub.verify_token") == config.VERIFY_TOKEN
    ):
        return Response(content=params.get("hub.challenge"), media_type="text/plain")
    return Response(status_code=403)


@app.post(
    "/webhook",
    tags=["Webhook Meta"],
    summary="Recepción de mensajes y respuestas de WhatsApp",
    description=(
        "Recibe eventos entrantes de Meta WhatsApp Cloud API. Aplica respuesta "
        "rápida `{'status': 'ok'}` ante estados (`statuses`) o tipos no soportados, "
        "idempotencia por `msg['id']`, y enruta:\n"
        "- **Flow `nfm_reply` (si está activo):** parsea el JSON del Flow, consulta Google Sheets y confirma en 1 mensaje.\n"
        "- **Caso 2 (texto estructurado / Camino A `wa.me`):** detecta formularios pre-llenados, consulta Google Sheets y confirma en 1 mensaje.\n"
        "- **Camino B (`cta_url`, por defecto):** ante un mensaje conversacional normal genera un token `?t=tk_...` (24h) y envía 1 botón interactivo `cta_url` (sin error `139000`), respetando el cooldown anti-flooding."
    ),
    responses={200: {"description": "Evento recibido y procesado (`{'status': 'ok'}`)."}},
)
async def recibir_mensaje(request: Request) -> dict[str, str]:
    """Procesa mensajes entrantes desde Meta y despacha Camino B, Caso 2 o Flow."""
    try:
        data = await request.json()
    except Exception:
        return {"status": "ok"}

    try:
        value = data["entry"][0]["changes"][0]["value"]
    except (KeyError, IndexError, TypeError):
        return {"status": "ok"}

    # Responder rápido ante notificaciones de estado (enviado, entregado, leído) u otros eventos
    if "messages" not in value or not value["messages"]:
        return {"status": "ok"}

    msg = value["messages"][0]
    msg_id = msg.get("id", "")
    telefono = msg.get("from")
    tipo_msg = msg.get("type")

    if not telefono or not tipo_msg:
        return {"status": "ok"}

    # Idempotencia: ignorar reintentos duplicados de Meta
    if not state.registrar_mensaje_idempotente(msg_id):
        print(f"[DUPLICADO IGNORADO] msg_id={msg_id}")
        return {"status": "ok"}

    # Respuesta nativa de WhatsApp Flow (nfm_reply) — mantenida por compatibilidad
    if tipo_msg == "interactive":
        interactive = msg.get("interactive", {})
        if interactive.get("type") == "nfm_reply":
            response_json = interactive.get("nfm_reply", {}).get("response_json")
            solicitud = parsers.parsear_respuesta_flow(response_json, telefono=telefono, msg_id=msg_id)
            if solicitud:
                state.registrar_solicitud(solicitud)
                print(f"[SOLICITUD FLOW] {json.dumps(solicitud, ensure_ascii=False)}")
                disponibilidad = await sheets_store.guardar_en_sheets(solicitud)
                await whatsapp.enviar_texto(
                    telefono,
                    parsers.formatear_confirmacion(solicitud, disponibilidad=disponibilidad),
                )
            return {"status": "ok"}
        return {"status": "ok"}

    # Ignorar tipos de mensaje no soportados (audio, imagen, sticker, etc.)
    if tipo_msg != "text":
        return {"status": "ok"}

    texto = msg.get("text", {}).get("body", "").strip()
    if not texto:
        return {"status": "ok"}

    print(f"[IN] de={telefono} msg_id={msg_id} texto={texto!r}")

    # CASO 2 / CAMINO A: Detectar formulario enviado como texto estructurado ANTES del botón CTA
    solicitud_texto = parsers.parsear_formulario_texto(texto, telefono=telefono, msg_id=msg_id)
    if solicitud_texto:
        state.registrar_solicitud(solicitud_texto)
        print(f"[SOLICITUD TEXTO] {json.dumps(solicitud_texto, ensure_ascii=False)}")
        disponibilidad = await sheets_store.guardar_en_sheets(solicitud_texto)
        await whatsapp.enviar_texto(
            telefono,
            parsers.formatear_confirmacion(solicitud_texto, disponibilidad=disponibilidad),
        )
        return {"status": "ok"}

    # Anti-flooding (cooldown)
    if not state.puede_enviar_flow(telefono, texto):
        print(f"[COOLDOWN ACTIVO] de={telefono} (sin reenviar botón/Flow)")
        return {"status": "ok"}

    # Modo Flow explícito (solo si BOT_TRIGGER_MODE=flow)
    if config.BOT_TRIGGER_MODE == "flow":
        if await whatsapp.enviar_flow_cotizacion(telefono):
            state.registrar_flow_enviado(telefono)
        return {"status": "ok"}

    # CAMINO B (por defecto): botón interactivo cta_url con token de sesión de 24h (sin error 139000)
    token = state.crear_token_sesion(telefono)
    url_formulario = _construir_url_formulario_con_token(request, token)
    print(f"[CTA_URL] de={telefono} url={url_formulario}")
    if await whatsapp.enviar_cta_url_formulario(telefono, url_formulario):
        state.registrar_flow_enviado(telefono)
    return {"status": "ok"}


@app.get(
    "/formulario",
    tags=["Frontend"],
    summary="Formulario web de consulta (soporta Camino B `?t=` y Camino A `wa.me`)",
    description="Sirve el formulario standalone `frontend/formulario_reserva.html` o redirige al frontend en Render.",
)
async def ver_formulario(request: Request) -> Response:
    """Devuelve el formulario de reserva HTML si existe; si no, redirige al frontend público."""
    archivo = FRONTEND_DIR / "formulario_reserva.html"
    if archivo.exists():
        return FileResponse(archivo)
    token = request.query_params.get("t", "").strip()
    destino_base = (config.PUBLIC_FORM_URL or config.DEFAULT_PUBLIC_FORM_URL).strip()
    partes = urlsplit(destino_base)
    query_items = [(k, v) for k, v in parse_qsl(partes.query, keep_blank_values=True) if k != "t"]
    if token:
        query_items.append(("t", token))
    destino = urlunsplit((partes.scheme, partes.netloc, partes.path or "/", urlencode(query_items), partes.fragment or "contacto"))
    return RedirectResponse(url=destino, status_code=302)


@app.get("/", include_in_schema=False)
async def ver_inicio() -> Response:
    """Sirve el build de producción `frontend/dist/index.html` si existe; si no, `formulario_reserva.html`."""
    dist_index = FRONTEND_DIST_DIR / "index.html"
    if dist_index.exists():
        return FileResponse(dist_index)
    form_file = FRONTEND_DIR / "formulario_reserva.html"
    if form_file.exists():
        return FileResponse(form_file)
    return Response(status_code=404)


# Montaje de archivos estáticos compilados (si existe frontend/dist) o assets sin pisar /health, /webhook ni /docs
if FRONTEND_DIST_DIR.exists():
    app.mount("/", StaticFiles(directory=FRONTEND_DIST_DIR, html=True), name="frontend_dist")
elif FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="frontend_static")
