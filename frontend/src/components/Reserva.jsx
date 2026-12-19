import { useEffect, useState } from 'react'
import { consulta, enviarReservaDirecta, hoy, noches, resolverApiBaseUrl, siguiente, tipos } from '../reserva'
import './Reserva.css'

const iconos = {
  cabanas: "M2 13 16 2l14 11M6 11v16h20V11M13 27V16h6v11M22 7V3h4v7M6 15h4m-4 4h4m12-4h4m-4 4h4",
  hostal: "M3 27V6m0 17h26v4M3 18h26v5M6 15v-4h6v4zM15 18V9h9q5 0 5 5v4",
  camping: "M3 27 19 3m10 24L13 3M2 27h28M11 27l5-10 5 10"
}

function Contador({ label, valor, cambiar, min, max }) {
  return <div role="group" aria-label={label}>
    <span className="campo">{label}{min === 1 && <b>*</b>}</span>
    <div className="contador">
      <button type="button" aria-label={'Restar ' + label} disabled={valor <= min} onClick={() => cambiar(valor - 1)}>−</button>
      <output aria-label={label}>{valor}</output>
      <button type="button" aria-label={'Sumar ' + label} disabled={valor >= max} onClick={() => cambiar(valor + 1)}>+</button>
    </div>
  </div>
}

