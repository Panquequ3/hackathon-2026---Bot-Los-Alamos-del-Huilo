/**
 * Google Apps Script Web App — Bot Los Álamos del Huilo (con disponibilidad)
 *
 * Crea y enlaza automáticamente 2 pestañas en tu Google Sheet:
 * 1. "Alojamientos": inventario editable de Cabañas, Hospedaje y Camping
 *    (ID_Unidad, Tipo, Nombre, Capacidad_Max, Activa).
 * 2. "Solicitudes": registro entrante desde WhatsApp con columnas de
 *    Disponibilidad, Unidad asignada y Estado.
 *
 * Lógica de disponibilidad:
 * - Considera únicamente unidades con Activa = "SI" en la hoja "Alojamientos".
 * - Una unidad queda ocupada en un rango de fechas si existe otra fila en
 *   "Solicitudes" con Estado "Confirmada" o "Reservada" cuyas fechas se solapen
 *   (check_in_A < check_out_B && check_out_A > check_in_B).
 * - Si no hay unidades libres del tipo pedido, guarda igual el registro con
 *   Estado "Sin disponibilidad" y devuelve `disponible: false` + alternativas
 *   disponibles en esas fechas para que el bot avise por WhatsApp.
 */

const SHEET_SOLICITUDES = "Solicitudes";
const SHEET_ALOJAMIENTOS = "Alojamientos";
const SHARED_SECRET = ""; // Opcional: mismo valor que GOOGLE_SHEETS_SECRET en .env / Render

const HEADERS_SOLICITUDES = [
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
  "Disponibilidad",
  "Unidad asignada",
  "Estado",
  "JSON completo",
];

const HEADERS_ALOJAMIENTOS = [
  "ID_Unidad",
  "Tipo",
  "Nombre",
  "Capacidad_Max",
  "Activa",
];

// Inventario inicial editable directo en Google Sheets
const ALOJAMIENTOS_INICIALES = [
  ["CAB-1", "Cabaña", "Cabaña Los Álamos 1", 4, "SI"],
  ["CAB-2", "Cabaña", "Cabaña Los Álamos 2", 6, "SI"],
  ["HOS-1", "Hospedaje", "Habitación Bosque 1", 2, "SI"],
  ["HOS-2", "Hospedaje", "Habitación Bosque 2", 4, "SI"],
  ["CAM-1", "Camping", "Sitio Camping 1", 6, "SI"],
  ["CAM-2", "Camping", "Sitio Camping 2", 6, "SI"],
];

const ESTADOS_QUE_BLOQUEAN = ["confirmada", "confirmado", "reservada", "reservado"];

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
    const sheetAloj = getOrCreateAlojamientos_(ss);
    const sheetSol = getOrCreateSolicitudes_(ss);

    const evaluacion = evaluarDisponibilidad_(sheetAloj, sheetSol, s);

    const nuevoId = Math.max(sheetSol.getLastRow(), 1);
    const tz = ss.getSpreadsheetTimeZone() || "America/Santiago";
    const fechaLegible = Utilities.formatDate(new Date(), tz, "yyyy-MM-dd HH:mm:ss");

    const estadoInicial = evaluacion.disponible === false
      ? "Sin disponibilidad"
      : "Pendiente";

    const disponibilidadTexto = evaluacion.disponible === true
      ? "Disponible"
      : (evaluacion.disponible === false ? "Sin disponibilidad" : "Por revisar");

    sheetSol.appendRow([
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
      disponibilidadTexto,
      evaluacion.unidad_sugerida || "",
      estadoInicial,
      JSON.stringify(s),
    ]);

    return jsonResponse_({
      ok: true,
      id: nuevoId,
      disponible: evaluacion.disponible,
      unidades_disponibles: evaluacion.unidades_disponibles,
      unidad_sugerida: evaluacion.unidad_sugerida,
      motivo: evaluacion.motivo,
      alternativas: evaluacion.alternativas,
    });
  } catch (err) {
    return jsonResponse_({ ok: false, error: String(err) });
  } finally {
    lock.releaseLock();
  }
}

function doGet() {
  return jsonResponse_({
    ok: true,
    service: "Los Alamos del Huilo - Google Sheets Disponibilidad & Reservas",
  });
}

