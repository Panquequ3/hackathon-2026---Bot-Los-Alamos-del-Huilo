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
    <a key={id} href={internos ? "#" + id : "/" + id + "/"}>
      {room.nombre} {internos ? "↓" : "↗"}
    </a>
  ))
}

function Redes({ cartel = false }) {
  return <div className={cartel ? "redes cartel-redes" : "redes"}>
    <a aria-label="Instagram" href={'https://www.instagram.com/' + data.instagram + '/'} target="_blank" rel="noopener noreferrer">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
        <rect x="2" y="2" width="20" height="20" rx="6" />
        <circle cx="12" cy="12" r="4.5" />
        <circle cx="18" cy="6" r="1.3" fill="currentColor" stroke="none" />
      </svg>
      {!cartel && "Instagram"}
    </a>
    <a aria-label="Facebook" href={data.facebookUrl} target="_blank" rel="noopener noreferrer">
      <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
        <path d="M24 12a12 12 0 1 0-13.875 11.854v-8.385H7.078V12h3.047V9.356c0-3.008 1.792-4.668 4.533-4.668 1.312 0 2.686.234 2.686.234v2.953h-1.513c-1.49 0-1.956.925-1.956 1.874V12h3.328l-.532 3.469h-2.796v8.385A12 12 0 0 0 24 12Z" />
      </svg>
      {!cartel && "Facebook"}
    </a>
  </div>
}

function Portada() {
  return <section className="cover" id="inicio">
    <div className="headline"><span>¿Necesitas desconectarte?</span><h1><span>Los Álamos del Huilo</span></h1><div>es tu mejor opción</div></div>
    <nav onClick={deslizarLetrero} className="post" aria-label="Alojamientos, contacto y redes sociales">
      {rooms.map(([id, room]) => <a className={id} key={id} href={"#" + id}>
        <img src={'/assets/ver_' + id + '_inicio.png'} alt={'Ver ' + room.nombre} />
      </a>)}
      <a className="contact" href="#contacto"><img src="/assets/contactanos_inicio.png" alt="Contáctanos" /></a>
    </nav>
    <span className="brand" aria-hidden="true" />
    <a className="scroll-hint" href="#historia" aria-label="Desliza hacia abajo para conocer nuestra historia">
      Desliza
      <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="m5 5 7 7 7-7M5 12l7 7 7-7" />
      </svg>
    </a>
  </section>
}

function Inicio({ elegir }) {
  return <>
    <section id="historia" className="paisaje"><h2>nuestra historia</h2>
      <img className="board" src="/assets/neltume.png" alt="Letrero de madera con nuestra historia" />
      <details><summary>Leer nuestra historia</summary>{data.historia.map(text => <p key={text}>{text}</p>)}</details>
    </section>
    <div className="presentacion"><p>{data.presentacion}</p><a className="cta" href="#tarifas">Comparar tarifas ↓</a></div>
    <section id="alojamientos" className="paisaje"><h2>tu descanso comienza aquí</h2>
      <p>Conoce nuestras opciones de alojamiento</p><div onClick={deslizarLetrero}><Enlaces internos /></div>
    </section>
    <Resumen />
    {rooms.map(([id, room]) => <Alojamiento elegir={elegir} key={id} id={id} room={room} />)}
  </>
}

function Contacto({ tipo, elegir }) {
  return <>
    <section id="neltume" className="paisaje"><h2>conoce Neltume</h2>
      <p>Desde nuestra casa puedes bajar al río Fuy. Para seguir explorando, visita el Salto Huilo Huilo o continúa hasta Puerto Fuy para caminar junto al lago Pirihueico.</p>
      <a className="cta" href="https://sietelagos.cl/localidades-y-atractivos/neltume/">Explorar la zona ↗</a>
    </section>
    <section id="contacto"><Reserva tipo={tipo} elegir={elegir} /></section>
    <footer><h2>contacto y reservas</h2>
      <p>Cuéntanos cuándo vienes, cuántos son y dónde les gustaría alojarse.</p>
      {data.telefonos.map(t => <a key={t} className="cta" href={'tel:' + t.replaceAll(' ', '')}>{t}</a>)}
      <p><a href={'mailto:' + data.correo}>{data.correo}</a></p>
      <a href="https://www.google.com/maps/search/?api=1&query=Los+Alamos+del+Huilo+Neltume">{data.direccion} ↗</a>
      <Redes />
      <a className="back" href="/#inicio">{logo}</a>
      <small className="creditos">
        Diseñado y desarrollado por{' '}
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
    <main>{!id ? <Inicio elegir={elegir} /> : <>
      {Object.hasOwn(data.alojamientos, id) ? <Alojamiento elegir={elegir} id={id} room={room} detalle /> : <h1>Página no encontrada</h1>}
      <div className="other"><Enlaces /></div>
    </>}</main>
    <Contacto tipo={tipo} elegir={elegir} />
    <Redes cartel />
  </>
}
