import { renderToString } from 'react-dom/server'
import App from './App'
import data from './contenido.json'

export const rutas = ['', ...Object.keys(data.alojamientos)]
export function render(id) {
  const title = data.alojamientos[id]?.titulo || 'Cabañas, hostal y camping'
  return { title: title + ' en Neltume | Los Álamos del Huilo', html: renderToString(<App id={id} />) }
}
