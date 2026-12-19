from collections import deque
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import threading
import time
import unicodedata

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

load_dotenv()

app = FastAPI(title="Bot Los Álamos del Huilo - WhatsApp Webhook")

# ---------------------------------------------------------------------------
# Configuración (variables de entorno)
# ---------------------------------------------------------------------------
VERIFY_TOKEN = os.getenv("VERIFY_TOKEN", "mi_token_secreto")
ACCESS_TOKEN = os.getenv("WHATSAPP_TOKEN", "")
PHONE_NUMBER_ID = os.getenv("PHONE_NUMBER_ID", "")
WHATSAPP_FLOW_ID = os.getenv("WHATSAPP_FLOW_ID", "").strip()
WHATSAPP_FLOW_MODE = os.getenv("WHATSAPP_FLOW_MODE", "").strip().lower()
FLOW_COOLDOWN_SEGUNDOS = int(os.getenv("FLOW_COOLDOWN_SEGUNDOS", "1800"))
EXCEL_PATH = Path(os.getenv("EXCEL_PATH", "solicitudes_los_alamos.xlsx"))

API_URL = f"https://graph.facebook.com/v27.0/{PHONE_NUMBER_ID}/messages"

# Palabras explícitas que permiten reenviar el Flow aunque esté activo el cooldown
PALABRAS_REENVIO_FLOW = {"cotizar", "reservar", "menu"}

# Mapa de normalización para tipos de alojamiento
ALOJAMIENTOS_CANONICOS = {
    "cabana": "Cabaña",
    "cabaña": "Cabaña",
    "cabanas": "Cabaña",
    "cabañas": "Cabaña",
    "hospedaje": "Hospedaje",
    "hostal": "Hospedaje",
    "camping": "Camping",
}

# ---------------------------------------------------------------------------
# Estado en memoria (idempotencia, cooldown y registro de solicitudes)
# ---------------------------------------------------------------------------
MAX_MENSAJES_IDEMPOTENCIA = 10_000
mensajes_procesados_orden: deque[str] = deque()
mensajes_procesados_set: set[str] = set()

# telefono -> timestamp (epoch segundos) del último Flow enviado
ultimo_flow_por_telefono: dict[str, float] = {}

# Registro en memoria de solicitudes capturadas (Caso 1 y Caso 2)
solicitudes_recibidas: list[dict] = []

# Lock para escritura segura en el archivo Excel
_excel_lock = threading.Lock()

EXCEL_COLUMNAS = [
    ("ID", 6),
    ("Fecha recepción", 20),
    ("Origen", 19),
    ("Teléfono", 16),
    ("Nombre", 22),
    ("Correo", 26),
    ("Alojamiento", 14),
    ("Check-in", 13),
    ("Check-out", 13),
    ("Noches", 9),
    ("Fechas (texto)", 34),
    ("Adultos", 10),
    ("Niños", 10),
    ("Personas", 10),
    ("Notas", 30),
    ("Estado", 12),
    ("JSON completo", 45),
]


