import { useEffect, useRef, useState } from "react"

const origen = '-39.8515912,-71.9305132'

const panoramas = [
  {
    foto: "museo_neltume_2",
    nombre: 'Museo de Neltume',
    destino: 'Centro Cultural Museo y Memoria de Neltume',
    tipo: 'Historia local',
    texto: 'Descubre cómo la vida en torno a los aserraderos marcó la historia de las familias del pueblo.'
  },
  {
    foto: "portal_huilo_huilo",
    nombre: 'Portal Huilo Huilo',
    destino: 'Portal Huilo Huilo, Neltume',
    tipo: 'Bosque y cascada',
    texto: 'Desde el portal, sigue el sendero al salto Huilo Huilo. Calcula una hora para la caminata de dificultad baja.'
  },
  {
    foto: "puerto_fuy",
    nombre: 'Puerto Fuy',
    destino: 'Embarcadero Puerto Fuy',
    tipo: 'Lago Pirihueico · A 5 km de Neltume',
    texto: 'Sigue el Camino Internacional hacia Puerto Fuy y pasea junto al lago para ver los transbordadores.'
  },
  {
    foto: "playa_coshuenco",
    nombre: 'Playa Choshuenco',
    destino: 'Playa Choshuenco',
    tipo: 'Lago Panguipulli · A 15 km de Neltume',
    texto: 'Toma el camino hacia Choshuenco y recorre la playa hasta los restos del antiguo vapor Enco.'
  }
]

export default function Neltume() {
  const [activo, mostrarFoto] = useState(0)
  const [destino, seleccionar] = useState(0)
  const [reducido, ajustarMovimiento] = useState(false)
  const [leyendo, enfocarRuta] = useState(false)
  const pausa = reducido || leyendo
  const [visible, mostrar] = useState(false)
  const seccion = useRef(null)
  const controles = useRef(null)
  const inicio = useRef(null)

  useEffect(() => {
    const movimiento = matchMedia('(prefers-reduced-motion: reduce)')
    const ajustar = () => ajustarMovimiento(movimiento.matches)
    ajustar()
    movimiento.addEventListener('change', ajustar)
    const observer = new IntersectionObserver(([entry]) => mostrar(entry.isIntersecting), { threshold: 0.2 })
    observer.observe(seccion.current)
    return () => {
      observer.disconnect()
      movimiento.removeEventListener('change', ajustar)
    }
  }, [])

  useEffect(() => {
    if (destino === activo) return
    let cancelado = false
    const foto = seccion.current.querySelectorAll('.vistas img')[destino]
    foto.loading = 'eager'
    foto.decode().then(() => {
      if (!cancelado) mostrarFoto(destino)
    }).catch(() => {
      if (!cancelado) seleccionar(activo)
    })
    return () => { cancelado = true }
  }, [activo, destino])

  useEffect(() => {
    if (pausa || !visible || destino !== activo) return
    const timer = setTimeout(() => seleccionar((activo + 1) % panoramas.length), 9000)
    return () => clearTimeout(timer)
  }, [activo, destino, pausa, visible])

  function ir(i) {
    seleccionar((i + panoramas.length) % panoramas.length)
  }

  function deslizar(event) {
    if (!inicio.current) return
    const dx = event.changedTouches[0].clientX - inicio.current.clientX
    const dy = event.changedTouches[0].clientY - inicio.current.clientY
    inicio.current = null
    if (Math.abs(dx) > Math.max(50, Math.abs(dy))) ir(destino + (dx < 0 ? 1 : -1))
  }

  const imagenes = panoramas.map(({ foto }, i) =>
    <img key={foto} className={activo === i ? 'actual' : ''}
      src={'/assets/' + foto + '.webp'} loading="lazy" alt="" />)

  return <section id="neltume" className="paisaje" ref={seccion} aria-labelledby="titulo-neltume"
    aria-roledescription="carrusel" onTouchEnd={deslizar}
    onTouchStart={e => { inicio.current = e.touches.length === 1 ? e.touches[0] : null }}
    onKeyDown={e => {
      if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
        e.preventDefault()
        ir(destino + (e.key === 'ArrowLeft' ? -1 : 1))
        controles.current.focus({ preventScroll: true })
      }
    }}>
    <div className="fondo-neltume" aria-hidden="true">{imagenes}</div>
    <h2 id="titulo-neltume">conoce Neltume</h2>
    <div className="visor-neltume">
      <button aria-label="Panorama anterior" onClick={() => ir(destino - 1)} />
      <div className="vistas" aria-hidden="true">
        <div className="interior-marco">
          {imagenes}
        </div>
      </div>
      <button aria-label="Panorama siguiente" onClick={() => ir(destino + 1)} />
    </div>
    <div className="controles" ref={controles} tabIndex={-1}>
      {panoramas.map(({ nombre }, i) => <button key={nombre} aria-label={'Ver ' + nombre}
        aria-current={activo === i} onClick={() => ir(i)} />)}
    </div>
    <div className="panoramas" aria-live={pausa ? 'polite' : 'off'}>
      {panoramas.map(({ nombre, tipo, texto, destino }, i) => {
        const ruta = new URLSearchParams({ api: '1', origin: origen, destination: destino + ', Panguipulli, Chile' })
        return <div className="panorama" key={nombre} aria-hidden={i !== activo}>
          <small>{tipo}</small>
          <h3>{nombre}</h3>
          <p>{texto}</p>
          <a className="cta" tabIndex={i === activo ? 0 : -1} onFocus={() => enfocarRuta(true)} onBlur={() => enfocarRuta(false)}
            aria-label={'Cómo llegar a ' + nombre + ' en Google Maps desde Los Álamos'}
            href={'https://www.google.com/maps/dir/?' + ruta} target="_blank" rel="noopener noreferrer">
            Cómo llegar desde Los Álamos ↗
          </a>
        </div>
      })}
    </div>
    <a href="https://sietelagos.cl/localidades-y-atractivos/neltume/">Explorar más panoramas en Sietelagos ↗</a>
  </section>
}
