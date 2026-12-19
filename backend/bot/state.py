"""Estado en memoria para idempotencia, cooldown anti-flooding y solicitudes.

Mantiene estructuras acotadas en memoria para evitar respuestas duplicadas
ante reintentos de Meta y evitar reenvíos repetitivos del WhatsApp Flow.
"""

from collections import deque
import re
import time
import unicodedata

from backend.bot import config

# Cola + conjunto acotados para idempotencia por msg_id
mensajes_procesados_orden: deque[str] = deque()
mensajes_procesados_set: set[str] = set()

# telefono -> epoch (segundos) del último WhatsApp Flow enviado con éxito
ultimo_flow_por_telefono: dict[str, float] = {}

# Registro en memoria de solicitudes capturadas (Caso 1 y Caso 2)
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
    """Evalúa si corresponde enviar el WhatsApp Flow respetando el cooldown.

    Args:
        telefono: Número del remitente tal como lo entrega Meta.
        texto: Texto del mensaje entrante (permite bypass con palabras clave).
        ahora: Timestamp opcional en segundos (útil para pruebas deterministas).

    Returns:
        `True` si se puede enviar el Flow; `False` si el cooldown está activo.
    """
    if solicita_reenvio_explicito(texto):
        return True
    now = time.time() if ahora is None else ahora
    ultimo = ultimo_flow_por_telefono.get(telefono)
    if ultimo is None:
        return True
    return (now - ultimo) >= config.FLOW_COOLDOWN_SEGUNDOS


def registrar_flow_enviado(telefono: str, ahora: float | None = None) -> None:
    """Marca el instante en que se envió el Flow a `telefono` para activar cooldown."""
    ultimo_flow_por_telefono[telefono] = time.time() if ahora is None else ahora


def registrar_solicitud(solicitud: dict) -> None:
    """Guarda la solicitud estructurada en el historial en memoria."""
    solicitudes_recibidas.append(solicitud)


def reset_state() -> None:
    """Limpia todas las estructuras en memoria (útil para pruebas automatizadas)."""
    mensajes_procesados_orden.clear()
    mensajes_procesados_set.clear()
    ultimo_flow_por_telefono.clear()
    solicitudes_recibidas.clear()
