"""Estado en memoria para idempotencia, cooldown anti-flooding, sesiones CTA y solicitudes.

Mantiene estructuras acotadas en memoria para evitar respuestas duplicadas
ante reintentos de Meta, evitar reenvíos repetitivos del botón/Flow y vincular
tokens temporales `?t=tk_...` (Camino B) con el teléfono del cliente dentro de
la ventana de servicio gratuita de 24 horas.
"""

from collections import deque
import re
import secrets
import time
import unicodedata

from backend.bot import config

# Cola + conjunto acotados para idempotencia por msg_id
mensajes_procesados_orden: deque[str] = deque()
mensajes_procesados_set: set[str] = set()

# telefono -> epoch (segundos) del último botón CTA / Flow enviado con éxito
ultimo_flow_por_telefono: dict[str, float] = {}

# session_token -> {"telefono": str, "creado_en": float, "usado": bool}
sesiones_cta_por_token: dict[str, dict] = {}
sesiones_cta_orden: deque[str] = deque()

# Registro en memoria de solicitudes capturadas (Camino B, Caso 2 y Flow)
solicitudes_recibidas: list[dict] = []


def _normalizar_simple(texto: str) -> str:
    """Convierte a minúsculas ASCII sin tildes para búsqueda de palabras clave."""
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    return sin_tildes.lower().strip()


def registrar_mensaje_idempotente(msg_id: str) -> bool:
    """Registra `msg_id` y devuelve `True` si es nuevo o `False` si es duplicado.

    Args:
        msg_id: Identificador único del mensaje enviado por Meta (`msg["id"]`).

    Returns:
        `True` cuando el mensaje debe procesarse; `False` cuando ya fue visto.
    """
    if not msg_id:
        return True
    if msg_id in mensajes_procesados_set:
        return False

    mensajes_procesados_set.add(msg_id)
    mensajes_procesados_orden.append(msg_id)
    while len(mensajes_procesados_orden) > config.MAX_MENSAJES_IDEMPOTENCIA:
        antiguo = mensajes_procesados_orden.popleft()
        mensajes_procesados_set.discard(antiguo)
    return True


def solicita_reenvio_explicito(texto: str) -> bool:
    """Indica si el texto pide explícitamente cotizar, reservar o menú.

    Args:
        texto: Mensaje de texto recibido desde WhatsApp.

    Returns:
        `True` si contiene alguna palabra de `config.PALABRAS_REENVIO_FLOW`.
    """
    palabras = set(re.findall(r"[a-z]+", _normalizar_simple(texto)))
    return bool(palabras & config.PALABRAS_REENVIO_FLOW)


def puede_enviar_flow(telefono: str, texto: str, ahora: float | None = None) -> bool:
    """Evalúa si corresponde enviar el botón CTA / Flow respetando el cooldown.

    Args:
        telefono: Número del remitente tal como lo entrega Meta.
        texto: Texto del mensaje entrante (permite bypass con palabras clave).
        ahora: Timestamp opcional en segundos (útil para pruebas deterministas).

    Returns:
        `True` si se puede enviar; `False` si el cooldown está activo.
    """
    if solicita_reenvio_explicito(texto):
        return True
    now = time.time() if ahora is None else ahora
    ultimo = ultimo_flow_por_telefono.get(telefono)
    if ultimo is None:
        return True
    return (now - ultimo) >= config.FLOW_COOLDOWN_SEGUNDOS


def registrar_flow_enviado(telefono: str, ahora: float | None = None) -> None:
    """Marca el instante en que se envió el CTA/Flow a `telefono` para activar cooldown."""
    ultimo_flow_por_telefono[telefono] = time.time() if ahora is None else ahora


def crear_token_sesion(telefono: str, ahora: float | None = None) -> str:
    """Genera y almacena un token temporal `tk_...` asociado al `telefono` del cliente.

    Permite que el formulario web envíe por `POST /api/reserva` sin pedir teléfono
    al cliente y respondiendo dentro de la ventana de 24h ya abierta ($0 en plantillas).

    Args:
        telefono: Número de WhatsApp del remitente (formato Meta, sin `+`).
        ahora: Timestamp opcional en segundos.

    Returns:
        Token único corto con prefijo `tk_` (ej. `tk_9f2a1c3d`).
    """
    now = time.time() if ahora is None else ahora
    token = f"tk_{secrets.token_hex(6)}"
    sesiones_cta_por_token[token] = {
        "telefono": telefono,
        "creado_en": now,
        "usado": False,
    }
    sesiones_cta_orden.append(token)
    while len(sesiones_cta_orden) > config.MAX_TOKENS_SESION:
        antiguo = sesiones_cta_orden.popleft()
        sesiones_cta_por_token.pop(antiguo, None)
    return token


def resolver_token_sesion(
    token: str,
    consumir: bool = False,
    ahora: float | None = None,
) -> tuple[str | None, str | None]:
    """Valida un `session_token` y devuelve `(telefono, error)`.

    Args:
        token: Token recibido desde el formulario web (`?t=tk_...`).
        consumir: Si es `True`, marca el token como usado para evitar envíos duplicados.
        ahora: Timestamp opcional en segundos.

    Returns:
        Tupla `(telefono, None)` si el token es válido y vigente; o `(None, motivo)`
        si no existe, ya fue usado o venció el TTL de 24 horas.
    """
    limpio = (token or "").strip()
    if not limpio:
        return None, "missing"

    registro = sesiones_cta_por_token.get(limpio)
    if not registro:
        return None, "not_found"

    if registro.get("usado"):
        return None, "already_used"

    now = time.time() if ahora is None else ahora
    if (now - registro["creado_en"]) > config.SESSION_TOKEN_TTL_SEGUNDOS:
        sesiones_cta_por_token.pop(limpio, None)
        return None, "expired"

    if consumir:
        registro["usado"] = True

    return registro["telefono"], None


def registrar_solicitud(solicitud: dict) -> None:
    """Guarda la solicitud estructurada en el historial en memoria."""
    solicitudes_recibidas.append(solicitud)


def reset_state() -> None:
    """Limpia todas las estructuras en memoria (útil para pruebas automatizadas)."""
    mensajes_procesados_orden.clear()
    mensajes_procesados_set.clear()
    ultimo_flow_por_telefono.clear()
    sesiones_cta_por_token.clear()
    sesiones_cta_orden.clear()
    solicitudes_recibidas.clear()
