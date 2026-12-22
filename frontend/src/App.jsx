import Icono from "./components/Icono"
import Neltume from "./components/Neltume"
import Encabezado from "./components/Encabezado"
import Reserva from "./components/Reserva"
import { useEffect, useState } from "react"
import { animarPagina, deslizarLetrero } from "./animaciones"
import data from './contenido.json'
import { Resumen } from './components/Tarifas'
import Alojamiento from './components/Alojamiento'

const rooms = Object.entries(data.alojamientos)
const logo = <img width="118" src="/assets/logo.png" alt="Los Álamos del Huilo" />

function Enlaces({ internos = false }) {
  return rooms.map(([id, room]) => (
    <a key={id} className={internos ? "cta" : undefined} href={internos ? "#" + id : "/" + id + "/"}>
      {room.nombre} {internos ? "↓" : "↗"}
    </a>
  ))
}

function Redes() {
  return <div className="redes">
    <a aria-label={`Instagram @${data.instagram}`} href={'https://www.instagram.com/' + data.instagram + '/'} target="_blank" rel="noopener noreferrer">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
        <rect x="2" y="2" width="20" height="20" rx="6" />
        <circle cx="12" cy="12" r="4.5" />
        <circle cx="18" cy="6" r="1.3" fill="currentColor" stroke="none" />
      </svg>
      @{data.instagram}
    </a>
    <a aria-label={`Facebook ${data.facebookNombre}`} href={data.facebookUrl} target="_blank" rel="noopener noreferrer">
      <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
        <path d="M24 12a12 12 0 1 0-13.875 11.854v-8.385H7.078V12h3.047V9.356c0-3.008 1.792-4.668 4.533-4.668 1.312 0 2.686.234 2.686.234v2.953h-1.513c-1.49 0-1.956.925-1.956 1.874V12h3.328l-.532 3.469h-2.796v8.385A12 12 0 0 0 24 12Z" />
      </svg>
      {data.facebookNombre}
    </a>
  </div>
}

function Flechas() {
  return <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="m5 5 7 7 7-7M5 12l7 7 7-7" />
  </svg>
}

function Volver() {
  const [visible, mostrar] = useState(false)
  useEffect(() => {
    const portada = document.querySelector('.cover')
    if (portada) {
      const observer = new IntersectionObserver(([entry]) => mostrar(!entry.isIntersecting))
      observer.observe(portada)
      return () => observer.disconnect()
    }
    const actualizar = () => mostrar(window.scrollY > 32)
    actualizar()
    window.addEventListener('scroll', actualizar, { passive: true })
    return () => window.removeEventListener('scroll', actualizar)
  }, [])

  return <a className={visible ? 'scroll-hint subir visible' : 'scroll-hint subir'} href="#root" aria-label="Volver arriba">
    Volver
    <Flechas />
  </a>
}

function Portada() {
  return <section className="cover" id="inicio">
    <div className="headline"><span>¿Necesitas desconectarte?</span><h1><span>Los Álamos del Huilo</span></h1><div>es tu mejor opción</div></div>
    <nav onClick={deslizarLetrero} className="post" aria-label="Alojamientos, contacto y redes sociales">
      {rooms.map(([id, room]) => <a className={id} key={id} href={"#" + id}>
        <img src={'/assets/ver_' + id + '_inicio.png'} alt={'Ver ' + room.nombre} />
      </a>)}
      <a className="networks" href="#redes"><img src="/assets/nuestras_redes_inicio.png" alt="Nuestras redes" /></a>
      <a className="booking" href="#contacto"><img src="/assets/haz_tu_reserva_inicio.png" alt="Haz tu reserva" /></a>
    </nav>
    <span className="brand" aria-hidden="true" />
    <a className="scroll-hint" href="#historia" aria-label="Desliza hacia abajo para conocer nuestra historia">
      Desliza
      <Flechas />
    </a>
  </section>
}

function Inicio({ elegir }) {
  return <>
    <section id="historia" className="paisaje"><h2>nuestra historia</h2>
      <img className="board" src="/assets/cartel_nuevo.png" alt="Letrero de madera con nuestra historia" />
      <details><summary>Leer nuestra historia</summary>{data.historia.map(text => <p key={text}>{text}</p>)}</details>
    </section>
    <div className="presentacion"><p>{data.presentacion}</p><a className="cta" href="#tarifas">Comparar tarifas ↓</a></div>
    <section id="alojamientos" className="paisaje">
      <h2>tu descanso comienza aquí</h2>
      <nav aria-label="Tipos de alojamiento" onClick={deslizarLetrero}>
        <Enlaces internos />
      </nav>
    </section>
    {rooms.map(([id, room], index) => <Alojamiento abrirPrimera={index === 0} elegir={elegir} key={id} id={id} room={room} />)}
    <Resumen />
  </>
}

function Contacto({ tipo, elegir }) {
  return <>
    <Neltume />
    <section id="contacto"><Reserva tipo={tipo} elegir={elegir} /></section>
    <footer id="redes"><h2>nuestras redes sociales</h2>
      <p>Síguenos para conocer nuestros alojamientos y descubrir panoramas en Neltume.</p>
      <Redes />
      <div className="contacto-directo">
        {data.telefonos.map(t => <a key={t} href={"tel:" + t.replaceAll(" ", "")}><Icono id="telefono" />{t}</a>)}
        <a href={"mailto:" + data.correo}><Icono id="correo" />{data.correo}</a>
      </div>
      <a href="https://www.google.com/maps/search/?api=1&query=Los+Alamos+del+Huilo+Neltume">{data.direccion} ↗</a>
      <a className="back" href="/#inicio">{logo}</a>
      <small className="creditos">
        Diseñado y desarrollado con &lt;3 por{' '}
        <a href="https://www.linkedin.com/in/daniela-huenumán-oliva-b1468b3b6" target="_blank" rel="noopener noreferrer">Daniela Huenuman Oliva ↗</a>,{' '}
        <a href="https://www.linkedin.com/in/alvaro-burgos-mdmy" target="_blank" rel="noopener noreferrer">Álvaro Burgos Andrade ↗</a> y{' '}
        <a href="https://www.linkedin.com/in/francisco-contreras-ramos-a78b112b4" target="_blank" rel="noopener noreferrer">Francisco Contreras Ramos ↗</a>
      </small>
    </footer>
  </>
}

export default function App({ id }) {
  useEffect(animarPagina, [id])
  const room = data.alojamientos[id]
  const [tipo, elegir] = useState(room ? id : "cabanas")
  return <>
    {!id && <Portada />}
    <Encabezado detalle={Boolean(id)} logo={logo} />
    <main className={room ? "detalle-alojamiento" : undefined}>{!id ? <Inicio elegir={elegir} /> : <>
      {Object.hasOwn(data.alojamientos, id) ? <Alojamiento elegir={elegir} id={id} room={room} detalle /> : <h1>Página no encontrada</h1>}
      <div className="other"><Enlaces /></div>
    </>}</main>
    <Contacto tipo={tipo} elegir={elegir} />
    <Volver />
  </>
}
