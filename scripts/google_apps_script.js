/**
 * Google Apps Script Web App — Bot Los Álamos del Huilo
 *
 * Cómo instalar (5 minutos):
 * 1. Abre tu Google Sheet y ve a: Extensiones -> Apps Script.
 * 2. Borra el contenido inicial, pega este archivo completo y guarda (Ctrl/Cmd + S).
 * 3. (Opcional) Pon un valor en SHARED_SECRET y usa el mismo en GOOGLE_SHEETS_SECRET (.env / Render).
 * 4. Haz clic en: Implementar -> Nueva implementación -> Tipo: Aplicación web.
 *    - Ejecutar como: Yo
 *    - Quién tiene acceso: Cualquier persona
 * 5. Autoriza los permisos y copia la "URL de la aplicación web" (termina en /exec)
 *    en tu variable GOOGLE_SHEETS_WEBHOOK_URL.
 */

const SHEET_NAME = "Solicitudes";
const SHARED_SECRET = ""; // Opcional: mismo valor que GOOGLE_SHEETS_SECRET en .env / Render

const HEADERS = [
  "ID",
  "Fecha recepción",
  "Origen",
  "Teléfono",
  "Nombre",
  "Correo",
  "Alojamiento",
  "Check-in",
  "Check-out",
  "Noches",
  "Fechas (texto)",
  "Adultos",
  "Niños",
  "Personas",
  "Notas",
  "Estado",
  "JSON completo",
];

function doPost(e) {
  const lock = LockService.getScriptLock();
  lock.waitLock(10000);

  try {
    const raw = (e && e.postData && e.postData.contents) ? e.postData.contents : "{}";
    const body = JSON.parse(raw);

    if (SHARED_SECRET && body.secret !== SHARED_SECRET) {
      return jsonResponse_({ ok: false, error: "unauthorized" });
    }

    const s = body.solicitud || body;
    const ss = SpreadsheetApp.getActiveSpreadsheet();
    const sheet = getOrCreateSheet_(ss);

    const nuevoId = Math.max(sheet.getLastRow(), 1); // fila 1 es encabezado -> primera solicitud = 1
    const tz = ss.getSpreadsheetTimeZone() || "America/Santiago";
    const fechaLegible = Utilities.formatDate(new Date(), tz, "yyyy-MM-dd HH:mm:ss");

    sheet.appendRow([
      nuevoId,
      fechaLegible,
      s.origen || "",
      s.telefono || "",
      s.nombre || "",
      s.correo || "",
      s.alojamiento || "",
      s.check_in || "",
      s.check_out || "",
      s.noches !== undefined && s.noches !== null ? s.noches : "",
      s.fechas || "",
      s.adultos !== undefined && s.adultos !== null ? s.adultos : "",
      s.ninos !== undefined && s.ninos !== null ? s.ninos : "",
      s.personas !== undefined && s.personas !== null ? s.personas : "",
      s.notas || "",
      "Recibida",
      JSON.stringify(s),
    ]);

    return jsonResponse_({ ok: true, id: nuevoId });
  } catch (err) {
    return jsonResponse_({ ok: false, error: String(err) });
  } finally {
    lock.releaseLock();
  }
}

function doGet() {
  return jsonResponse_({ ok: true, service: "Los Alamos del Huilo - Google Sheets Webhook" });
}

function getOrCreateSheet_(ss) {
  let sheet = ss.getSheetByName(SHEET_NAME);
  if (!sheet) {
    sheet = ss.insertSheet(SHEET_NAME);
  }
  if (sheet.getLastRow() === 0) {
    sheet.appendRow(HEADERS);
    const headerRange = sheet.getRange(1, 1, 1, HEADERS.length);
    headerRange
      .setBackground("#1B4332")
      .setFontColor("#FFFFFF")
      .setFontWeight("bold")
      .setHorizontalAlignment("center");
    sheet.setFrozenRows(1);
  }
  return sheet;
}

function jsonResponse_(obj) {
  return ContentService
    .createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}
