const dia = 86400000
const fecha = new Intl.DateTimeFormat('sv-SE', { timeZone: 'America/Santiago' })
export const hoy = () => fecha.format(new Date())
export const siguiente = entrada => new Date(Date.parse(entrada) + dia).toISOString().slice(0, 10)

export function noches(entrada, salida) {
  const dias = (Date.parse(salida) - Date.parse(entrada)) / dia
  return Number.isInteger(dias) && dias > 0 ? dias : 0
}

export function enlaceReserva({ entrada, salida, personas, notas = '', tipo = 'cabanas' }) {
  const total = noches(entrada, salida)
  if (!Object.hasOwn(tipos, tipo) || !total || entrada < hoy() || !Number.isInteger(personas) || personas < 1 || personas > tipos[tipo].max) {
    throw new RangeError('Revisa las fechas y el número de personas.')
  }
  const mensaje = [
    '📋 Formulario enviado',
    '    • Alojamiento: ' + tipos[tipo].nombre,
    '    • Fechas: ' + entrada + ' al ' + salida + ' (' + total + (total === 1 ? ' noche)' : ' noches)'),
    '    • Personas: ' + personas,
    '    • Notas: ' + (notas.trim().replace(/[\r\n]+/g, ' ') || 'Sin notas')
  ].join('\n')
  return 'https://wa.me/15556411336?text=' + encodeURIComponent(mensaje)
}

export const tipos = {
  cabanas: { nombre: 'Cabaña', icono: '🏡', max: 13 },
  hostal: { nombre: 'Hospedaje', icono: '🛏️', max: 13 },
  camping: { nombre: 'Camping', icono: '⛺', max: 8 }
}

export function consulta({ tipo, entrada, salida, adultos, menores, nombre, correo = '', notas = '' }) {
  if (!nombre.trim()) throw new Error('Escribe tu nombre completo.')
  if (!Number.isInteger(adultos) || adultos < 1 || !Number.isInteger(menores) || menores < 0) {
    throw new Error('Revisa la cantidad de huéspedes.')
  }
  const detalles = [
    notas.trim(),
    'Nombre: ' + nombre.trim(),
    correo.trim() && 'Correo: ' + correo.trim(),
    'Adultos: ' + adultos,
    'Niños: ' + menores
  ].filter(Boolean).join(' | ')
  return enlaceReserva({ tipo, entrada, salida, personas: adultos + menores, notas: detalles })
}

export const DEFAULT_API_BASE_URL = 'https://hackathon-2026-los-alamos-del-huilo.onrender.com'

export function resolverApiBaseUrl(envApiUrl = '') {
  const configurada = String(envApiUrl || '').trim()
  if (configurada) return configurada.replace(/\/$/, '')
  if (
    typeof window !== 'undefined' &&
    ['localhost', '127.0.0.1'].includes(window.location.hostname) &&
    window.location.port === '8000'
  ) {
    return ''
  }
  return DEFAULT_API_BASE_URL
}

export async function enviarReservaDirecta({
  sessionToken,
  tipo,
  entrada,
  salida,
  adultos,
  menores,
  nombre,
  correo = '',
  notas = '',
  apiBaseUrl = DEFAULT_API_BASE_URL
}) {
  if (!nombre.trim()) throw new Error('Escribe tu nombre completo.')
  const total = noches(entrada, salida)
  if (!Object.hasOwn(tipos, tipo) || !total || entrada < hoy()) {
    throw new RangeError('Revisa las fechas seleccionadas.')
  }
  if (!Number.isInteger(adultos) || adultos < 1 || !Number.isInteger(menores) || menores < 0) {
    throw new Error('Revisa la cantidad de huéspedes.')
  }
  const base = String(apiBaseUrl || '').trim().replace(/\/$/, '')
  const resp = await fetch(`${base}/api/reserva`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      session_token: sessionToken,
      nombre: nombre.trim(),
      correo: correo.trim() || null,
      alojamiento: tipos[tipo].nombre,
      check_in: entrada,
      check_out: salida,
      adultos,
      ninos: menores,
      notas: notas.trim() || null
    })
  })
  const data = await resp.json().catch(() => ({}))
  if (!resp.ok) {
    const err = new Error(data.detail || 'No se pudo enviar la solicitud al servidor.')
    err.status = resp.status
    throw err
  }
  return data
}
