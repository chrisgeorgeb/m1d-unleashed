// The page around the screen: it starts the screen's own pages and fits them to the window
{
const $id = x => document.getElementById(x), screen = $id('screen'), frame = $id('frame')
PICTURE.map = u => {
  if (!u) return ''
  if (ANIM[u]) return ANIM[u]
  if (/_debug_\d\.jpg/.test(u)) return 'pictures/below.svg'
  { const m = /nozzle_clear_guide_(\d)/.exec(u); if (m) return 'pictures/nozzle' + m[1] + '.svg' }
  if (u.startsWith('file://')) u = u.slice(7)
  if (/^http:\/\/127\.0\.0\.1:7125/.test(u)) { const m = /\.thumbs\/(\w+)\.png/.exec(decodeURIComponent(u)); return m ? 'pictures/' + m[1] + '.svg' : /look-\w+/.test(u) ? 'pictures/' + /look-\w+/.exec(u)[0] + '.svg' : /bed-(ring|empty)/.test(u) ? 'pictures/' + /bed-\w+/.exec(u)[0] + '.svg' : /logs\//.test(u) ? 'pictures/bed.svg' : 'pictures/camera.svg' }
  if (/^(image:|http)/.test(u)) return 'pictures/camera.svg'
  return u
}
window.LIGHTS = { saved() { try { return localStorage.getItem('m1d-sim-colours') || 'black' } catch (e) { return LIGHTS.last || 'black' } }, keep(v) { LIGHTS.last = v; try { localStorage.setItem('m1d-sim-colours', v) } catch (e) {} } }
let ui = null
function begin() {
  if (ui) ui.destroy(); ui = null; screen.textContent = ''; DRAW.clear(); EAGER.length = 0
  host = new Host(); CAL = new Cal(); host.children = [CAL]; GLOBAL.qmlWebSocketClient = client; GLOBAL.rootMainFunctionalInterface = host
  SIM.begin()
  const root = new Item(); root.$start(); root.$line = 'screen'; root.width = 854; root.height = 480; screen.appendChild(root.$el); hold(() => root.$complete())
  ui = window.UI = createFile('Main', new Ctx(null, 'screen'), o => root.$add(o)); draw()
}
function fit() {
  const low = innerHeight < 560 && innerWidth > innerHeight, edge = low ? 16 : innerWidth <= 760 ? 20 : 68, k = Math.max(.3, Math.min((innerWidth - edge) / 854, (innerHeight - (low ? 64 : 150)) / 480, 1.4))
  SCREEN.scale = k; frame.style.width = 854 * k + 'px'; frame.style.height = 480 * k + 'px'; screen.style.transform = `scale(${k})`
}
// The button shows only while the printer does something that takes time. A print goes on quicker than the other jobs
const skip = $id('skip'), note = $id('note'), NOTE = note.textContent, upright = matchMedia('(max-width: 500px) and (orientation: portrait)'); let quick = false, idle = 0
function draw() {
  const s = SIM.state(), print = !!s.print && s.print.state === 'printing', waits = print || !!s.job || s.busy
  idle = waits ? 0 : idle + 1; if (quick && idle > 4) quick = false
  CLOCK.speed(quick ? print && !s.print.starting ? 60 : 20 : 1)
  skip.hidden = !waits && !quick; skip.textContent = quick ? 'Normal speed' : 'Fast forward'; skip.setAttribute('aria-pressed', String(quick))
  const w = HANDS.words() || (upright.matches ? 'Simulator. Turn your phone for a larger screen.' : NOTE); if (note.textContent !== w) note.textContent = w
}
skip.onclick = () => { quick = !quick; idle = 0; draw() }

// For a script. texts(): the words on the screen. press('Load'): touches the button with these words. until(f, seconds): goes on until f() is true
const rest = () => new Promise(r => { const c = new MessageChannel(); c.port1.onmessage = () => { c.port1.close(); r() }; c.port2.postMessage(0) })
const seen = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && e.checkVisibility({ opacityProperty: true, visibilityProperty: true }) ? r : null }
// A text behind another page does not count: a large solid part that comes later and covers it hides it
const solid = () => [...screen.querySelectorAll('div')].filter(e => { const k = e.style.backgroundColor || e.style.background; if (!k) return false; const c = getComputedStyle(e).backgroundColor; if (/rgba\(.*, 0(\.\d+)?\)|transparent/.test(c)) return false; const r = seen(e); return r && r.width > 150 * SCREEN.scale && r.height > 60 * SCREEN.scale })
const key = w => { const e = document.elementFromPoint(w.x, w.y), t = e && e.closest('.touch'); if (!t || !screen.contains(t)) return false; const r = t.getBoundingClientRect(), f = frame.getBoundingClientRect(); return r.width * r.height < .4 * f.width * f.height }
const words = () => { const f = frame.getBoundingClientRect(), l = [], hide = solid().map(e => [e, e.getBoundingClientRect()]); const w = document.createTreeWalker(screen, NodeFilter.SHOW_TEXT); for (let t; t = w.nextNode();) { const s = t.textContent.trim(), r = s && seen(t.parentElement); if (r && r.right > f.left && r.left < f.right && r.bottom > f.top && r.top < f.bottom) { const x = (Math.max(r.left, f.left) + Math.min(r.right, f.right)) / 2, y = (Math.max(r.top, f.top) + Math.min(r.bottom, f.bottom)) / 2; const p = t.parentElement; if (!hide.some(([e, q]) => q.left <= x && q.right >= x && q.top <= y && q.bottom >= y && p.compareDocumentPosition(e) & 4)) l.push({ text: s, x, y }) } } return l }
Object.assign(SIM, {
  restart: begin, texts: () => words().map(w => w.text), speed: x => CLOCK.speed(x),
  touch(x, y) { const f = frame.getBoundingClientRect(), o = { clientX: f.left + x * SCREEN.scale, clientY: f.top + y * SCREEN.scale, bubbles: true, cancelable: true, pointerId: 1, isPrimary: true, button: 0, buttons: 1, pointerType: 'touch' }, e = document.elementFromPoint(o.clientX, o.clientY); if (!e || !screen.contains(e)) return false; e.dispatchEvent(new PointerEvent('pointerdown', o)); CLOCK.skip(.12); (document.elementFromPoint(o.clientX, o.clientY) || e).dispatchEvent(new PointerEvent('pointerup', { ...o, buttons: 0 })); (document.elementFromPoint(o.clientX, o.clientY) || e).dispatchEvent(new MouseEvent('click', o)); return true },
  // Buttons count before plain words with the same text
  press(text, which = 0) { const l0 = words().filter(w => text instanceof RegExp ? text.test(w.text) : w.text === text), b = l0.filter(w => key(w)), l = b.concat(l0.filter(w => !b.includes(w))), w = l[which]; if (!w) return false; const f = frame.getBoundingClientRect(); return SIM.touch((w.x - f.left) / SCREEN.scale, (w.y - f.top) / SCREEN.scale) },
  async wait(s) { for (let k = Math.max(1, Math.round(s * 5)), i = 0; i < k; i++) { CLOCK.skip(s / k); if (i % 40 === 39) await rest(); else for (let j = 0; j < 4; j++) await null } },
  async until(f, most = 600) { const t = CLOCK.seconds(); while (!f()) { if (CLOCK.seconds() - t > most) return false; await SIM.wait(.5) } return true }
})
Object.assign(GLOBAL, { XMLHttpRequest: Ask, qmlWebSocketParseProfiles: profiles, translationManager: { qmlLoadLanguage() {} }, timerAutoSleep: { restart() {} }, screenSleepArea: { visible: false }, Policy: { termsForUsage: '<p>Sovol\'s privacy policy shows here on the printer. This copy does not hold it.</p>' } })
Promise.all([400, 500, 600].map(w => document.fonts.load(`${w} 21px Barlow`))).catch(() => {}).then(() => {
  makeClient(); SIM.begin(); hold(() => { GLOBAL.T = createFile('T', new Ctx(null, 'T')) }); const c = GLOBAL.T.$c.set; c.onChange(() => LIGHTS.keep(c.v))
  fit(); addEventListener('resize', fit); begin(); setInterval(tick, 250); CLOCK.real(draw, 500); HANDS.start(); $id('loading').remove(); window.SIM_READY = true
})
}
window.SIM = SIM
