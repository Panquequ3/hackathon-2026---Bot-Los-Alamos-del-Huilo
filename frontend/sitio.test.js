import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, existsSync } from 'node:fs'
import { resolve } from 'node:path'

const read = path => readFileSync(path, 'utf8')
const data = JSON.parse(read('src/contenido.json'))
for (const key of ['', 'hostal', 'cabanas', 'camping']) {
  test('Página /' + key, () => {
    const dir = resolve('dist', key)
    const html = read(dir + '/index.html')
    assert.equal(html.match(/<h1>/g)?.length, 1)
    assert.ok(html.includes(data.correo) && data.telefonos.every(t => html.includes(t) && html.includes("tel:" + t.replaceAll(" ", ""))))
    assert.doesNotMatch(html, /wa\.me|api\.whatsapp|undefined/)
    assert.match(html, /Consultar por WhatsApp/)
    assert.equal(html.match(/<form /g)?.length, 1)
    for (const tipo of ["Cabaña", "Hospedaje", "Camping"]) assert.ok(html.includes("</svg>" + tipo))
    for (const [id, room] of Object.entries(data.alojamientos)) {
      if (!key || id === key) assert.ok(html.includes(room.descripcion))
    }
    for (const [, link] of html.matchAll(/(?:href|src)="([^"]+)"/g)) {
      if (link.includes(':')) continue
      const [file, anchor] = link.split('#')
      const target = resolve(file.startsWith('/') ? 'dist' : dir, file.replace(/^\//, '') || './', !file || file.endsWith('/') ? 'index.html' : '')
      assert.ok(existsSync(target), target)
      if (anchor) assert.ok(read(target).includes('id="' + anchor + '"'), link)
    }
  })
}
test('Imágenes de estilos', () => {
  for (const [, path] of read('src/estilo.css').matchAll(/url\(([^)]+)\)/g)) {
    assert.ok(existsSync('dist/' + path), path)
  }
})

test('Precios de temporada baja y alta en el resumen y las fichas', () => {
  const expected = {
    cabanas: [['4 personas',65000,75000],['5 personas',75000,90000],
      ['10 personas',135000,150000],['13 personas',175000,195000],
      ['2 personas',50000,60000],['2 personas',50000,60000]],
    hostal: [['2 personas',55000,60000],['3 personas',70000,80000],['2 personas',55000,60000]],
    camping: [['Adulto',10000],['Niños de 3 a 10 años',5000]]
  }
  function prices(html) {
    return [...html.matchAll(/<th scope="row">([^<]+)<\/th><td>\$([\d.]+)<\/td>(?:<td>\$([\d.]+)<\/td>)?/g)]
      .map(([,name,low,high]) => [name,...[low,high].filter(Boolean).map(value => Number(value.replaceAll('.','')))])
  }
  assert.doesNotMatch(read('dist/index.html'), /15 de diciembre|15 de marzo/i)
  assert.deepEqual(prices(read('dist/index.html')),Object.values(expected).flat())
  for (const [key, rows] of Object.entries(expected)) {
    const html = read('dist/' + key + '/index.html')
    assert.deepEqual(prices(html), rows)
    for (const etiqueta of ['Temporada baja', 'Temporada alta']) {
      assert.equal(html.includes(etiqueta), key !== 'camping')
    }
    assert.doesNotMatch(html, /15 de diciembre|15 de marzo/i)
    for (const item of data.alojamientos[key].opciones) {
      assert.ok(html.includes(item.nombre) && item.textos.every(t => html.includes(t)))
    }
  }
})

import { enlaceReserva, noches, consulta, resolverApiBaseUrl, DEFAULT_API_BASE_URL } from './src/reserva.js'
test('Formato del bot y destino de la solicitud', () => {
  const year = Math.max(2027, new Date().getFullYear() + 1)
  const url = new URL(enlaceReserva({ entrada: year+'-01-15', salida: year+'-01-18', personas: 6, notas: 'con mascota' }))
  assert.equal(url.origin + url.pathname, 'https://wa.me/15556411336')
  assert.equal(url.searchParams.get('text'), `📋 Formulario enviado
    • Alojamiento: Cabaña
    • Fechas: ${year}-01-15 al ${year}-01-18 (3 noches)
    • Personas: 6
    • Notas: con mascota`)
})
test('Fechas, capacidad y notas de reserva', () => {
  const datos = {entrada:'2099-01-31', salida:'2099-02-01', personas:2}
  assert.match(decodeURIComponent(enlaceReserva(datos)), /1 noche\)[\s\S]*Notas: Sin notas/)
  assert.equal(noches('2028-02-28','2028-03-01'), 2)
  for (const personas of [0,1.5,14]) assert.throws(() => enlaceReserva({...datos, personas}))
  assert.throws(() => enlaceReserva({...datos, salida:datos.entrada}))
  assert.throws(() => enlaceReserva({...datos, salida:'2099-01-30'}))
})

test('Los cinco letreros apuntan a secciones de inicio y se conservan las páginas de detalle', () => {
  const html = read('dist/index.html')
  const post = html.match(/<nav class="post"[^>]*>(.*?)<\/nav>/s)[1]
  for (const id of ['cabanas', 'camping', 'hostal', 'contacto', 'redes']) {
    assert.ok(post.includes('href="#' + id + '"'))
    assert.ok(html.includes('id="' + id + '"'))
    if (id in data.alojamientos) assert.ok(existsSync("dist/" + id + "/index.html"))
  }
})

