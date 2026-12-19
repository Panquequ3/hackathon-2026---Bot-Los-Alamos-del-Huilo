import Galeria from "./Galeria"
import { Fichas, PrecioInicial } from './Tarifas'


export default function Alojamiento({ id, room, detalle = false, elegir }) {
  const Heading = detalle ? 'h1' : 'h2'
  return <section className="room" id={id}>
    <Heading>{room.titulo}</Heading>
    <article>
      <h3>{room.etiqueta}</h3>
      {(id === 'hostal' || id === 'camping') && <PrecioInicial room={room} />}
      {room.fotos ? <Galeria room={room} /> : !detalle &&
        <Galeria room={{ ...room, fotos: room.opciones.flatMap(opcion => opcion.fotos) }} />}
      <p>{room.descripcion}</p>
      {detalle ? <Fichas room={room} /> :
        <a className="ver" href={'/' + id + '/'}>Ver detalles y tarifas de {room.nombre.toLowerCase()} →</a>}
      <a className="cta" href="#contacto" onClick={() => elegir(id)}>Consultar disponibilidad ↓</a>
    </article>
  </section>
}
