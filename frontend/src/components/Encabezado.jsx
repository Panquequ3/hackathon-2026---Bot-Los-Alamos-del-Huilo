import { useEffect, useRef, useState } from 'react'

const enlaces = [
  ['historia', 'Conócenos', '/#historia'],
  ['alojamientos', 'Alojamientos', '/#alojamientos'],
  ['neltume', 'Conoce Neltume', '#neltume'],
  ['contacto', 'Contacto y reservas', '#contacto']
]

export default function Encabezado({ detalle, logo }) {
  const inicio = detalle ? 'alojamientos' : 'historia'
  const [actual, cambiar] = useState(inicio)
  const [abierto, abrir] = useState(false)
  const boton = useRef(null)
  const marca = useRef(null)
  const header = useRef(null)

  useEffect(() => {
    const secciones = enlaces.map(([id]) => document.getElementById(id)).filter(Boolean)
    const origen = document.querySelector('.cover .brand')
    const destino = marca.current
    const enlace = destino.firstElementChild
    const movimientoReducido = matchMedia('(prefers-reduced-motion: reduce)')

    function moverLogo() {
      const inicioLogo = origen.getBoundingClientRect()
      const fin = destino.getBoundingClientRect()
      const distancia = Math.max(0, header.current.getBoundingClientRect().top)
      const restante = distancia ? distancia / (distancia + Math.max(0, window.scrollY)) : 0
      const factor = movimientoReducido.matches ? Number(restante > 0.5) : restante
      const x = inicioLogo.left + inicioLogo.width / 2 - (fin.left + fin.width / 2)
      const y = (inicioLogo.top - fin.top) * factor
      const escala = 1 + (inicioLogo.width / fin.width - 1) * factor
      enlace.style.transform = `translate(${x}px, ${y}px) scale(${escala})`
      enlace.setAttribute('href', factor > 0.5 ? '#historia' : '/#inicio')
    }

    let frame
    function actualizar() {
      frame = null
      const alto = header.current.offsetHeight
      const limite = alto + Math.min(120, (innerHeight - alto) * 0.2)
      let activa = inicio
      for (const seccion of secciones) {
        if (seccion.getBoundingClientRect().top > limite) break
        activa = seccion.id
      }
      if (origen) moverLogo()
      cambiar(activa)
    }
    function programar() {
      if (frame == null) frame = requestAnimationFrame(actualizar)
    }
    actualizar()
    window.addEventListener('scroll', programar, { passive: true })
    window.addEventListener('resize', programar)
    const observer = new ResizeObserver(programar)
    observer.observe(document.body)
    observer.observe(destino)
    movimientoReducido.addEventListener('change', programar)
    return () => {
      observer.disconnect()
      movimientoReducido.removeEventListener('change', programar)
      window.removeEventListener('scroll', programar)
      window.removeEventListener('resize', programar)
      cancelAnimationFrame(frame)
    }
  }, [inicio])

  useEffect(() => {
    if (!abierto) return
    function cerrarFuera(event) {
      if (!header.current.contains(event.target)) abrir(false)
    }
    function escapar(event) {
      if (event.key === 'Escape') {
        abrir(false)
        boton.current.focus()
      }
    }
    document.addEventListener('pointerdown', cerrarFuera)
    document.addEventListener('focusin', cerrarFuera)
    document.addEventListener('keydown', escapar)
    return () => {
      document.removeEventListener('pointerdown', cerrarFuera)
      document.removeEventListener('focusin', cerrarFuera)
      document.removeEventListener('keydown', escapar)
    }
  }, [abierto])

  return <header ref={header} onClick={event => {
    if (event.target.closest('a')) abrir(false)
  }}>
    <span ref={marca}><a href="/#inicio">{logo}</a></span>
    <a className="reservar-movil" href="#contacto">Reservar</a>
    <button ref={boton} type="button" className="menu-movil" aria-controls="secciones"
      aria-expanded={abierto} onClick={() => abrir(!abierto)}>
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
        <path d={abierto ? 'M5 5l14 14M19 5 5 19' : 'M3 5h18M3 12h18M3 19h18'} />
      </svg>
      {abierto ? 'Cerrar' : 'Menú'}
    </button>
    <nav id="secciones" aria-label="Secciones">
      {enlaces.map(([id, nombre, href]) =>
        <a key={id} href={href} aria-current={actual === id ? 'location' : undefined}>{nombre}</a>
      )}
    </nav>
  </header>
}
