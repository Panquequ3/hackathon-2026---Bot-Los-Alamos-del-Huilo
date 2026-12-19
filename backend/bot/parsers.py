"""Funciones puras de normalización, parseo (Caso 1 y Caso 2) y formateo.

No realiza llamadas HTTP ni escrituras en disco, lo que permite probar y
reutilizar cada transformación de manera independiente.
"""

from datetime import datetime, timezone
import json
import re
import unicodedata

from backend.bot import config

# Patrones para detectar y extraer formularios enviados como texto (Caso 2)
PATRON_ENCABEZADO_FORM = re.compile(
    r"(?:📋|formulario\s+enviado|solicitud\s*#?\d*)",
    re.IGNORECASE,
)

PATRON_CAMPO_LINEA = re.compile(
    r"^\s*(?:[•\-\*▪▸]\s*)?(?P<clave>nombre(?:\s+completo)?|correo(?:\s+electr[oó]nico)?|e-?mail|alojamiento|fechas?|check[\s\-_]?in|check[\s\-_]?out|adultos|ni[ñn]os|personas|notas?)\s*:\s*(?P<valor>.+?)\s*$",
    re.IGNORECASE,
)


def normalizar_texto_simple(texto: str) -> str:
    """Convierte texto a minúsculas ASCII sin tildes ni espacios extremos."""
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    return sin_tildes.lower().strip()


def normalizar_alojamiento(valor: str | None) -> str | None:
    """Normaliza variantes de alojamiento a `Cabaña`, `Hospedaje` o `Camping`.

    Args:
        valor: Valor crudo recibido desde Flow (`cabana`) o texto libre (`Cabaña`).

    Returns:
        Nombre canónico o el texto limpio original si no coincide con el mapa.
    """
    if not valor:
        return None
    limpio = valor.strip()
    if not limpio:
        return None
    clave = normalizar_texto_simple(limpio)
    return config.ALOJAMIENTOS_CANONICOS.get(clave, limpio)


def normalizar_fecha_datepicker(valor: object) -> str | None:
    """Convierte fechas de `DatePicker` (YYYY-MM-DD, ISO o timestamp ms/s) a `YYYY-MM-DD`.

    Args:
        valor: Cadena `YYYY-MM-DD`, ISO-8601 o timestamp numérico en ms o s.

    Returns:
        Fecha en formato `YYYY-MM-DD`, o `None` si el valor está vacío.
    """
    if valor is None:
        return None

    if isinstance(valor, (int, float)):
        ts = float(valor)
        if abs(ts) > 1e11:  # milisegundos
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

    match_iso = re.match(r"^(\d{4}-\d{2}-\d{2})T", texto)
    if match_iso:
        return match_iso.group(1)

    return texto


def calcular_noches(check_in: str | None, check_out: str | None) -> int | None:
    """Calcula la cantidad de noches entre dos fechas `YYYY-MM-DD`.

    Returns:
        Número entero positivo de noches, o `None` si las fechas son inválidas
        o `check_out <= check_in`.
    """
    if not check_in or not check_out:
        return None
    try:
        f_in = datetime.strptime(check_in, "%Y-%m-%d").date()
        f_out = datetime.strptime(check_out, "%Y-%m-%d").date()
    except ValueError:
        return None
    diff = (f_out - f_in).days
    return diff if diff > 0 else None


def parsear_respuesta_flow(response_json_raw: str | dict, telefono: str, msg_id: str) -> dict | None:
    """Parsea el `response_json` de una respuesta `nfm_reply` de WhatsApp Flow (Caso 1).

    Args:
        response_json_raw: Cadena JSON o dict entregado por Meta en `nfm_reply`.
        telefono: Número del remitente.
        msg_id: ID del mensaje de WhatsApp.

    Returns:
        Diccionario estructurado con los datos normalizados, o `None` si el JSON es inválido.
    """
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


