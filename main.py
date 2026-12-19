"""Entrypoint FastAPI para Los Álamos del Huilo (Webhook WhatsApp + Frontend).

Orquesta las rutas HTTP y sirve los archivos estáticos de `frontend/` en Render,
delegando la lógica de negocio a los módulos encapsulados en `backend/bot/`:
- `backend.bot.config`: variables de entorno, CORS y constantes.
- `backend.bot.whatsapp`: conexión HTTP con Meta Graph API v27.0.
- `backend.bot.parsers`: parseo de Caso 1 (Flow), Caso 2 (texto) y confirmación.
- `backend.bot.state`: idempotencia por `msg_id` y cooldown anti-flooding.
- `backend.bot.sheets_store`: persistencia y disponibilidad en Google Sheets.
"""

import json
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.bot import config, parsers, sheets_store, state, whatsapp

BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BASE_DIR / "frontend"

app = FastAPI(
    title="Bot Los Álamos del Huilo — WhatsApp Webhook & Frontend",
    description=(
        "Webhook de WhatsApp Business Cloud API (Meta Graph API v27.0) para "
        "capturar solicitudes estructuradas de Cabaña, Hospedaje y Camping "
        "mediante WhatsApp Flow nativo (Caso 1) o texto estructurado (Caso 2), "
        "con verificación de disponibilidad en Google Sheets y soporte para servir el frontend."
    ),
    version="2.2.0",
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
    """Devuelve estado saludable del servicio."""
    return {"status": "ok", "service": "bot-los-alamos-del-huilo"}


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
        "- **Caso 1B (`nfm_reply`):** parsea el JSON del WhatsApp Flow, consulta disponibilidad en Google Sheets y responde en 1 mensaje.\n"
        "- **Caso 2 (texto estructurado):** detecta formularios pre-llenados antes del Flow, consulta disponibilidad en Google Sheets y responde en 1 mensaje.\n"
        "- **Caso 1A (texto normal):** envía 1 mensaje interactivo de WhatsApp Flow respetando el cooldown anti-flooding."
    ),
    responses={200: {"description": "Evento recibido y procesado (`{'status': 'ok'}`)."}},
)
async def recibir_mensaje(request: Request) -> dict[str, str]:
    """Procesa mensajes entrantes desde Meta y despacha Caso 1 o Caso 2."""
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

    # CASO 1B: Respuesta nativa de WhatsApp Flow (nfm_reply)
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

    # CASO 2: Detectar formulario enviado como texto estructurado ANTES del Flow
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

    # CASO 1A: Mensaje conversacional normal -> enviar WhatsApp Flow (con cooldown)
    if not state.puede_enviar_flow(telefono, texto):
        print(f"[COOLDOWN ACTIVO] de={telefono} (sin reenviar Flow)")
        return {"status": "ok"}

    if await whatsapp.enviar_flow_cotizacion(telefono):
        state.registrar_flow_enviado(telefono)
    return {"status": "ok"}


@app.get(
    "/formulario",
    tags=["Frontend"],
    summary="Formulario web de consulta por WhatsApp",
    description="Sirve el formulario standalone `frontend/formulario_reserva.html`.",
)
async def ver_formulario() -> Response:
    """Devuelve el formulario de reserva HTML si existe."""
    archivo = FRONTEND_DIR / "formulario_reserva.html"
    if archivo.exists():
        return FileResponse(archivo)
    return Response(status_code=404)


@app.get("/", include_in_schema=False)
async def ver_inicio() -> Response:
    """Sirve `frontend/index.html` apenas exista; mientras tanto muestra `formulario_reserva.html`."""
    index_file = FRONTEND_DIR / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    form_file = FRONTEND_DIR / "formulario_reserva.html"
    if form_file.exists():
        return FileResponse(form_file)
    return Response(status_code=404)


# Montaje de archivos estáticos al final para no interferir con /health, /webhook ni /docs
if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