function evaluarDisponibilidad_(sheetAloj, sheetSol, solicitud) {
  const tipoSolicitado = normalizarTexto_(solicitud.alojamiento || "");
  const checkIn = String(solicitud.check_in || "").trim();
  const checkOut = String(solicitud.check_out || "").trim();
  const personasNum = parsearNumeroPositivo_(solicitud.personas);

  if (!tipoSolicitado || !esFechaIso_(checkIn) || !esFechaIso_(checkOut) || checkOut <= checkIn) {
    return {
      disponible: null,
      unidades_disponibles: 0,
      unidad_sugerida: "",
      motivo: "Fechas o tipo de alojamiento incompletos para verificar cupo automático.",
      alternativas: [],
    };
  }

  const unidades = leerUnidadesActivas_(sheetAloj);
  const reservasActivas = leerReservasQueBloquean_(sheetSol);

  const libresTodas = unidades.filter(function (u) {
    const ocupada = reservasActivas.some(function (r) {
      if (!fechasSeSolapan_(checkIn, checkOut, r.check_in, r.check_out)) {
        return false;
      }
      if (r.unidad_asignada) {
        const uAsignada = normalizarTexto_(r.unidad_asignada);
        return (
          uAsignada === normalizarTexto_(u.id) ||
          uAsignada === normalizarTexto_(u.nombre) ||
          uAsignada.indexOf(normalizarTexto_(u.id)) !== -1
        );
      }
      return false;
    });
    return !ocupada;
  });

  const bloqueosSinUnidadPorTipo = {};
  reservasActivas.forEach(function (r) {
    if (!r.unidad_asignada && fechasSeSolapan_(checkIn, checkOut, r.check_in, r.check_out)) {
      const t = normalizarTexto_(r.tipo);
      bloqueosSinUnidadPorTipo[t] = (bloqueosSinUnidadPorTipo[t] || 0) + 1;
    }
  });

  const libresPorTipo = {};
  libresTodas.forEach(function (u) {
    const t = normalizarTexto_(u.tipo);
    if (!libresPorTipo[t]) libresPorTipo[t] = [];
    libresPorTipo[t].push(u);
  });

  Object.keys(bloqueosSinUnidadPorTipo).forEach(function (t) {
    const quitar = bloqueosSinUnidadPorTipo[t];
    if (libresPorTipo[t]) {
      libresPorTipo[t] = libresPorTipo[t].slice(quitar);
    }
  });

  const candidatasTipo = (libresPorTipo[tipoSolicitado] || []).slice();
  const candidatasCapacidad = personasNum
    ? candidatasTipo.filter(function (u) { return !u.capacidad || u.capacidad >= personasNum; })
    : candidatasTipo;

  if (candidatasCapacidad.length > 0) {
    candidatasCapacidad.sort(function (a, b) {
      return (a.capacidad || 999) - (b.capacidad || 999);
    });
    const elegida = candidatasCapacidad[0];

    return {
      disponible: true,
      unidades_disponibles: candidatasCapacidad.length,
      unidad_sugerida: elegida.id + " - " + elegida.nombre,
      motivo: "",
      alternativas: [],
    };
  }

  const alternativas = [];
  Object.keys(libresPorTipo).forEach(function (t) {
    if (t === tipoSolicitado) return;
    const opciones = personasNum
      ? libresPorTipo[t].filter(function (u) { return !u.capacidad || u.capacidad >= personasNum; })
      : libresPorTipo[t];
    if (opciones.length > 0) {
      const label = opciones[0].tipo;
      alternativas.push(label + " (" + opciones.length + " disponible" + (opciones.length > 1 ? "s" : "") + ")");
    }
  });

  let motivo = "No hay " + (solicitud.alojamiento || "unidades") + " disponible del " + checkIn + " al " + checkOut + ".";
  if (candidatasTipo.length > 0 && personasNum) {
    motivo = "Hay " + (solicitud.alojamiento || "unidades") + " libre, pero sin capacidad suficiente para " + personasNum + " personas en una sola unidad.";
  }

  return {
    disponible: false,
    unidades_disponibles: 0,
    unidad_sugerida: "",
    motivo: motivo,
    alternativas: alternativas,
  };
}

function leerUnidadesActivas_(sheetAloj) {
  const rows = sheetAloj.getDataRange().getValues();
  if (rows.length <= 1) return [];

  const unidades = [];
  for (let i = 1; i < rows.length; i++) {
    const id = String(rows[i][0] || "").trim();
    const tipo = String(rows[i][1] || "").trim();
    const nombre = String(rows[i][2] || "").trim();
    const capacidad = parsearNumeroPositivo_(rows[i][3]);
    const activa = normalizarTexto_(rows[i][4] || "si");

    if (!id || !tipo) continue;
    if (activa !== "si" && activa !== "true" && activa !== "1" && activa !== "activa") continue;

    unidades.push({
      id: id,
      tipo: tipo,
      nombre: nombre || id,
      capacidad: capacidad,
    });
  }
  return unidades;
}

