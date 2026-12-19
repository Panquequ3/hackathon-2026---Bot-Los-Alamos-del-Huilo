"""Entrypoint FastAPI para el webhook de WhatsApp Business de Los Álamos del Huilo.

Orquesta las rutas HTTP delegando la lógica de negocio a los módulos
encapsulados en `backend/bot/`:
- `backend.bot.config`: variables de entorno y constantes.
- `backend.bot.whatsapp`: conexión HTTP con Meta Graph API v27.0.
- `backend.bot.parsers`: parseo de Caso 1 (Flow), Caso 2 (texto) y confirmación.
- `backend.bot.state`: idempotencia por `msg_id` y cooldown anti-flooding.
- `backend.bot.excel_store`: persistencia y exportación en `.xlsx`.
"""

import json

from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse

from backend.bot import config, excel_store, parsers, state, whatsapp

app = FastAPI(
    title="Bot Los Álamos del Huilo — WhatsApp Webhook",
    description=(
        "Webhook de WhatsApp Business Cloud API (Meta Graph API v27.0) para "
        "capturar solicitudes estructuradas de Cabaña, Hospedaje y Camping "
        "mediante WhatsApp Flow nativo (Caso 1) o texto estructurado (Caso 2), "
        "con persistencia automática en Excel."
    ),
    version="2.0.0",
)


@app.get(
    "/export/excel",
    tags=["Exportación"],
    summary="Descargar solicitudes en Excel (.xlsx)",
    description=(
        "Devuelve el archivo `solicitudes_los_alamos.xlsx` con todas las "
        "solicitudes recibidas (Caso 1 y Caso 2). Si aún no existe el archivo, "
        "crea uno vacío con los encabezados formateados."
    ),
    responses={
        200: {
            "description": "Archivo Excel (.xlsx) descargable.",
            "content": {
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": {}
            },
        }
    },
)
async def descargar_excel() -> FileResponse:
    """Retorna el libro `.xlsx` actualizado para descarga directa."""
    ruta = excel_store.asegurar_excel()
    return FileResponse(
        path=ruta,
        filename=ruta.name,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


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
        "- **Caso 1B (`nfm_reply`):** parsea el JSON del WhatsApp Flow, guarda en Excel y confirma en 1 mensaje.\n"
        "- **Caso 2 (texto estructurado):** detecta formularios pre-llenados antes del Flow, guarda en Excel y confirma en 1 mensaje.\n"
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
                excel_store.guardar_en_excel(solicitud)
                print(f"[SOLICITUD FLOW] {json.dumps(solicitud, ensure_ascii=False)}")
                await whatsapp.enviar_texto(telefono, parsers.formatear_confirmacion(solicitud))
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
        excel_store.guardar_en_excel(solicitud_texto)
        print(f"[SOLICITUD TEXTO] {json.dumps(solicitud_texto, ensure_ascii=False)}")
        await whatsapp.enviar_texto(telefono, parsers.formatear_confirmacion(solicitud_texto))
        return {"status": "ok"}

    # CASO 1A: Mensaje conversacional normal -> enviar WhatsApp Flow (con cooldown)
    if not state.puede_enviar_flow(telefono, texto):
        print(f"[COOLDOWN ACTIVO] de={telefono} (sin reenviar Flow)")
        return {"status": "ok"}

    if await whatsapp.enviar_flow_cotizacion(telefono):
        state.registrar_flow_enviado(telefono)
    return {"status": "ok"}
