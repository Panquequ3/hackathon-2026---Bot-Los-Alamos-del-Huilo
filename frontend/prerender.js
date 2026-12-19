import { readFileSync, mkdirSync, writeFileSync } from 'node:fs'
import { rutas, render } from './.ssr/render.js'

const template = readFileSync('dist/index.html', 'utf8')
for (const id of rutas) {
  const { title, html } = render(id)
  const page = template.replace(/<title>.*?<\/title>/, () => '<title>' + title + '</title>')
    .replace('<div id="root"></div>', () => '<div id="root">' + html + '</div>')
  mkdirSync('dist/' + id, { recursive: true })
  writeFileSync('dist/' + id + '/index.html', page)
}