function leerReservasQueBloquean_(sheetSol) {
  const rows = sheetSol.getDataRange().getValues();
  if (rows.length <= 1) return [];

  const headerMap = {};
  rows[0].forEach(function (h, idx) {
    headerMap[normalizarTexto_(h)] = idx;
  });

  const idxTipo = headerMap["alojamiento"];
  const idxIn = headerMap["check-in"];
  const idxOut = headerMap["check-out"];
  const idxUnidad = headerMap["unidad asignada"];
  const idxEstado = headerMap["estado"];

  if (idxIn === undefined || idxOut === undefined || idxEstado === undefined) {
    return [];
  }

  const reservas = [];
  for (let i = 1; i < rows.length; i++) {
    const estado = normalizarTexto_(rows[i][idxEstado] || "");
    if (ESTADOS_QUE_BLOQUEAN.indexOf(estado) === -1) continue;

    const checkIn = formatearFechaCelda_(rows[i][idxIn]);
    const checkOut = formatearFechaCelda_(rows[i][idxOut]);
    if (!esFechaIso_(checkIn) || !esFechaIso_(checkOut)) continue;

    reservas.push({
      tipo: idxTipo !== undefined ? String(rows[i][idxTipo] || "").trim() : "",
      check_in: checkIn,
      check_out: checkOut,
      unidad_asignada: idxUnidad !== undefined ? String(rows[i][idxUnidad] || "").trim() : "",
    });
  }
  return reservas;
}

function fechasSeSolapan_(inA, outA, inB, outB) {
  return inA < outB && outA > inB;
}

function esFechaIso_(valor) {
  return /^\d{4}-\d{2}-\d{2}$/.test(valor);
}

function formatearFechaCelda_(valor) {
  if (!valor) return "";
  if (valor instanceof Date) {
    return Utilities.formatDate(valor, "UTC", "yyyy-MM-dd");
  }
  return String(valor).trim().slice(0, 10);
}

function parsearNumeroPositivo_(valor) {
  const n = Number(valor);
  return (!isNaN(n) && n > 0) ? n : null;
}

function normalizarTexto_(valor) {
  return String(valor || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .trim();
}

function getOrCreateAlojamientos_(ss) {
  let sheet = ss.getSheetByName(SHEET_ALOJAMIENTOS);
  if (!sheet) {
    sheet = ss.insertSheet(SHEET_ALOJAMIENTOS);
  }
  if (sheet.getLastRow() === 0) {
    sheet.appendRow(HEADERS_ALOJAMIENTOS);
    estilizarEncabezado_(sheet, HEADERS_ALOJAMIENTOS.length);
    ALOJAMIENTOS_INICIALES.forEach(function (fila) {
      sheet.appendRow(fila);
    });
  }
  return sheet;
}

function getOrCreateSolicitudes_(ss) {
  let sheet = ss.getSheetByName(SHEET_SOLICITUDES);
  if (!sheet) {
    sheet = ss.insertSheet(SHEET_SOLICITUDES);
  }
  if (sheet.getLastRow() === 0) {
    sheet.appendRow(HEADERS_SOLICITUDES);
    estilizarEncabezado_(sheet, HEADERS_SOLICITUDES.length);
    return sheet;
  }

  const headersActuales = sheet.getRange(1, 1, 1, sheet.getLastColumn()).getValues()[0];
  const tieneDisp = headersActuales.some(function (h) {
    return normalizarTexto_(h) === "disponibilidad";
  });
  if (!tieneDisp) {
    const idxEstado = headersActuales.findIndex(function (h) {
      return normalizarTexto_(h) === "estado";
    });
    const colInsertar = idxEstado !== -1 ? idxEstado + 1 : sheet.getLastColumn() + 1;
    sheet.insertColumnsBefore(colInsertar, 2);
    sheet.getRange(1, colInsertar).setValue("Disponibilidad");
    sheet.getRange(1, colInsertar + 1).setValue("Unidad asignada");
    estilizarEncabezado_(sheet, sheet.getLastColumn());
  }
  return sheet;
}

function estilizarEncabezado_(sheet, numCols) {
  const headerRange = sheet.getRange(1, 1, 1, numCols);
  headerRange
    .setBackground("#1B4332")
    .setFontColor("#FFFFFF")
    .setFontWeight("bold")
    .setHorizontalAlignment("center");
  sheet.setFrozenRows(1);
}

function jsonResponse_(obj) {
  return ContentService
    .createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}