def parsear_formulario_texto(texto: str, telefono: str, msg_id: str) -> dict | None:
    """Detecta y extrae un formulario enviado como texto estructurado (Caso 2).

    Reconoce encabezados como `📋 Formulario enviado` / `Solicitud #N` y campos
    con viñetas (`•`, `-`, `*`) o sin viñeta: `Nombre`, `Correo`/`Email`,
    `Alojamiento`, `Fechas`, `Check-in`, `Check-out`, `Adultos`, `Niños`,
    `Personas` y `Notas`.

    Args:
        texto: Cuerpo completo del mensaje de texto recibido.
        telefono: Número del remitente.
        msg_id: ID del mensaje de WhatsApp.

    Returns:
        Diccionario estructurado si el texto corresponde a un formulario,
        o `None` si es un mensaje conversacional normal.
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
            m_mixto = re.match(r"^([^/|]+?)\s*[/|,]\s*ni[ñn]os\s*:\s*(.+)$", valor, re.IGNORECASE)
            if m_mixto:
                adultos = m_mixto.group(1).strip()
                ninos = m_mixto.group(2).strip()
            else:
                adultos = valor
        elif clave == "ninos":
            ninos = valor
        elif clave == "personas":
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
            # Soporta formato combinado del frontend React:
            # "con mascota | Nombre: José Pérez | Correo: a@b.cl | Adultos: 4 | Niños: 2"
            partes_libres: list[str] = []
            for segmento in [seg.strip() for seg in valor.split("|") if seg.strip()]:
                m_seg = re.match(
                    r"^(nombre(?:\s+completo)?|correo(?:\s+electr[oó]nico)?|e-?mail|adultos|ni[ñn]os)\s*:\s*(.+)$",
                    segmento,
                    re.IGNORECASE,
                )
                if m_seg:
                    sub_clave = normalizar_texto_simple(m_seg.group(1))
                    sub_val = m_seg.group(2).strip()
                    if sub_clave in {"nombre", "nombre completo"} and not nombre:
                        nombre = sub_val
                    elif sub_clave in {"correo", "correo electronico", "email", "e-mail"} and not correo:
                        correo = sub_val
                    elif sub_clave == "adultos" and adultos is None:
                        adultos = sub_val
                    elif sub_clave == "ninos" and ninos is None:
                        ninos = sub_val
                else:
                    if normalizar_texto_simple(segmento) != "sin notas":
                        partes_libres.append(segmento)
            notas = " | ".join(partes_libres) if partes_libres else None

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


def construir_solicitud_web(
    *,
    telefono: str,
    session_token: str,
    nombre: str,
    alojamiento: str,
    check_in: str,
    check_out: str,
    adultos: int | str,
    ninos: int | str = 0,
    correo: str | None = None,
    notas: str | None = None,
) -> dict:
    """Construye el diccionario normalizado para una reserva recibida vía `POST /api/reserva` (Camino B)."""
    aloj_norm = normalizar_alojamiento(alojamiento) or alojamiento.strip()
    check_in_norm = normalizar_fecha_datepicker(check_in)
    check_out_norm = normalizar_fecha_datepicker(check_out)
    noches = calcular_noches(check_in_norm, check_out_norm)

    fechas = None
    if check_in_norm and check_out_norm:
        fechas = f"{check_in_norm} al {check_out_norm}" + (
            f" ({noches} {'noche' if noches == 1 else 'noches'})" if noches else ""
        )

    adultos_str = str(adultos).strip()
    ninos_str = str(ninos).strip()
    personas: int | None = None
    if adultos_str.isdigit() and ninos_str.isdigit():
        personas = int(adultos_str) + int(ninos_str)

    correo_limpio = correo.strip() if correo and correo.strip() else None
    notas_limpias = notas.strip() if notas and notas.strip() else None

    return {
        "origen": "cta_url_web",
        "msg_id": session_token,
        "telefono": telefono,
        "nombre": nombre.strip(),
        "correo": correo_limpio,
        "alojamiento": aloj_norm,
        "check_in": check_in_norm,
        "check_out": check_out_norm,
        "noches": noches,
        "fechas": fechas,
        "adultos": adultos_str,
        "ninos": ninos_str,
        "personas": personas,
        "notas": notas_limpias,
        "recibido_en": datetime.now(timezone.utc).isoformat(),
    }


def formatear_confirmacion(solicitud: dict, disponibilidad: dict | None = None) -> str:
    """Construye 1 único mensaje consolidado confirmando la solicitud y su disponibilidad.

    Args:
        solicitud: Diccionario generado por `parsear_respuesta_flow` o `parsear_formulario_texto`.
        disponibilidad: Respuesta opcional de Google Sheets Apps Script con
            `id`, `disponible` (`True`/`False`/`None`), `unidad_sugerida`,
            `motivo` y `alternativas`.

    Returns:
        Texto formateado en Markdown de WhatsApp listo para enviar en una burbuja.
    """
    nombre = solicitud.get("nombre")
    alojamiento = solicitud.get("alojamiento") or "alojamiento"
    disp_flag = disponibilidad.get("disponible") if isinstance(disponibilidad, dict) else None
    sol_id = disponibilidad.get("id") if isinstance(disponibilidad, dict) else None
    ref_id = f" (#{sol_id})" if sol_id else ""

    if disp_flag is False:
        saludo = (
            f"¡Hola, *{nombre}*! Revisamos disponibilidad en *Los Álamos del Huilo*{ref_id}:\n"
            if nombre
            else f"¡Hola! Revisamos disponibilidad en *Los Álamos del Huilo*{ref_id}:\n"
        )
        motivo = disponibilidad.get("motivo") or f"Lamentablemente no tenemos *{alojamiento}* disponible para esas fechas."
        lineas = [saludo, f"❌ {motivo}"]

        alternativas = disponibilidad.get("alternativas") or []
        if alternativas:
            lineas.append(f"\n✅ *Alternativas disponibles en esas fechas:* {', '.join(alternativas)}")

        lineas.append(
            "\nSi deseas, puedes escribirnos *otras fechas* o responder *cotizar* para consultar otra opción. "
            "De todas formas dejamos registrada tu solicitud para que nuestra encargada pueda ayudarte."
        )
        return "\n".join(lineas)

    saludo = (
        f"¡Gracias, *{nombre}*! Recibimos tu solicitud{ref_id} en *Los Álamos del Huilo*:\n"
        if nombre
        else f"¡Gracias! Recibimos tu solicitud{ref_id} en *Los Álamos del Huilo*:\n"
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
        lineas.append(
            "\n⚠️ Nota: revisaremos las fechas ingresadas ya que el check-out debe ser posterior al check-in."
        )

    if disp_flag is True:
        unidad = disponibilidad.get("unidad_sugerida")
        detalle_disp = "✅ *¡Buenas noticias!* Tenemos disponibilidad para tus fechas"
        if unidad:
            detalle_disp += f" ({unidad})"
        detalle_disp += "."
        lineas.append(f"\n{detalle_disp}")
        lineas.append("Nuestra encargada se pondrá en contacto a la brevedad para confirmar tu reserva.")
    else:
        lineas.append("\nNuestra encargada revisará disponibilidad y te responderá a la brevedad.")

    return "\n".join(lineas)
