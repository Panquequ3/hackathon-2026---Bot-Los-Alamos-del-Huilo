import { deslizarLetrero } from '../animaciones'
import { useEffect } from 'react'
import Icono from './Icono'
import Galeria from './Galeria'
import data from '../contenido.json'

const pesos = new Intl.NumberFormat('es-CL', { style: 'currency', currency: 'CLP' })

function capacidad(opcion) {
  if (!opcion.superficie) return null
  const max = Math.max(...opcion.tarifas.map(([personas]) => personas))
  return <>
    <span><Icono id="superficie" />{opcion.superficie} m²</span>
    <span><Icono id="personas" />Hasta {max} personas</span>
  </>
}

function tieneTemporadas(opcion) {
  return opcion.tarifas[0].length === 3
}

function abrirFicha(hash) {
  const ficha = document.getElementById(hash.slice(1))
  if (ficha?.matches('details.opcion')) ficha.open = true
}

function seguirEnlace(event) {
  if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return
  abrirFicha(event.currentTarget.hash)
  deslizarLetrero(event)
}

function Tabla({ opciones, titulo }) {
  const porTemporada = tieneTemporadas(opciones[0])
  return <table aria-label={titulo ? undefined : "Tarifas en pesos chilenos"}>
    {titulo && <caption>{titulo}</caption>}
    <thead><tr>
      <th scope="col"><Icono id="personas" />Huéspedes</th>
      {porTemporada ? <>
        <th scope="col"><Icono id="baja" />Temporada baja</th>
        <th scope="col"><Icono id="alta" />Temporada alta</th>
      </> : <th scope="col">Precio por persona</th>}
    </tr></thead>
    {opciones.map(opcion => <tbody key={opcion.nombre}>
      {titulo && <tr className="grupo">
        <th colSpan={porTemporada ? 3 : 2} scope="rowgroup">
          <a href={'#' + opcion.id} onClick={seguirEnlace}>
            <Icono id={opcion.tipo} />
            <span>{opcion.nombre}
              {(opcion.superficie || opcion.resumen) && <small>
                {capacidad(opcion)}
                {opcion.resumen && <span>{opcion.resumen}</span>}
              </small>}
            </span>
            <span className="ver-ficha">Ver ficha ↑</span>
          </a>
        </th>
      </tr>}
      {opcion.tarifas.map(([grupo, baja, alta]) => <tr key={grupo}>
        <th scope="row">{typeof grupo === 'number' ? grupo + ' personas' : grupo}</th>
        <td>{pesos.format(baja)}</td>
        {porTemporada && <td>{pesos.format(alta)}</td>}
      </tr>)}
    </tbody>)}
  </table>
}

export function PrecioInicial({ room }) {
  const tarifas = room.opciones.flatMap(opcion => opcion.tarifas)
  const adulto = tarifas.find(([grupo]) => grupo === 'Adulto')
  if (adulto) return <p className="precio-inicial"><strong>{pesos.format(adulto[1])}</strong> por adulto</p>
  const minimo = Math.min(...tarifas.map(([, baja]) => baja))
  return <p className="precio-inicial">Desde <strong>{pesos.format(minimo)}</strong> por habitación · Temporada baja</p>
}

export function Fichas({ room, desplegables, abrirPrimera }) {
  return room.opciones.map((opcion, index) => {
    const contenido = <>
      {opcion.superficie && <b className="capacidad">{capacidad(opcion)}</b>}
      {!desplegables && <Tabla opciones={[opcion]} />}
      {opcion.textos.map(t => <p key={t}>{t}</p>)}
      {opcion.fotos && <Galeria room={opcion} />}
    </>
    if (desplegables) {
      return <details className="opcion" id={opcion.id} key={opcion.nombre} open={abrirPrimera && index === 0}>
        <summary>{opcion.nombre}</summary>
        <div className="ficha">{contenido}</div>
      </details>
    }
    return <section className="ficha" id={opcion.id} key={opcion.nombre}>
      <h4>{opcion.nombre}</h4>
      {contenido}
    </section>
  })
}

export function Resumen() {
  useEffect(() => {
    const abrirDestino = () => abrirFicha(location.hash)
    abrirDestino()
    window.addEventListener('hashchange', abrirDestino)
    return () => window.removeEventListener('hashchange', abrirDestino)
  }, [])

  return <section id="tarifas">
    <h2>tarifas</h2>
    <p>Precios en pesos chilenos. Selecciona un alojamiento para ver sus fotos y detalles.</p>
    {Object.entries(data.alojamientos).map(([tipo, room]) =>
      <Tabla key={tipo} titulo={tipo === 'cabanas' ? 'Cabañas y departamentos' : room.nombre}
        opciones={room.opciones.map(opcion => ({
          ...opcion,
          tipo: opcion.nombre.startsWith('Departamento ') ? 'departamento' : tipo
        }))} />
    )}
    <a className="cta" href="#contacto">Consultar disponibilidad ↓</a>
  </section>
}
