import os
import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, Request, Response

load_dotenv()

app = FastAPI()

VERIFY_TOKEN = os.getenv("VERIFY_TOKEN", "mi_token_secreto")
ACCESS_TOKEN = os.getenv("WHATSAPP_TOKEN")
PHONE_NUMBER_ID = os.getenv("PHONE_NUMBER_ID")
API_URL = f"https://graph.facebook.com/v27.0/{PHONE_NUMBER_ID}/messages"

# Memoria temporal para pruebas (en producción usa Redis o PostgreSQL)
sesiones: dict[str, dict] = {}


async def enviar_a_meta(payload: dict):
    headers = {
        "Authorization": f"Bearer {ACCESS_TOKEN}",
        "Content-Type": "application/json",
    }
    async with httpx.AsyncClient() as client:
        r = await client.post(API_URL, json=payload, headers=headers)
        if r.is_error:
            print(f"[META ERROR] {r.status_code} {API_URL}\n{r.text}")
            return
        print(f"[META OK] {r.status_code} enviado a {payload.get('to')}")


async def enviar_texto(telefono: str, texto: str):
    await enviar_a_meta({
        "messaging_product": "whatsapp",
        "to": telefono,
        "type": "text",
        "text": {"body": texto},
    })


async def enviar_botones_alojamiento(telefono: str):
    await enviar_a_meta({
        "messaging_product": "whatsapp",
        "to": telefono,
        "type": "interactive",
        "interactive": {
            "type": "button",
            "body": {"text": "¡Hola! ¿Qué te gustaría reservar?"},
            "action": {
                "buttons": [
                    {"type": "reply", "reply": {"id": "cabana", "title": "Cabaña"}},
                    {"type": "reply", "reply": {"id": "camping", "title": "Camping"}},
                    {"type": "reply", "reply": {"id": "hostal", "title": "Hostal"}},
                ]
            },
        },
    })


# 1) Verificación inicial de Meta (solo ocurre al configurar el webhook)
@app.get("/webhook")
async def verificar_webhook(request: Request):
    params = request.query_params
    if (
        params.get("hub.mode") == "subscribe"
        and params.get("hub.verify_token") == VERIFY_TOKEN
    ):
        return Response(content=params.get("hub.challenge"), media_type="text/plain")
    return Response(status_code=403)


# 2) Recepción de mensajes y botones
@app.post("/webhook")
async def recibir_mensaje(request: Request):
    data = await request.json()

    try:
        value = data["entry"][0]["changes"][0]["value"]
        # Ignorar notificaciones de estado (enviado, entregado, leído)
        if "messages" not in value:
            print(f"[WEBHOOK SIN MENSAJE] keys={list(value.keys())}")
            return {"status": "ok"}

        msg = value["messages"][0]
        telefono = msg["from"]
        tipo_msg = msg["type"]
    except (KeyError, IndexError) as e:
        print(f"[WEBHOOK FORMATO RARO] {e} data={data}")
        return {"status": "ok"}

    # Extraer texto o ID del botón presionado
    if tipo_msg == "text":
        entrada = msg["text"]["body"].strip()
    elif tipo_msg == "interactive" and msg["interactive"]["type"] == "button_reply":
        entrada = msg["interactive"]["button_reply"]["title"]
    else:
        print(f"[IN IGNORADO] de={telefono} tipo={tipo_msg} msg={msg}")
        return {"status": "ok"}

    print(f"[IN] de={telefono} tipo={tipo_msg} entrada={entrada!r}")

    # Máquina de estados por cliente
    sesion = sesiones.get(telefono)

    if not sesion or entrada.lower() in {"hola", "reservar", "menu", "menú"}:
        sesiones[telefono] = {"paso": "ESPERANDO_TIPO", "datos": {}}
        await enviar_botones_alojamiento(telefono)

    elif sesion["paso"] == "ESPERANDO_TIPO":
        sesion["datos"]["alojamiento"] = entrada
        sesion["paso"] = "ESPERANDO_PERSONAS"
        await enviar_texto(telefono, f"Perfecto, *{entrada}*. ¿Para cuántas personas sería?")

    elif sesion["paso"] == "ESPERANDO_PERSONAS":
        sesion["datos"]["personas"] = entrada
        sesion["paso"] = "ESPERANDO_FECHAS"
        await enviar_texto(telefono, "¿En qué días o fechas te gustaría alojarte?")

    elif sesion["paso"] == "ESPERANDO_FECHAS":
        sesion["datos"]["fechas"] = entrada
        datos = sesion["datos"]

        resumen = (
            "¡Listo! Recibimos tu solicitud:\n"
            f"- Alojamiento: {datos['alojamiento']}\n"
            f"- Personas: {datos['personas']}\n"
            f"- Fechas: {datos['fechas']}\n\n"
            "El encargado revisará disponibilidad y te responderá a la brevedad."
        )
        await enviar_texto(telefono, resumen)

        # Aquí puedes reenviar el resumen al WhatsApp del arrendador,
        # guardarlo en base de datos o disparar un correo.
        del sesiones[telefono]

    return {"status": "ok"}