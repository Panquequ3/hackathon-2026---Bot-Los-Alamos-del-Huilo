import { createRoot, hydrateRoot } from 'react-dom/client'
import App from './App'
import './estilo.css'

const root = document.getElementById('root')
const id = location.pathname.split('/').filter(Boolean)[0] || ''
const app = <App id={id} />
if (root.hasChildNodes()) {
  hydrateRoot(root, app)
} else {
  createRoot(root).render(app)
  requestAnimationFrame(() => document.getElementById(location.hash.slice(1))?.scrollIntoView())
}