test('Las galerías tienen miniaturas y visor accesible en todas las rutas', () => {
  for (const [key, room] of Object.entries(data.alojamientos)) {
    for (const path of ['dist/index.html', 'dist/' + key + '/index.html']) {
      const html = read(path)
      const fotos = room.fotos ?? room.opciones.flatMap(opcion => opcion.fotos)
      const galerias = !room.fotos
        ? room.opciones.map(opcion => opcion.nombre) : [room.etiqueta]
      for (const titulo of galerias) {
        assert.ok(html.includes('<dialog class="viewer" aria-label="' + titulo + '"'))
      }
      for (const [id, alt] of fotos) {
        assert.ok(html.includes('aria-label="Ver foto: ' + alt + '"'))
        assert.ok(existsSync('dist/assets/' + id + '.webp'))
        if (typeof id === 'string') assert.ok(html.includes('/assets/miniaturas/' + id + '.webp'))
      }
      assert.ok(html.includes('aria-label="Cerrar galería"'))
    }
  }
})

test('Consulta familiar conserva cuatro campos al abrir WhatsApp', () => {
  const datos = { entrada:'2099-01-15', salida:'2099-01-18', adultos:4, menores:2,
    nombre:'José Pérez', correo:'jp+viaje@example.org', notas:'con mascota\n& tinaja' }
  for (const [tipo, label] of Object.entries({cabanas:'Cabaña',hostal:'Hospedaje',camping:'Camping'})) {
    const url = new URL(consulta({...datos,tipo}))
    assert.equal(url.pathname, '/15556411336')
    assert.equal(url.searchParams.get('text'), `📋 Formulario enviado
    • Alojamiento: ${label}
    • Fechas: 2099-01-15 al 2099-01-18 (3 noches)
    • Personas: 6
    • Notas: con mascota & tinaja | Nombre: José Pérez | Correo: jp+viaje@example.org | Adultos: 4 | Niños: 2`)
  }
  const camping = {...datos,tipo:'camping',correo:'',notas:''}
  assert.doesNotMatch(decodeURIComponent(consulta(camping)), /Correo:/)
  for (const cambio of [{adultos:0},{menores:5},{nombre:'  '}]) {
    assert.throws(() => consulta({...camping,...cambio}))
  }
})

test('Tu descanso comienza aquí navega dentro del inicio', () => {
  const html = read('dist/index.html')
  const opciones = html.split('<section id="alojamientos"')[1].split('</section>')[0]
  for (const id of Object.keys(data.alojamientos)) {
    assert.ok(opciones.includes('href="#' + id + '"'))
  }
})

test('Camino B apunta al backend de Render por defecto y respeta VITE_API_URL', () => {
  assert.equal(DEFAULT_API_BASE_URL, 'https://hackathon-2026-los-alamos-del-huilo.onrender.com')
  assert.equal(resolverApiBaseUrl(''), DEFAULT_API_BASE_URL)
  assert.equal(resolverApiBaseUrl('https://mi-backend.onrender.com/'), 'https://mi-backend.onrender.com')
})

test('Los cuatro panoramas abren rutas distintas desde Los Álamos', () => {
  const html = read('dist/index.html')
  const destinos = new Set()
  for (const [, href] of html.matchAll(/href="(https:\/\/www\.google\.com\/maps\/dir\/\?[^"]+)"/g)) {
    const params = new URL(href.replaceAll('&amp;', '&')).searchParams
    assert.equal(params.get('origin'), '-39.8515912,-71.9305132')
    assert.ok(params.get('destination'))
    destinos.add(params.get('destination'))
  }
  assert.equal(destinos.size, 4)
})

test('Inicio muestra las fichas antes de las tarifas y abre solo la primera', () => {
  const html = read('dist/index.html')
  const [inicio, tarifas] = html.split('<section id="tarifas">')
  assert.ok(tarifas)
  const opciones = Object.values(data.alojamientos).flatMap(room => room.opciones)
  const fichas = [...inicio.matchAll(/<details class="opcion"([^>]*)><summary>(.*?)<\/summary>(.*?)<\/details>/gs)]
  assert.equal(fichas.length, opciones.length)
  fichas.forEach(([, atributos, nombre, contenido], index) => {
    assert.equal(atributos.includes('open'), index === 0)
    assert.equal(nombre, opciones[index].nombre)
    assert.ok(opciones[index].textos.every(texto => contenido.includes(texto)))
    assert.doesNotMatch(contenido, /<table/)
  })
})

test('Cada tarifa enlaza a su propia ficha en el inicio', () => {
  const [inicio, tarifas] = read('dist/index.html').split('<section id="tarifas">')
  const opciones = Object.values(data.alojamientos).flatMap(room => room.opciones)
  const enlaces = [...tarifas.matchAll(/<a href="#([^"]+)">(.+?)<\/a>/gs)]
  assert.equal(enlaces.length, opciones.length)
  assert.equal(new Set(enlaces.map(([, id]) => id)).size, opciones.length)
  for (const [, id, texto] of enlaces) {
    const opcion = opciones.find(item => item.id === id)
    assert.ok(opcion && texto.includes(opcion.nombre))
    assert.ok(inicio.includes('<details class="opcion" id="' + id + '"'))
  }
})
