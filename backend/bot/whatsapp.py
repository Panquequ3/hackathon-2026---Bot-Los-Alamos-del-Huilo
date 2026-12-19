"""Cliente HTTP para la conexión con Meta WhatsApp Business Cloud API v27.0.

Encapsula el envío de mensajes de texto consolidados (1 burbuja por respuesta)
y el disparo del WhatsApp Flow interactivo (Caso 1). Nunca inicia conversaciones
proactivas sin un mensaje previo del cliente.
"""

import time

import httpx

from backend.bot import config


async def enviar_a_meta(payload: dict) -> bool:
    """Envía un payload JSON al endpoint `/messages` de Meta Graph API v27.0.

    Args:
        payload: Diccionario siguiendo el esquema oficial de WhatsApp Cloud API.

    Returns:
        `True` si Meta respondió 2xx; `False` si faltan credenciales o hubo error HTTP.
    """
    if not config.ACCESS_TOKEN or not config.PHONE_NUMBER_ID:
        print("[META ERROR] Faltan WHATSAPP_TOKEN o PHONE_NUMBER_ID en el entorno.")
        return False

    headers = {
        "Authorization": f"Bearer {config.ACCESS_TOKEN}",
        "Content-Type": "application/json",
    }
    url = f"https://graph.facebook.com/{config.GRAPH_API_VERSION}/{config.PHONE_NUMBER_ID}/messages"
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.post(url, json=payload, headers=headers)
        if r.is_error:
            print(f"[META ERROR] {r.status_code} {url}\n{r.text}")
            return False
        print(f"[META OK] {r.status_code} enviado a {payload.get('to')}")
        return True


async def enviar_texto(telefono: str, texto: str) -> bool:
    """Envía 1 solo mensaje de texto consolidado al cliente.

    Args:
        telefono: Número destino en formato internacional sin `+`.
        texto: Cuerpo del mensaje (admite formato Markdown de WhatsApp).

    Returns:
        `True` si Meta aceptó el mensaje.
    """
    return await enviar_a_meta({
        "messaging_product": "whatsapp",
        "to": telefono,
        "type": "text",
        "text": {"body": texto},
    })


def construir_payload_flow(telefono: str) -> dict:
    """Construye el payload `interactive` tipo `flow` v3 hacia pantalla `COTIZACION`.

    Incluye `"mode": "draft"` únicamente cuando `WHATSAPP_FLOW_MODE=draft`.

    Args:
        telefono: Número destino en formato internacional sin `+`.

    Returns:
        Diccionario listo para enviar a Meta Graph API `/messages`.
    """
    parametros: dict = {
        "flow_message_version": "3",
        "flow_token": f"cotizacion_{telefono}_{int(time.time())}",
        "flow_id": config.WHATSAPP_FLOW_ID,
        "flow_cta": "Cotizar estadía",
        "flow_action": "navigate",
        "flow_action_payload": {
            "screen": "COTIZACION",
        },
    }
    if config.WHATSAPP_FLOW_MODE == "draft":
        parametros["mode"] = "draft"

    return {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": telefono,
        "type": "interactive",
        "interactive": {
            "type": "flow",
            "header": {
                "type": "text",
                "text": "Los Álamos del Huilo",
            },
            "body": {
                "text": (
                    "¡Hola! Para entregarte disponibilidad y tarifa más rápido, "
                    "completa este breve formulario con tu estadía."
                ),
            },
            "footer": {
                "text": "Cabaña • Hospedaje • Camping",
            },
            "action": {
                "name": "flow",
                "parameters": parametros,
            },
        },
    }


async def enviar_flow_cotizacion(telefono: str) -> bool:
    """Envía el mensaje interactivo de WhatsApp Flow al cliente.

    Args:
        telefono: Número destino en formato internacional sin `+`.

    Returns:
        `True` si `WHATSAPP_FLOW_ID` está configurado y Meta aceptó el envío.
    """
    if not config.WHATSAPP_FLOW_ID:
        print("[CONFIG ERROR] WHATSAPP_FLOW_ID no está configurado en .env.")
        return False

    return await enviar_a_meta(construir_payload_flow(telefono))


def construir_payload_cta_url(telefono: str, url_formulario: str) -> dict:
    """Construye el mensaje interactivo `cta_url` (Camino B, libre de error 139000).

    Args:
        telefono: Número destino en formato internacional sin `+`.
        url_formulario: URL HTTPS completa al formulario web (con `?t=tk_...`).

    Returns:
        Diccionario listo para enviar a Meta Graph API `/messages`.
    """
    return {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": telefono,
        "type": "interactive",
        "interactive": {
            "type": "cta_url",
            "body": {
                "text": (
                    "¡Hola! Gracias por escribirnos a Los Álamos del Huilo 🌲. "
                    "Para cotizar o reservar, completa tus datos en este formulario:"
                ),
            },
            "footer": {
                "text": "Reserva directa · Sin comisiones",
            },
            "action": {
                "name": "cta_url",
                "parameters": {
                    "display_text": "Abrir formulario",
                    "url": url_formulario,
                },
            },
        },
    }


async def enviar_cta_url_formulario(telefono: str, url_formulario: str) -> bool:
    """Envía 1 solo mensaje interactivo `cta_url` apuntando al formulario con token.

    Args:
        telefono: Número destino en formato internacional sin `+`.
        url_formulario: URL HTTPS pública al formulario con `?t=tk_...`.

    Returns:
        `True` si Meta aceptó el mensaje.
    """
    if not url_formulario or not url_formulario.startswith(("http://", "https://")):
        print("[CONFIG ERROR] PUBLIC_FORM_URL no está configurada con una URL válida.")
        return False

    return await enviar_a_meta(construir_payload_cta_url(telefono, url_formulario))
