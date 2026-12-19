"""Persistencia y exportación de solicitudes en archivo Excel (.xlsx).

Utiliza `openpyxl` con un `threading.Lock` para escribir filas de forma segura,
aplica formato visual verde bosque en los encabezados y migra automáticamente
archivos previos cuando cambian las columnas.
"""

from datetime import datetime
import json
from pathlib import Path
import threading

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

from backend.bot import config

_excel_lock = threading.Lock()

EXCEL_COLUMNAS: list[tuple[str, int]] = [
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
    """Crea un libro `.xlsx` nuevo con hoja `Solicitudes` y encabezados estilizados."""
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
        ws.column_dimensions[celda.column_letter].width = ancho

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{ws.cell(row=1, column=len(EXCEL_COLUMNAS)).column_letter}1"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    wb.save(ruta)
    return wb


def asegurar_excel(ruta: Path | None = None) -> Path:
    """Garantiza que el archivo `.xlsx` exista (lo crea vacío con encabezados si falta).

    Args:
        ruta: Ruta alternativa opcional; si se omite usa `config.EXCEL_PATH`.

    Returns:
        `Path` al archivo Excel listo para descarga o lectura.
    """
    destino = config.EXCEL_PATH if ruta is None else ruta
    with _excel_lock:
        if not destino.exists():
            _crear_libro_excel(destino)
    return destino


def _migrar_excel_si_cambian_columnas(wb: Workbook, destino: Path) -> Workbook:
    """Migra filas existentes cuando el Excel en disco tiene un esquema de columnas antiguo."""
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
    """Agrega una solicitud como nueva fila en el `.xlsx` y devuelve su ID incremental.

    Args:
        solicitud: Diccionario normalizado (Caso 1 o Caso 2).
        ruta: Ruta alternativa opcional; por defecto `config.EXCEL_PATH`.

    Returns:
        ID incremental asignado a la fila, o `None` si ocurrió un error de E/S.
    """
    destino = config.EXCEL_PATH if ruta is None else ruta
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
