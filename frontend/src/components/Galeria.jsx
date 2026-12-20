import { useEffect, useRef, useState } from 'react'
import { revelar } from '../animaciones'
import './Galeria.css'

const foto = id => '/assets/' + id + '.webp'

export default function Galeria({ room }) {
  const [index, setIndex] = useState(0)
  const [zoom, setZoom] = useState(false)
  const dialog = useRef(null)
  const thumbs = useRef(null)
  const stage = useRef(null)
  const start = useRef(null)
  const count = room.fotos.length
  const [id, alt] = room.fotos[index]

  useEffect(() => {
    const row = thumbs.current
    const active = row.children[index]
    row.scrollTo({ left: active.offsetLeft - (row.clientWidth - active.offsetWidth) / 2 })
  }, [index])

  function select(next) {
    setZoom(false)
    setIndex((next + count) % count)
  }

  function keyboard(event) {
    if (event.key === 'ArrowRight' || event.key === 'ArrowLeft') {
      event.preventDefault()
      select(index + (event.key === 'ArrowRight' ? 1 : -1))
    }
  }

  const swipe = {
    onTouchStart(event) {
      start.current = !zoom && event.touches.length === 1 ? event.touches[0] : null
    },
    onTouchEnd(event) {
      if (!start.current) return
      const end = event.changedTouches[0]
      const dx = start.current.clientX - end.clientX
      const dy = start.current.clientY - end.clientY
      start.current = null
      if (Math.abs(dx) > Math.max(50, Math.abs(dy))) select(index + Math.sign(dx))
    }
  }

  function toggleZoom() {
    setZoom(!zoom)
    requestAnimationFrame(() => {
      const el = stage.current
      if (!el) return
      el.scrollLeft = (el.scrollWidth - el.clientWidth) / 2
      el.scrollTop = (el.scrollHeight - el.clientHeight) / 2
    })
  }

  function open() {
    dialog.current.showModal()
    revelar(dialog.current.querySelector('.viewer-stage'), 12, 0.35)
  }

  return <div className="album" role="group" aria-label={'Fotos de ' + (room.etiqueta || room.nombre)} onKeyDown={keyboard}>
    <div className="gallery">
      <button className="arrow" aria-label="Foto anterior" onClick={() => select(index - 1)} />
      <button className="photo" onClick={open} aria-label={'Ampliar foto: ' + alt} {...swipe}>
        <img key={id} src={foto(id)} alt={alt} loading="lazy" />
        <span aria-hidden="true">⤢ Ampliar</span>
      </button>
      <button className="arrow" aria-label="Foto siguiente" onClick={() => select(index + 1)} />
    </div>
    <aside>
      <span aria-live="polite">{index + 1} / {count} · {alt}</span>
      {room.detalle && <span>{room.detalle}</span>}
    </aside>
    <div className="thumbs" ref={thumbs}>
      {room.fotos.map(([num, label], i) =>
        <button key={num} aria-current={i === index} aria-label={'Ver foto: ' + label} onClick={() => select(i)}>
          <img src={typeof num === "string" ? foto("miniaturas/" + num) : foto(num)} alt="" loading="lazy" />
        </button>)}
    </div>
    <dialog ref={dialog} className="viewer" aria-label={(room.etiqueta || room.nombre)} onClose={() => setZoom(false)}
      onClick={event => {
        if (!event.target.closest("button")) dialog.current.close()
      }}>
      <div className="viewer-tools">
        <button onClick={toggleZoom}>{zoom ? 'Ajustar' : 'Zoom 2×'}</button>
        <button onClick={() => dialog.current.close()} aria-label="Cerrar galería">Cerrar ×</button>
      </div>
      <div ref={stage} className="viewer-stage" key={id} {...swipe}>
        <button className={zoom ? 'zoomed' : ''} onClick={toggleZoom}
          aria-label={zoom ? 'Reducir foto' : 'Duplicar tamaño'}>
          <img src={foto(id)} alt={alt} onLoad={({ currentTarget: img }) => {
            img.style.setProperty("--ratio", img.naturalWidth / img.naturalHeight)
          }} />
        </button>
      </div>
      <div className="viewer-nav">
        <button aria-label="Foto anterior" onClick={() => select(index - 1)} />
        <span aria-live="polite">{index + 1} / {count} · {alt}</span>
        <button aria-label="Foto siguiente" onClick={() => select(index + 1)} />
      </div>
    </dialog>
  </div>
}
