const reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches

export function revelar(element, y = 24, duration = 0.75, delay = 0) {
  if (reduced()) return
  if (window.gsap) {
    return window.gsap.fromTo(element, { opacity: 0, y }, {
      opacity: 1, y: 0, duration, delay, ease: 'power2.out',
      clearProps: 'transform,opacity', overwrite: true
    })
  }
  return element.animate?.([
    { opacity: 0, transform: 'translateY(' + y + 'px)' },
    { opacity: 1, transform: 'translateY(0)' }
  ], { duration: duration * 1000, delay: delay * 1000, fill: 'backwards', easing: 'cubic-bezier(.2,.7,.3,1)' })
}

export function animarPagina() {
  const root = document.documentElement
  const script = document.getElementById('gsap')
  const lines = document.querySelectorAll('.headline > span, .headline h1 span, .headline div')
  const post = document.querySelector(".cover .post")
  const hint = document.querySelector('.scroll-hint')
  function updateHint() {
    hint.classList.toggle('visible', window.scrollY < 32)
  }
  function enableHint() {
    if (!hint) return
    updateHint()
    window.addEventListener('scroll', updateHint, { passive: true })
  }
  const vieneDesdeWhatsApp = new URLSearchParams(location.search).has('t')
  const pause = 0.8
  let timer, intro, postAnimation
  function start() {
    clearTimeout(timer)
    script?.removeEventListener('load', start)
    script?.removeEventListener('error', start)
    const pending = root.classList.contains('entering')
    root.classList.remove('entering')
    if (!pending || reduced() || !lines.length || location.hash || vieneDesdeWhatsApp || scrollY > 30) return enableHint()
    if (window.gsap) {
      intro = window.gsap.timeline()
      intro.fromTo(lines, { opacity: 0, y: 16 }, {
        opacity: 1, y: 0, duration: 0.8, stagger: 1.3,
        ease: 'power2.out', clearProps: 'opacity,transform'
      })
      intro.fromTo(post, { autoAlpha: 0, y: 42 }, {
        autoAlpha: 1, y: 0, duration: 1, ease: 'power2.out',
        clearProps: 'opacity,visibility,transform'
      }, '+=' + pause)
      intro.call(enableHint)
    } else {
      // La alternativa sin GSAP sigue el mismo ritmo.
      lines.forEach((line, i) => revelar(line, 16, 0.8, i * 1.3))
      postAnimation = post.animate?.([
        { opacity: 0, visibility: 'hidden', transform: 'translateY(42px)' },
        { opacity: 1, visibility: 'visible', transform: 'translateY(0)' }
      ], {
        delay: ((lines.length - 1) * 1.3 + 0.8 + pause) * 1000,
        duration: 1000, fill: 'backwards', easing: 'cubic-bezier(.2,.7,.3,1)'
      })
      if (postAnimation) postAnimation.onfinish = enableHint
      else enableHint()
    }
  }
  if (window.gsap || !lines.length || reduced() || location.hash || vieneDesdeWhatsApp) start()
  else {
    timer = setTimeout(start, 450)
    script?.addEventListener('load', start)
    script?.addEventListener('error', start)
  }

  const observer = new IntersectionObserver(entries => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue
      observer.unobserve(entry.target)
      revelar(entry.target)
    }
  })
  document.querySelectorAll('#historia h2, .board, .presentacion, #alojamientos h2, #tarifas h2, .room h2, .room h1, .ficha, #neltume h2, footer h2')
    .forEach(el => observer.observe(el))
  return () => {
    clearTimeout(timer)
    script?.removeEventListener('load', start)
    script?.removeEventListener('error', start)
    intro?.revert()
    postAnimation?.cancel()
    window.removeEventListener('scroll', updateHint)
    observer.disconnect()
  }
}

export function deslizarLetrero(event) {
  if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey || reduced()) return
  const link = event.target.closest('a[href^="#"]')
  const section = link && document.getElementById(link.hash.slice(1))
  if (!section) return
  event.preventDefault()

  const start = scrollY
  const top = section.getBoundingClientRect().top + start - document.querySelector('header').offsetHeight
  const end = Math.min(top, document.documentElement.scrollHeight - innerHeight)
  const ease = window.gsap?.parseEase('power1.inOut') ?? (t => t * t * (3 - 2 * t))
  const began = performance.now()
  const controller = new AbortController()
  let frame
  function stop() {
    cancelAnimationFrame(frame)
    controller.abort()
  }
  for (const name of ['wheel', 'touchstart', 'pointerdown', 'keydown', 'popstate']) {
    window.addEventListener(name, stop, { passive: true, signal: controller.signal })
  }
  if (location.hash !== link.hash) history.pushState(null, '', link.hash)
  function tick(now) {
    const progress = Math.min(1, Math.max(0, (now - began) / 2200))
    window.scrollTo({ top: start + (end - start) * ease(progress), behavior: 'instant' })
    if (progress < 1) frame = requestAnimationFrame(tick)
    else {
      stop()
      section.tabIndex = -1
      section.focus({ preventScroll: true })
    }
  }
  frame = requestAnimationFrame(tick)
}
