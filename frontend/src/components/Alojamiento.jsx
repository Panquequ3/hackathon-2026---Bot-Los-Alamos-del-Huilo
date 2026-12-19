import Galeria from "./Galeria"
import { Fichas } from './Tarifas'


export default function Alojamiento({ id, room, detalle = false, elegir }) {
  const Heading = detalle ? 'h1' : 'h2'
  return <section className="room" id={id}>
    <Heading>{room.titulo}</Heading>
    <article>
      <h3>{room.etiqueta}</h3>
      <Galeria room={room} />
      <p>{room.descripcion}</p>
      {detalle ? <Fichas room={room} /> :
        <a className="ver" href={'/' + id + '/'}>Ver detalles y tarifas de {room.nombre.toLowerCase()} →</a>}
      <a className="cta" href="#contacto" onClick={() => elegir(id)}>Consultar disponibilidad ↓</a>
    </article>
  </section>
}
