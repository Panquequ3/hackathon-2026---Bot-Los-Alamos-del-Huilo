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
  const header = useRef(null)

  useEffect(() => {
    const secciones = enlaces.map(([id]) => document.getElementById(id)).filter(Boolean)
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
    return () => {
      observer.disconnect()
      window.removeEventListener('scroll', programar)
      window.removeEventListener('resize', programar)
      cancelAnimationFrame(frame)
    }
  }, [inicio])

  return <header ref={header}>
    <a href="/#inicio">{logo}</a>
    <nav aria-label="Secciones">
      {enlaces.map(([id, nombre, href]) =>
        <a key={id} href={href} aria-current={actual === id ? 'location' : undefined}>{nombre}</a>
      )}
    </nav>
  </header>
}
