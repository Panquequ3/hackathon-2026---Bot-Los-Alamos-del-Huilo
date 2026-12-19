import Galeria from './Galeria'
import data from '../contenido.json'

const pesos = new Intl.NumberFormat('es-CL', { style: 'currency', currency: 'CLP' })

function capacidad(opcion) {
  if (!opcion.superficie) return ''
  const max = Math.max(...opcion.tarifas.map(([personas]) => personas))
  return `${opcion.superficie} m² · Hasta ${max} personas`
}

function Tabla({ opciones, resumen = false }) {
  return <table aria-label="Tarifas en pesos chilenos">
    <thead><tr>
      <th scope="col">Huéspedes</th>
      <th scope="col">Temporada baja</th>
      <th scope="col">Temporada alta</th>
    </tr></thead>
    {opciones.map(opcion => <tbody key={opcion.nombre}>
      {resumen && <tr className="grupo">
        <th colSpan={3} scope="rowgroup">{opcion.nombre} <small>
          {[capacidad(opcion), opcion.resumen].filter(Boolean).join(' · ')}
        </small></th>
      </tr>}
      {opcion.tarifas.map(([grupo, baja, alta]) => <tr key={grupo}>
        <th scope="row">{typeof grupo === 'number' ? grupo + ' personas' : grupo}</th>
        <td>{pesos.format(baja)}</td>
        <td>{pesos.format(alta)}</td>
      </tr>)}
    </tbody>)}
  </table>
}

export function PrecioInicial({ room }) {
  const tarifas = room.opciones.flatMap(opcion => opcion.tarifas)
  const adultos = room.temporadas ? tarifas.filter(([grupo]) => grupo === 'Adulto') : tarifas
  const minimo = Math.min(...adultos.map(([, baja]) => baja))
  if (room.temporadas) return <p className="precio-inicial"><strong>{pesos.format(minimo)}</strong> por adulto · Todas las temporadas</p>
  return <p className="precio-inicial">Desde <strong>{pesos.format(minimo)}</strong> por habitación · Temporada baja</p>
}

export function Fichas({ room }) {
  return room.opciones.map(opcion => <section className="ficha" key={opcion.nombre}>
    <h4>{opcion.nombre}</h4>
    {opcion.superficie && <b>{capacidad(opcion)}</b>}
    {room.temporadas && <p>{room.temporadas}</p>}
    <Tabla opciones={[opcion]} />
    {opcion.textos.map(t => <p key={t}>{t}</p>)}
    {opcion.fotos && <Galeria room={opcion} />}
  </section>)
}

export function Resumen() {
  const opciones = Object.values(data.alojamientos).flatMap(room => room.opciones)
  return <section id="tarifas">
    <h2>tarifas</h2>
    <p>Valores en pesos chilenos. Consulta las fechas de temporada de cabañas, departamentos y hostal al reservar.</p>
    <Tabla opciones={opciones} resumen />
    <p><strong>Camping.</strong> {data.alojamientos.camping.temporadas}</p>
    <a className="cta" href="#contacto">Consultar disponibilidad ↓</a>
  </section>
}