export default function Reserva({ tipo, elegir }) {
  const [entrada, setEntrada] = useState('')
  const [salida, setSalida] = useState('')
  const [adultos, setAdultos] = useState(2)
  const [menores, setMenores] = useState(0)
  const [aviso, setAviso] = useState('')
  const [today, setToday] = useState('')
  const [sessionToken, setSessionToken] = useState('')
  const [enviando, setEnviando] = useState(false)
  useEffect(() => {
    setToday(hoy())
    const token = new URLSearchParams(window.location.search).get('t')?.trim() || ''
    if (!token) return
    setSessionToken(token)

    let cancelado = false
    const cancelar = () => { cancelado = true }
    const eventosUsuario = ['wheel', 'touchstart', 'pointerdown', 'keydown']
    for (const evt of eventosUsuario) {
      window.addEventListener(evt, cancelar, { once: true, passive: true })
    }

    const irAlFormulario = () => {
      if (cancelado) return
      const seccion = document.getElementById('contacto')
      if (!seccion) return
      const altoHeader = document.querySelector('header')?.offsetHeight || 0
      const top = Math.max(0, seccion.getBoundingClientRect().top + window.scrollY - altoHeader)
      try {
        window.scrollTo({ top, behavior: 'instant' })
      } catch {
        window.scrollTo(0, top)
      }
    }

    if (window.location.hash !== '#contacto') {
      window.history.replaceState(null, '', window.location.pathname + window.location.search + '#contacto')
    }

    irAlFormulario()
    const raf = requestAnimationFrame(irAlFormulario)
    const t1 = setTimeout(irAlFormulario, 250)
    const t2 = setTimeout(irAlFormulario, 800)
    if (document.readyState !== 'complete') {
      window.addEventListener('load', irAlFormulario, { once: true })
    }

    return () => {
      cancelado = true
      cancelAnimationFrame(raf)
      clearTimeout(t1)
      clearTimeout(t2)
      window.removeEventListener('load', irAlFormulario)
      for (const evt of eventosUsuario) {
        window.removeEventListener(evt, cancelar)
      }
    }
  }, [])
  useEffect(() => { setAviso('') }, [tipo, adultos, menores])
  const total = noches(entrada, salida)
  const max = tipos[tipo].max
  const exceso = adultos + menores > max

  async function abrir(event) {
    event.preventDefault()
    const datos = Object.fromEntries(new FormData(event.currentTarget))
    const payload = { ...datos, entrada, salida, tipo, adultos, menores }

    // Camino B: viene desde botón cta_url de WhatsApp con ?t=tk_... -> POST /api/reserva
    if (sessionToken) {
      setEnviando(true)
      try {
        const apiBaseUrl = resolverApiBaseUrl(import.meta.env.VITE_API_URL)
        const res = await enviarReservaDirecta({ ...payload, sessionToken, apiBaseUrl })
        setSessionToken('')
        const ref = res.solicitud_id ? ` #${res.solicitud_id}` : ''
        if (res.disponible === false) {
          setAviso(`Revisamos disponibilidad${ref}: ${res.motivo || 'Sin cupo en esas fechas'}. Te enviamos los detalles a tu WhatsApp.`)
        } else if (res.whatsapp_enviado === false) {
          setAviso(`¡Listo! Registramos tu solicitud${ref}. Nuestra encargada te responderá a la brevedad por WhatsApp.`)
        } else {
          setAviso(`¡Listo! Solicitud${ref} enviada. Ya te mandamos la confirmación automática a tu WhatsApp.`)
        }
        return
      } catch (error) {
        if (error.status === 409 || error.status === 422 || (!error.status && error instanceof RangeError)) {
          setAviso(error.message)
          return
        }
        // Si el token venció (404) o no hubo conexión con el backend, cae a Camino A (wa.me)
      } finally {
        setEnviando(false)
      }
    }

    // Camino A: visita directa desde la web (Google/Instagram) -> wa.me pre-llenado
    try {
      const url = consulta(payload)
      const ventana = window.open(url, '_blank', 'noopener,noreferrer')
      if (!ventana) window.location.href = url
      setAviso('Pulsa Enviar en WhatsApp y espera la respuesta de la encargada. Si el chat no se abrió, permite las ventanas emergentes.')
    } catch (error) {
      setAviso(error.message)
    }
  }

  return <form className="reserva" onSubmit={abrir} onChange={() => setAviso('')} aria-labelledby="consulta">
    <div className="intro-reserva">
      <span>Neltume · Región de Los Ríos</span>
      <h2 id="consulta">Consulta tu estadía</h2>
      <p>Cuéntanos cuándo vienes y cuántos son. Te confirmaremos la disponibilidad por WhatsApp.</p>
    </div>
    <div className="campos">
      <fieldset>
        <legend>Tipo de alojamiento <b>*</b></legend>
        <div className="tipos">
          {Object.entries(tipos).map(([id, item]) => <label key={id}>
            <input type="radio" name="tipo" value={id} checked={tipo === id} required onChange={() => elegir(id)} />
            <span><svg aria-hidden="true" viewBox="0 0 32 32" width="32" height="32" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d={iconos[id]} /></svg>{item.nombre}</span>
          </label>)}
        </div>
      </fieldset>
      <label><span className="campo">Nombre completo <b>*</b></span>
        <input name="nombre" autoComplete="name" maxLength={100} placeholder="Ej: Camila Rojas" required />
      </label>
      <label><span className="campo">Correo <small>(opcional)</small></span>
        <input type="email" name="correo" autoComplete="email" maxLength={150} placeholder="tu@correo.cl" />
      </label>
      <label><span className="campo">Llegada <b>*</b></span>
        <input type="date" required min={today} value={entrada} onChange={e => {
          setEntrada(e.target.value)
          if (salida <= e.target.value) setSalida('')
        }} />
      </label>
      <label><span className="campo">Salida <b>*</b></span>
        <input type="date" required min={entrada || today ? siguiente(entrada || today) : undefined}
          value={salida} onChange={e => setSalida(e.target.value)} />
      </label>
      {total > 0 && <output className="ancho">{total === 1 ? '1 noche' : total + ' noches'}</output>}
      <Contador label="Adultos" valor={adultos} cambiar={setAdultos} min={1} max={max - menores} />
      <Contador label="Niños" valor={menores} cambiar={setMenores} min={0} max={max - adultos} />
      {exceso && <p className="ancho" role="alert">El máximo es de {max} personas por sitio. Ajusta el grupo o consulta por teléfono.</p>}
      <label className="ancho"><span className="campo">Notas adicionales <small>(opcional)</small></span>
        <textarea name="notas" maxLength={400} rows={3} placeholder="Ej: viajo con mascota, necesito electricidad o tinaja..." />
      </label>
      <button className="enviar ancho" type="submit" disabled={exceso || enviando}>
        <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
          <path d="M3.5 17.2a10 10 0 1 1 3.4 3.4L2 22Z" />
          <path fill="currentColor" stroke="none" d="M8 6.5c-4 2.6 2.7 11.4 7.5 10.8 1.4-.2 2.3-1.8 2-2.6l-3-1.5-1.4 1.4a9 9 0 0 1-3.9-4L10.5 9 9.3 6.5Z" />
        </svg>
        {enviando ? 'Enviando...' : (sessionToken ? 'Enviar solicitud' : 'Consultar por WhatsApp')}
      </button>
      <p className="ancho" role="status">{aviso || (sessionToken ? 'Recibirás la confirmación automática directo en tu chat de WhatsApp.' : 'Revisa y envía tu consulta en el chat de WhatsApp.')}</p>
    </div>
  </form>
}
