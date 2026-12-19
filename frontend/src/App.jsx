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

function Portada() {
  return <section className="cover" id="inicio">
    <div className="headline"><span>¿Necesitas desconectarte?</span><h1><span>Los Álamos del Huilo</span></h1><div>es tu mejor opción</div></div>
    <nav onClick={deslizarLetrero} className="post" aria-label="Elige alojamiento">
      {rooms.map(([id, room]) => <a className={id} key={id} href={"#" + id}>
        <img src={'/assets/ver_' + id + '_inicio.png'} alt={'Ver ' + room.nombre} />
      </a>)}
      <a className="contact" href="#contacto"><img src="/assets/contactanos_inicio.png" alt="Contáctanos" /></a>
    </nav>
    <a className="brand" href="#historia" aria-label="Conócenos">{logo}</a>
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
    <section id="historia"><h2>nuestra historia</h2>
      <img className="board" src="/assets/neltume.png" alt="Letrero de madera con nuestra historia" />
      <details><summary>Leer nuestra historia</summary>{data.historia.map(text => <p key={text}>{text}</p>)}</details>
    </section>
    <div className="presentacion"><p>{data.presentacion}</p><a className="cta" href="#tarifas">Comparar tarifas ↓</a></div>
    <section id="alojamientos"><h2>tu descanso comienza aquí</h2>
      <p>Conoce nuestras opciones de alojamiento</p><div onClick={deslizarLetrero}><Enlaces internos /></div>
    </section>
    <Resumen />
    {rooms.map(([id, room]) => <Alojamiento elegir={elegir} key={id} id={id} room={room} />)}
  </>
}

function Contacto({ tipo, elegir }) {
  return <>
    <section id="neltume"><h2>conoce Neltume</h2>
      <p>Desde nuestra casa puedes bajar al río Fuy. Para seguir explorando, visita el Salto Huilo Huilo o continúa hasta Puerto Fuy para caminar junto al lago Pirihueico.</p>
      <a className="cta" href="https://sietelagos.cl/localidades-y-atractivos/neltume/">Explorar la zona ↗</a>
    </section>
    <section id="contacto"><Reserva tipo={tipo} elegir={elegir} /></section>
    <footer><h2>contacto y reservas</h2>
      <p>Cuéntanos cuándo vienes, cuántos son y dónde les gustaría alojarse.</p>
      {data.telefonos.map(t => <a key={t} className="cta" href={'tel:' + t.replaceAll(' ', '')}>{t}</a>)}
      <p><a href={'mailto:' + data.correo}>{data.correo}</a></p>
      <a href="https://www.google.com/maps/search/?api=1&query=Los+Alamos+del+Huilo+Neltume">{data.direccion} ↗</a>
      <p><a href={'https://www.instagram.com/' + data.instagram + '/'}>Instagram · @{data.instagram}</a></p>
      <p>Facebook · {data.facebook}</p>
      <a className="back" href="/#inicio">{logo}</a>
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
  </>
}
