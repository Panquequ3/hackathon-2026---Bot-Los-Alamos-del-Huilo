import Galeria from "./Galeria"
import { Fichas, PrecioInicial } from './Tarifas'


export default function Alojamiento({ id, room, detalle = false, abrirPrimera, elegir }) {
  const Heading = detalle ? 'h1' : 'h2'
  return <section className="room" id={id}>
    <Heading>{room.titulo}</Heading>
    <article>
      <h3>{room.etiqueta}</h3>
      {(id === 'hostal' || id === 'camping') && <PrecioInicial room={room} />}
      {room.fotos && <Galeria room={room} />}
      <p>{room.descripcion}</p>
      {detalle && id === "cabanas" && <nav className="alojamientos" aria-label="Galerías y tarifas">
        {room.opciones.map(opcion => <a key={opcion.id} href={`/cabanas/#${opcion.id}`}>{opcion.nombre}</a>)}
      </nav>}
      <Fichas room={room} desplegables={!detalle} abrirPrimera={abrirPrimera} />
      {!detalle && <a className="ver" href="#tarifas">Ver tarifas</a>}
      <a className="cta" href="#contacto" onClick={() => elegir(id)}>Consultar disponibilidad ↓</a>
    </article>
  </section>
}
