"""Configuración centralizada y constantes de dominio del bot.

Carga las variables desde `.env` mediante `python-dotenv` y expone los
parámetros de conexión a Meta Graph API v27.0, modo de respuesta (`cta_url` o
`flow`), tokens de sesión temporales, control anti-flooding, CORS y Google Sheets.
"""

import os

from dotenv import load_dotenv

load_dotenv()

# ---------------------------------------------------------------------------
# Variables de entorno (Meta WhatsApp Cloud API, Camino B cta_url y Google Sheets)
# ---------------------------------------------------------------------------
VERIFY_TOKEN: str = os.getenv("VERIFY_TOKEN", "mi_token_secreto")
ACCESS_TOKEN: str = os.getenv("WHATSAPP_TOKEN", "")
PHONE_NUMBER_ID: str = os.getenv("PHONE_NUMBER_ID", "")

# Modo de respuesta ante saludo inicial: "cta_url" (Camino B, sin error 139000) o "flow"
BOT_TRIGGER_MODE: str = os.getenv("BOT_TRIGGER_MODE", "cta_url").strip().lower() or "cta_url"

# URL pública del formulario web para el botón cta_url (ej. https://tu-app.onrender.com/formulario)
# Si se deja vacía en Render, se deriva automáticamente desde RENDER_EXTERNAL_URL.
_RENDER_EXTERNAL_URL: str = os.getenv("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
PUBLIC_FORM_URL: str = os.getenv("PUBLIC_FORM_URL", "").strip() or (
    f"{_RENDER_EXTERNAL_URL}/formulario" if _RENDER_EXTERNAL_URL else ""
)
SESSION_TOKEN_TTL_SEGUNDOS: int = int(os.getenv("SESSION_TOKEN_TTL_SEGUNDOS", "86400"))

# Variables de WhatsApp Flow (conservadas por compatibilidad si luego verifican la cuenta)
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
MAX_TOKENS_SESION: int = 10_000

# Palabras explícitas que permiten reenviar el CTA/Flow aunque el cooldown esté activo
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
