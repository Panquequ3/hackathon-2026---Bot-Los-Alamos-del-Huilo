"""Configuración centralizada y constantes de dominio del bot.

Carga las variables desde `.env` mediante `python-dotenv` y expone los
parámetros de conexión a Meta Graph API v27.0, control anti-flooding y
persistencia en Google Sheets (Apps Script).
"""

import os

from dotenv import load_dotenv

load_dotenv()

# ---------------------------------------------------------------------------
# Variables de entorno (Meta WhatsApp Cloud API y Google Sheets)
# ---------------------------------------------------------------------------
VERIFY_TOKEN: str = os.getenv("VERIFY_TOKEN", "mi_token_secreto")
ACCESS_TOKEN: str = os.getenv("WHATSAPP_TOKEN", "")
PHONE_NUMBER_ID: str = os.getenv("PHONE_NUMBER_ID", "")
WHATSAPP_FLOW_ID: str = os.getenv("WHATSAPP_FLOW_ID", "").strip()
WHATSAPP_FLOW_MODE: str = os.getenv("WHATSAPP_FLOW_MODE", "").strip().lower()
FLOW_COOLDOWN_SEGUNDOS: int = int(os.getenv("FLOW_COOLDOWN_SEGUNDOS", "1800"))

GOOGLE_SHEETS_WEBHOOK_URL: str = os.getenv("GOOGLE_SHEETS_WEBHOOK_URL", "").strip()
GOOGLE_SHEETS_SECRET: str = os.getenv("GOOGLE_SHEETS_SECRET", "").strip()

CORS_ORIGINS_RAW: str = os.getenv("CORS_ORIGINS", "*").strip()
CORS_ORIGINS: list[str] = (
    ["*"]
    if not CORS_ORIGINS_RAW or CORS_ORIGINS_RAW == "*"
    else [o.strip() for o in CORS_ORIGINS_RAW.split(",") if o.strip()]
)

GRAPH_API_VERSION: str = "v27.0"
API_URL: str = f"https://graph.facebook.com/{GRAPH_API_VERSION}/{PHONE_NUMBER_ID}/messages"

# ---------------------------------------------------------------------------
# Constantes de dominio y límites en memoria
# ---------------------------------------------------------------------------
MAX_MENSAJES_IDEMPOTENCIA: int = 10_000

# Palabras explícitas que permiten reenviar el Flow aunque el cooldown esté activo
PALABRAS_REENVIO_FLOW: set[str] = {"cotizar", "reservar", "menu"}

# Mapa de normalización para los 3 tipos de alojamiento del negocio
ALOJAMIENTOS_CANONICOS: dict[str, str] = {
    "cabana": "Cabaña",
    "cabaña": "Cabaña",
    "cabanas": "Cabaña",
    "cabañas": "Cabaña",
    "hospedaje": "Hospedaje",
    "hostal": "Hospedaje",
    "camping": "Camping",
}