def _crear_libro_excel(ruta: Path) -> Workbook:
    wb = Workbook()
    ws = wb.active
    ws.title = "Solicitudes"

    header_fill = PatternFill(start_color="1B4332", end_color="1B4332", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")

    ws.append([titulo for titulo, _ in EXCEL_COLUMNAS])
    for col_idx, (_, ancho) in enumerate(EXCEL_COLUMNAS, start=1):
        celda = ws.cell(row=1, column=col_idx)
        celda.fill = header_fill
        celda.font = header_font
        celda.alignment = Alignment(horizontal="center", vertical="center")
        col_letra = celda.column_letter
        ws.column_dimensions[col_letra].width = ancho

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{ws.cell(row=1, column=len(EXCEL_COLUMNAS)).column_letter}1"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    wb.save(ruta)
    return wb


def asegurar_excel(ruta: Path | None = None) -> Path:
    destino = EXCEL_PATH if ruta is None else ruta
    with _excel_lock:
        if not destino.exists():
            _crear_libro_excel(destino)
    return destino


def _migrar_excel_si_cambian_columnas(wb: Workbook, destino: Path) -> Workbook:
    """Si un Excel previo tiene encabezados antiguos, migra sus filas al esquema actual."""
    ws = wb["Solicitudes"] if "Solicitudes" in wb.sheetnames else wb.active
    titulos_esperados = [titulo for titulo, _ in EXCEL_COLUMNAS]
    titulos_actuales = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    if titulos_actuales == titulos_esperados:
        return wb

    filas_previas = []
    for r in range(2, ws.max_row + 1):
        mapa = {
            titulos_actuales[c - 1]: ws.cell(r, c).value
            for c in range(1, len(titulos_actuales) + 1)
            if titulos_actuales[c - 1] is not None
        }
        filas_previas.append([mapa.get(titulo, "") for titulo in titulos_esperados])

    nuevo_wb = _crear_libro_excel(destino)
    nueva_ws = nuevo_wb["Solicitudes"]
    for fila in filas_previas:
        nueva_ws.append(fila)
    nueva_ws.auto_filter.ref = f"A1:{nueva_ws.cell(row=1, column=len(EXCEL_COLUMNAS)).column_letter}{nueva_ws.max_row}"
    nuevo_wb.save(destino)
    return nuevo_wb


def guardar_en_excel(solicitud: dict, ruta: Path | None = None) -> int | None:
    """Agrega una fila con la solicitud al archivo .xlsx y devuelve el ID incremental."""
    destino = EXCEL_PATH if ruta is None else ruta
    with _excel_lock:
        try:
            if destino.exists():
                wb = load_workbook(destino)
                wb = _migrar_excel_si_cambian_columnas(wb, destino)
                ws = wb["Solicitudes"] if "Solicitudes" in wb.sheetnames else wb.active
            else:
                wb = _crear_libro_excel(destino)
                ws = wb["Solicitudes"]

            nuevo_id = max(ws.max_row, 1)  # fila 1 es encabezado -> primera solicitud = 1
            fecha_legible = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            fila = [
                nuevo_id,
                fecha_legible,
                solicitud.get("origen") or "",
                solicitud.get("telefono") or "",
                solicitud.get("nombre") or "",
                solicitud.get("correo") or "",
                solicitud.get("alojamiento") or "",
                solicitud.get("check_in") or "",
                solicitud.get("check_out") or "",
                solicitud.get("noches") if solicitud.get("noches") is not None else "",
                solicitud.get("fechas") or "",
                solicitud.get("adultos") if solicitud.get("adultos") is not None else "",
                solicitud.get("ninos") if solicitud.get("ninos") is not None else "",
                solicitud.get("personas") if solicitud.get("personas") is not None else "",
                solicitud.get("notas") or "",
                "Recibida",
                json.dumps(solicitud, ensure_ascii=False),
            ]
            ws.append(fila)
            ws.auto_filter.ref = f"A1:{ws.cell(row=1, column=len(EXCEL_COLUMNAS)).column_letter}{ws.max_row}"
            wb.save(destino)
            print(f"[EXCEL OK] Solicitud #{nuevo_id} guardada en {destino}")
            return nuevo_id
        except Exception as exc:
            print(f"[EXCEL ERROR] No se pudo guardar en {destino}: {exc}")
            return None


def registrar_mensaje_idempotente(msg_id: str) -> bool:
    """Devuelve True si el msg_id es nuevo; False si ya fue procesado."""
    if not msg_id:
        return True
    if msg_id in mensajes_procesados_set:
        return False

    mensajes_procesados_set.add(msg_id)
    mensajes_procesados_orden.append(msg_id)
    while len(mensajes_procesados_orden) > MAX_MENSAJES_IDEMPOTENCIA:
        antiguo = mensajes_procesados_orden.popleft()
        mensajes_procesados_set.discard(antiguo)
    return True


def normalizar_texto_simple(texto: str) -> str:
    """Minúsculas y sin tildes para comparar palabras clave."""
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    return sin_tildes.lower().strip()


def solicita_reenvio_explicito(texto: str) -> bool:
    """Detecta si el usuario pide explícitamente cotizar, reservar o menú."""
    palabras = set(re.findall(r"[a-z]+", normalizar_texto_simple(texto)))
    return bool(palabras & PALABRAS_REENVIO_FLOW)


def puede_enviar_flow(telefono: str, texto: str, ahora: float | None = None) -> bool:
    """Aplica cooldown anti-flooding salvo palabras explícitas."""
    if solicita_reenvio_explicito(texto):
        return True
    now = time.time() if ahora is None else ahora
    ultimo = ultimo_flow_por_telefono.get(telefono)
    if ultimo is None:
        return True
    return (now - ultimo) >= FLOW_COOLDOWN_SEGUNDOS


def normalizar_alojamiento(valor: str | None) -> str | None:
    if not valor:
        return None
    limpio = valor.strip()
    if not limpio:
        return None
    clave = normalizar_texto_simple(limpio)
    return ALOJAMIENTOS_CANONICOS.get(clave, limpio)


def normalizar_fecha_datepicker(valor: object) -> str | None:
    """Convierte fecha de DatePicker en YYYY-MM-DD o timestamp (ms / s) a YYYY-MM-DD."""
    if valor is None:
        return None

    if isinstance(valor, (int, float)):
        ts = float(valor)
        if ts > 1e11:  # milisegundos
            ts /= 1000.0
        return datetime.fromtimestamp(ts, tz=timezone.utc).date().isoformat()

    texto = str(valor).strip()
    if not texto:
        return None

    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", texto):
        return texto

    if re.fullmatch(r"-?\d+(\.\d+)?", texto):
        ts = float(texto)
        if abs(ts) > 1e11:  # milisegundos
            ts /= 1000.0
        return datetime.fromtimestamp(ts, tz=timezone.utc).date().isoformat()

    # Formato ISO extendido con hora (ej. 2027-01-15T00:00:00Z)
    match_iso = re.match(r"^(\d{4}-\d{2}-\d{2})T", texto)
    if match_iso:
        return match_iso.group(1)

    return texto


def calcular_noches(check_in: str | None, check_out: str | None) -> int | None:
    if not check_in or not check_out:
        return None
    try:
        f_in = datetime.strptime(check_in, "%Y-%m-%d").date()
        f_out = datetime.strptime(check_out, "%Y-%m-%d").date()
    except ValueError:
        return None
    diff = (f_out - f_in).days
    return diff if diff > 0 else None


# ---------------------------------------------------------------------------
# Cliente Meta Graph API v27.0 (1 burbuja por respuesta)
# ---------------------------------------------------------------------------
async def enviar_a_meta(payload: dict) -> bool:
    if not ACCESS_TOKEN or not PHONE_NUMBER_ID:
        print("[META ERROR] Faltan WHATSAPP_TOKEN o PHONE_NUMBER_ID en el entorno.")
        return False

    headers = {
        "Authorization": f"Bearer {ACCESS_TOKEN}",
        "Content-Type": "application/json",
    }
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.post(API_URL, json=payload, headers=headers)
        if r.is_error:
            print(f"[META ERROR] {r.status_code} {API_URL}\n{r.text}")
            return False
        print(f"[META OK] {r.status_code} enviado a {payload.get('to')}")
        return True


async def enviar_texto(telefono: str, texto: str) -> bool:
    return await enviar_a_meta({
        "messaging_product": "whatsapp",
        "to": telefono,
        "type": "text",
        "text": {"body": texto},
    })


def construir_payload_flow(telefono: str) -> dict:
    """Construye el mensaje interactivo de WhatsApp Flow v3 hacia pantalla COTIZACION."""
    parametros: dict = {
        "flow_message_version": "3",
        "flow_token": f"cotizacion_{telefono}_{int(time.time())}",
        "flow_id": WHATSAPP_FLOW_ID,
        "flow_cta": "Cotizar estadía",
        "flow_action": "navigate",
        "flow_action_payload": {
            "screen": "COTIZACION",
        },
    }
    if WHATSAPP_FLOW_MODE == "draft":
        parametros["mode"] = "draft"

    return {
        "messaging_product": "whatsapp",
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
    if not WHATSAPP_FLOW_ID:
        print("[CONFIG ERROR] WHATSAPP_FLOW_ID no está configurado en .env.")
        return False

    ok = await enviar_a_meta(construir_payload_flow(telefono))
    if ok:
        ultimo_flow_por_telefono[telefono] = time.time()
    return ok


# ---------------------------------------------------------------------------
# CASO 1: Parseo de respuesta nfm_reply de WhatsApp Flow
# ---------------------------------------------------------------------------
def parsear_respuesta_flow(response_json_raw: str | dict, telefono: str, msg_id: str) -> dict | None:
    try:
        raw = json.loads(response_json_raw) if isinstance(response_json_raw, str) else response_json_raw
    except (json.JSONDecodeError, TypeError) as exc:
        print(f"[FLOW PARSE ERROR] response_json inválido: {exc}")
        return None

    if not isinstance(raw, dict):
        return None

    nombre_raw = raw.get("nombre")
    nombre = str(nombre_raw).strip() if nombre_raw not in (None, "") else None
    correo_raw = raw.get("correo")
    correo = str(correo_raw).strip() if correo_raw not in (None, "") else None

    alojamiento = normalizar_alojamiento(raw.get("alojamiento"))
    check_in = normalizar_fecha_datepicker(raw.get("check_in"))
    check_out = normalizar_fecha_datepicker(raw.get("check_out"))
    noches = calcular_noches(check_in, check_out)

    fechas = None
    if check_in and check_out:
        fechas = f"{check_in} al {check_out}" + (f" ({noches} noches)" if noches else "")
    elif check_in:
        fechas = check_in

    adultos = str(raw["adultos"]).strip() if raw.get("adultos") not in (None, "") else None
    ninos = str(raw["ninos"]).strip() if raw.get("ninos") not in (None, "") else None
    notas_raw = raw.get("notas")
    notas = str(notas_raw).strip() if notas_raw not in (None, "") else None

    personas = None
    if adultos is not None and adultos.isdigit() and (ninos is None or ninos.isdigit()):
        personas = int(adultos) + (int(ninos) if ninos is not None else 0)

    return {
        "origen": "whatsapp_flow",
        "msg_id": msg_id,
        "telefono": telefono,
        "nombre": nombre,
        "correo": correo,
        "alojamiento": alojamiento,
        "check_in": check_in,
        "check_out": check_out,
        "noches": noches,
        "fechas": fechas,
        "adultos": adultos,
        "ninos": ninos,
        "personas": personas,
        "notas": notas,
        "recibido_en": datetime.now(timezone.utc).isoformat(),
    }


# ---------------------------------------------------------------------------
# CASO 2: Detección y extracción de formulario enviado como texto estructurado
# ---------------------------------------------------------------------------
PATRON_ENCABEZADO_FORM = re.compile(
    r"(?:📋|formulario\s+enviado|solicitud\s*#?\d*)",
    re.IGNORECASE,
)

PATRON_CAMPO_LINEA = re.compile(
    r"^\s*(?:[•\-\*▪▸]\s*)?(?P<clave>nombre(?:\s+completo)?|correo(?:\s+electr[oó]nico)?|e-?mail|alojamiento|fechas?|check[\s\-_]?in|check[\s\-_]?out|adultos|ni[ñn]os|personas|notas?)\s*:\s*(?P<valor>.+?)\s*$",
    re.IGNORECASE,
)


def parsear_formulario_texto(texto: str, telefono: str, msg_id: str) -> dict | None:
    """
    Detecta si el mensaje de texto corresponde a un formulario pre-llenado y extrae:
    nombre, correo, alojamiento, fechas, adultos, ninos, personas, notas.
    Devuelve None si es un mensaje conversacional normal.
    """
    nombre: str | None = None
    correo: str | None = None
    alojamiento: str | None = None
    fechas: str | None = None
    check_in: str | None = None
    check_out: str | None = None
    noches: int | None = None
    adultos: str | None = None
    ninos: str | None = None
    personas: str | int | None = None
    notas: str | None = None
    campos_detectados = 0

    for linea in texto.splitlines():
        match = PATRON_CAMPO_LINEA.match(linea)
        if not match:
            continue

        clave = normalizar_texto_simple(match.group("clave"))
        valor = match.group("valor").strip()
        if not valor:
            continue

        campos_detectados += 1

        if clave in {"nombre", "nombre completo"}:
            nombre = valor
        elif clave in {"correo", "correo electronico", "email", "e-mail"}:
            correo = valor
        elif clave == "alojamiento":
            alojamiento = normalizar_alojamiento(valor)
        elif clave in {"fecha", "fechas"}:
            fechas = valor
            m_rango = re.search(r"(\d{4}-\d{2}-\d{2})\s+(?:al|a|-)\s+(\d{4}-\d{2}-\d{2})", valor, re.IGNORECASE)
            if m_rango:
                check_in, check_out = m_rango.group(1), m_rango.group(2)
                noches = calcular_noches(check_in, check_out)
            m_noches = re.search(r"\((\d+)\s+noches?\)", valor, re.IGNORECASE)
            if m_noches and noches is None:
                noches = int(m_noches.group(1))
        elif clave.replace("-", "").replace("_", "").replace(" ", "") == "checkin":
            check_in = normalizar_fecha_datepicker(valor)
        elif clave.replace("-", "").replace("_", "").replace(" ", "") == "checkout":
            check_out = normalizar_fecha_datepicker(valor)
        elif clave == "adultos":
            # Soporta "Adultos: 2 / Niños: 2" en la misma línea
            m_mixto = re.match(r"^([^/|]+?)\s*[/|,]\s*ni[ñn]os\s*:\s*(.+)$", valor, re.IGNORECASE)
            if m_mixto:
                adultos = m_mixto.group(1).strip()
                ninos = m_mixto.group(2).strip()
            else:
                adultos = valor
        elif clave == "ninos":
            ninos = valor
        elif clave == "personas":
            # Soporta "Personas: 6" o "Personas: 4 (Adultos: 2 / Niños: 2)"
            m_ad = re.search(r"adultos\s*:\s*([\w+]+)", valor, re.IGNORECASE)
            m_ni = re.search(r"ni[ñn]os\s*:\s*([\w+]+)", valor, re.IGNORECASE)
            if m_ad:
                adultos = m_ad.group(1).strip()
            if m_ni:
                ninos = m_ni.group(1).strip()
            m_num = re.match(r"^(\d+\+?)", valor)
            if m_num:
                val_num = m_num.group(1)
                personas = int(val_num) if val_num.isdigit() else val_num
            else:
                personas = valor
        elif clave in {"nota", "notas"}:
            notas = valor

    # Regla de detección: al menos 2 campos estructurados (o encabezado + 1 campo clave)
    tiene_encabezado = bool(PATRON_ENCABEZADO_FORM.search(texto))
    if campos_detectados < 2 and not (tiene_encabezado and campos_detectados >= 1):
        return None
    if not any([alojamiento, fechas, check_in, personas, adultos]):
        return None

    if not fechas and check_in and check_out:
        noches = noches or calcular_noches(check_in, check_out)
        fechas = f"{check_in} al {check_out}" + (f" ({noches} noches)" if noches else "")

    if personas is None and adultos is not None and adultos.isdigit() and (ninos is None or ninos.isdigit()):
        personas = int(adultos) + (int(ninos) if ninos is not None else 0)

    return {
        "origen": "texto_estructurado",
        "msg_id": msg_id,
        "telefono": telefono,
        "nombre": nombre,
        "correo": correo,
        "alojamiento": alojamiento,
        "fechas": fechas,
        "check_in": check_in,
        "check_out": check_out,
        "noches": noches,
        "adultos": adultos,
        "ninos": ninos,
        "personas": personas,
        "notas": notas,
        "recibido_en": datetime.now(timezone.utc).isoformat(),
    }


def formatear_confirmacion(solicitud: dict) -> str:
    """Construye 1 único mensaje consolidado confirmando la recepción de la solicitud."""
    saludo = (
        f"¡Gracias, *{solicitud['nombre']}*! Recibimos tu solicitud en *Los Álamos del Huilo*:\n"
        if solicitud.get("nombre")
        else "¡Gracias! Recibimos tu solicitud en *Los Álamos del Huilo*:\n"
    )
    lineas = [saludo]

    if solicitud.get("correo"):
        lineas.append(f"• *Correo:* {solicitud['correo']}")
    if solicitud.get("alojamiento"):
        lineas.append(f"• *Alojamiento:* {solicitud['alojamiento']}")
    if solicitud.get("fechas"):
        lineas.append(f"• *Fechas:* {solicitud['fechas']}")

    adultos = solicitud.get("adultos")
    ninos = solicitud.get("ninos")
    personas = solicitud.get("personas")
    if adultos is not None or ninos is not None:
        detalle_huespedes = []
        if adultos is not None:
            detalle_huespedes.append(f"{adultos} adultos")
        if ninos is not None:
            detalle_huespedes.append(f"{ninos} niños")
        lineas.append(f"• *Huéspedes:* {', '.join(detalle_huespedes)}")
    elif personas is not None:
        lineas.append(f"• *Personas:* {personas}")

    if solicitud.get("notas"):
        lineas.append(f"• *Notas:* {solicitud['notas']}")

    if solicitud.get("check_in") and solicitud.get("check_out") and solicitud.get("noches") is None:
        lineas.append("\n⚠️ Nota: revisaremos las fechas ingresadas ya que el check-out debe ser posterior al check-in.")

    lineas.append("\nNuestra encargada revisará disponibilidad y te responderá a la brevedad con la tarifa.")
    return "\n".join(lineas)


# ---------------------------------------------------------------------------
# Endpoints Webhook Meta y descarga de Excel
# ---------------------------------------------------------------------------
@app.get("/export/excel")
async def descargar_excel():
    ruta = asegurar_excel()
    return FileResponse(
        path=ruta,
        filename=ruta.name,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@app.get("/webhook")
async def verificar_webhook(request: Request):
    params = request.query_params
    if (
        params.get("hub.mode") == "subscribe"
        and params.get("hub.verify_token") == VERIFY_TOKEN
    ):
        return Response(content=params.get("hub.challenge"), media_type="text/plain")
    return Response(status_code=403)


@app.post("/webhook")
async def recibir_mensaje(request: Request):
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
    if not registrar_mensaje_idempotente(msg_id):
        print(f"[DUPLICADO IGNORADO] msg_id={msg_id}")
        return {"status": "ok"}

    # -----------------------------------------------------------------------
    # CASO 1B: Respuesta nativa de WhatsApp Flow (nfm_reply)
    # -----------------------------------------------------------------------
    if tipo_msg == "interactive":
        interactive = msg.get("interactive", {})
        if interactive.get("type") == "nfm_reply":
            response_json = interactive.get("nfm_reply", {}).get("response_json")
            solicitud = parsear_respuesta_flow(response_json, telefono=telefono, msg_id=msg_id)
            if solicitud:
                solicitudes_recibidas.append(solicitud)
                guardar_en_excel(solicitud)
                print(f"[SOLICITUD FLOW] {json.dumps(solicitud, ensure_ascii=False)}")
                await enviar_texto(telefono, formatear_confirmacion(solicitud))
            return {"status": "ok"}

        # Otros tipos interactivos no soportados
        return {"status": "ok"}

    # Ignorar tipos de mensaje no soportados (audio, imagen, sticker, etc.)
    if tipo_msg != "text":
        return {"status": "ok"}

    texto = msg.get("text", {}).get("body", "").strip()
    if not texto:
        return {"status": "ok"}

    print(f"[IN] de={telefono} msg_id={msg_id} texto={texto!r}")

    # -----------------------------------------------------------------------
    # CASO 2: Detectar formulario enviado como texto estructurado ANTES del Flow
    # -----------------------------------------------------------------------
    solicitud_texto = parsear_formulario_texto(texto, telefono=telefono, msg_id=msg_id)
    if solicitud_texto:
        solicitudes_recibidas.append(solicitud_texto)
        guardar_en_excel(solicitud_texto)
        print(f"[SOLICITUD TEXTO] {json.dumps(solicitud_texto, ensure_ascii=False)}")
        await enviar_texto(telefono, formatear_confirmacion(solicitud_texto))
        return {"status": "ok"}

    # -----------------------------------------------------------------------
    # CASO 1A: Mensaje conversacional normal -> enviar WhatsApp Flow (con cooldown)
    # -----------------------------------------------------------------------
    if not puede_enviar_flow(telefono, texto):
        print(f"[COOLDOWN ACTIVO] de={telefono} (sin reenviar Flow)")
        return {"status": "ok"}

    await enviar_flow_cotizacion(telefono)
    return {"status": "ok"}
