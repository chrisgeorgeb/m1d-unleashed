// Touches each link, then its Back button, and stops with a list of faults:  node links.mjs [seconds] [idle printing paused]
// - Back must open the page that the link was on, and a chain of Backs must end at a page of the menu
// - a button of the menu must open its page, from each page
// - no page may have an error, or ask for a file that does not exist
import puppeteer from 'puppeteer-core'; import http from 'http'; import fs from 'fs'; import os from 'os'; import path from 'path'; import { fileURLToPath } from 'url'
const site = process.env.SITE || path.join(path.dirname(fileURLToPath(import.meta.url)), 'site'), SECONDS = +process.argv[2] || 200, STATES = process.argv.length > 3 ? process.argv.slice(3) : ['idle', 'printing']
const LEAST = { idle: 60, printing: 35, paused: 35 }        // fewer pages than this: the test itself no longer works
const kind = { '.svg': 'image/svg+xml', '.html': 'text/html', '.js': 'text/javascript' }, faults = new Map(), began = Date.now(), late = () => Date.now() - began > SECONDS * 1000
const fault = (what, how = '') => { if (!faults.has(what)) faults.set(what, how) }
const server = http.createServer((q, r) => { const f = path.join(site, decodeURIComponent(q.url.split(/[?#]/)[0]).replace(/\/$/, '/index.html')); fs.readFile(f, (e, b) => { if (e) fault('File not found: ' + q.url); r.writeHead(e ? 404 : 200, { 'content-type': kind[path.extname(f)] || 'application/octet-stream' }); r.end(b) }) }).listen(0, '127.0.0.1')
const chrome = process.env.CHROME || ['/usr/bin/google-chrome', '/usr/bin/chromium'].find(f => fs.existsSync(f))
const browser = await puppeteer.launch({ executablePath: chrome, args: ['--no-sandbox'], headless: true })

// In the page: what is on the screen, and how to touch it
const inside = () => {
  const screen = document.getElementById('screen'), all = () => [...screen.querySelectorAll('.touch')], px = (x, y) => { const f = document.getElementById('frame').getBoundingClientRect(); return [f.x + x * SCREEN.scale, f.y + y * SCREEN.scale] }
  const deep = e => { let d = 0; for (; e && e !== screen; e = e.parentElement) d++; return d }
  const rect = e => { const [x0, y0] = px(0, 0), r = e.getBoundingClientRect(), s = SCREEN.scale; return { x: (r.x - x0) / s, y: (r.y - y0) / s, w: r.width / s, h: r.height / s } }
  // The outermost areas lie over all pages and let each touch through
  const at = (x, y) => { for (const e of document.elementsFromPoint(...px(x, y))) { const t = e.closest('.touch'); if (t && deep(t) > 3) return t } return null }
  const cover = () => { for (const [x, y] of [[852, 2], [852, 478], [102, 478]]) { const t = at(x, y), r = t && rect(t); if (r && r.w >= 850 && r.h >= 470) return t } return null }        // a question over the page
  const title = (root, top) => { let best = '', size = 0; const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT); for (let n; n = w.nextNode();) { const s = n.data.trim(), r = s && rect(n.parentElement), c = r && getComputedStyle(n.parentElement); if (!r || !r.w || !r.h || r.x < 100 || r.x > 560 || (top && (r.y > 62 || r.y < 0)) || c.visibility === 'hidden') continue; if (!top) return s; const q = parseFloat(c.fontSize); if (q > size) { size = q; best = s } } return best }
  const flat = s => s.replace(/\s+/g, ' ').replace(/\d[\d.:]*/g, '#')
  const see = () => { const s = SIM.state(), c = cover(), page = UI.page + (UI.sub ? '/' + UI.sub : ''); return { page: page + ' ' + (/^(1|16)$/.test(page) ? 'Home' : flat(title(screen, true))), ask: c ? flat(title(c.parentElement, false) || '?') : '', state: (s.busy || UI.trial || (UI.work && !s.print) || UI.page === 42 ? 'busy ' : '') + (s.print ? s.print.state : 'idle') + (UI.host.isError ? ' error' : '') } }
  const touch = async e => {
    const r = rect(e), x = r.x + r.w / 2, y = r.y + r.h / 2
    if (y > 0 && y < 478) SIM.touch(x, y)
    else { const b = e.getBoundingClientRect(), o = { clientX: b.x + b.width / 2, clientY: b.y + b.height / 2, bubbles: true, cancelable: true, pointerId: 1, isPrimary: true, button: 0, buttons: 1, pointerType: 'touch' }; e.dispatchEvent(new PointerEvent('pointerdown', o)); await SIM.wait(.1); e.dispatchEvent(new PointerEvent('pointerup', { ...o, buttons: 0 })); e.dispatchEvent(new MouseEvent('click', o)) }        // lower in a list
    await SIM.wait(.8)
  }
  const back = () => { const t = at(143, 47), r = t && rect(t); return r && Math.abs(r.x - 108) < 3 && Math.abs(r.y - 12) < 3 && Math.abs(r.w - 70) < 2 ? t : null }
  const list = () => { const c = cover(), b = back(), home = /Home$/.test(see().page), l = []; all().forEach(e => { const r = rect(e); if (e === b || r.w < 9 || r.h < 9 || r.w * r.h > 160000 || r.x < (c || home ? 0 : 100) || r.x > 854 || (c && !c.parentElement.contains(e))) return; if (r.y >= 0 && r.y + r.h / 2 < 478 && at(r.x + r.w / 2, r.y + r.h / 2) !== e) return; l.push({ e, label: (e.parentElement.innerText || '').replace(/\s+/g, ' ').trim().slice(0, 40), size: Math.round(r.w) + 'x' + Math.round(r.h) }) }); l.forEach((t, k) => { t.n = l.slice(0, k).filter(u => u.label === t.label && u.size === t.size).length }); return l }
  // The same button in another copy of the page: by its words, its size, and its place among equal ones
  const find = t => (list().find(u => u.label === t.label && u.size === t.size && u.n === t.n) || {}).e
  const shut = async () => { for (let k = 0; k < 3 && cover(); k++) { const t = list().find(t => /^(Cancel|Stay|Close|Keep|No|Later)$/i.test(t.label)); if (!t) return false; await touch(t.e) } return !cover() }
  window.NAV = {
    see, shut, list: () => list().map(({ label, size, n }) => ({ label, size, n })),
    async open(way) { if (!await shut()) return null; hold(() => UI.go(1, SIM.state().print ? 16 : 1)); await SIM.wait(.8); for (const t of way) { const e = find(t); if (!e) return null; await touch(e) } return see() },
    async link(t) { const e = find(t); if (!e) return null; await touch(e); const to = see(); if (to.ask) return { to, back: null }; const b = back(); if (!b) return { to, back: null }; await touch(b); return { to, back: see() } },
    async backs() { const l = []; for (let b; l.length < 12 && !cover() && (b = back());) { await touch(b); l.push(see().page) } return { l, ends: !back(), state: see().state } },
    async menu(m) { const t = at(50, 53 + 94 * m); if (!t || rect(t).w > 99) return null; await touch(t); return see() }
  }
}
const fresh = async state => {
  const c = await browser.createBrowserContext(), p = await c.newPage(); await p.setViewport({ width: 1100, height: 800 }); p.on('pageerror', e => fault('Error in a page: ' + e.message)); p.end = () => c.close()
  await p.goto(`http://127.0.0.1:${server.address().port}/`); await p.waitForFunction('window.SIM_READY'); await p.evaluate(inside)
  const ok = await p.evaluate(async state => { await SIM.wait(5); if (state === 'idle') return true; hold(() => client.startPrint()); if (!await SIM.until(() => { const x = SIM.state().print; return x && !x.starting }, 2500)) return false; await SIM.wait(30); if (state !== 'paused') return true; hold(() => client.pausePrint()); const y = await SIM.until(() => (SIM.state().print || {}).state === 'paused', 60); await SIM.wait(10); return y }, state)
  if (!ok) throw new Error('The simulated print does not start'); return p
}
const MENU = ['Home', 'Filament', 'Control', 'Tools', 'Settings'], opens = [/^(1|16|18) /, /^3 /, /^2 /, /\/tools /, /^4 /], isMenu = p => opens.some(o => o.test(p))
const RUNS = /Finishes at|left$|steps passed|software|Starting again|Resetting/       // a job that runs: no more touches there
const places = new Map(), queue = [], asked = new Set(), name = s => s.page + (s.ask ? ' [' + s.ask + ']' : ''), without = p => p.replace(/^\S+ /, '') || p
for (const state of STATES) { const n = { state, at: null, way: [], from: [] }; queue.push(n) }
const pages = {}, count = {}; let active = 0, touches = 0
async function worker(k) {
  let p, state = ''
  const need = async s => { if (p && state === s) return; if (p) await p.end(); p = null; p = await fresh(s); state = s }
  const again = async () => { for (const f of await p.evaluate(() => LOG)) fault('Error in a page: ' + f); const s = state; await p.end(); p = null; await need(s) }
  const reach = async n => { for (let t = 0; t < 2; t++) { const s = await p.evaluate(w => NAV.open(w), n.way); if (s && s.state === state && (!n.at || (s.page === n.at.page && s.ask === n.at.ask))) return s; await again() } return null }
  await new Promise(r => setTimeout(r, k * 300))
  while ((queue.length || active) && !late()) {
    let i = queue.findIndex(n => n.state === state); if (i < 0) i = 0
    const n = queue.splice(i, 1)[0]; if (!n) { await new Promise(r => setTimeout(r, 100)); continue }
    active++
    try {
      await need(n.state); let here = await reach(n); if (!here) continue
      if (!n.at) { n.at = here; places.set(n.state + name(here), n) }
      const id = n.state + ': ' + n.from.concat(name(here)).join(' > '); (pages[n.state] ??= new Set()).add(here.page)
      const list = await p.evaluate(() => NAV.list())
      if (!here.ask) {
        let b = await p.evaluate(() => NAV.backs())
        // The print can pause or end by itself between two touches, and its page then comes up. That says nothing about Back: once more, with a new print
        if (b.state !== state) { await again(); if (await reach(n)) b = await p.evaluate(() => NAV.backs()) }
        if (b.state === state && (!b.ends || (b.l.length && !isMenu(b.l.at(-1))))) fault(`Back never ends at the menu: ${here.page}`, id + ', then ' + b.l.join(', '))
        const m = (count[n.state] = (count[n.state] || 0) + 1) % 5; if (await reach(n)) { const r = await p.evaluate(m => NAV.menu(m), m); if (r && !r.ask && r.state === state && !opens[m].test(r.page)) fault(`${here.page}: ${MENU[m]} in the menu opens ${r.page}`, id) }
        here = await reach(n); if (!here) continue
      } else if (list.length > 30) continue
      const same = {}
      for (const t of list) {
        if (late()) break
        if (Object.entries(same).some(([z, c]) => c > 1 && z.startsWith(t.size + ' '))) continue        // more lines of one list
        if (!here && !(here = await reach(n))) break
        let r = await p.evaluate(t => NAV.link(t), t); touches++
        if (r && r.back && r.to.state === state && r.back.state !== state) { await again(); r = await reach(n) && await p.evaluate(t => NAV.link(t), t); if (r && r.back && r.back.state !== state) r = null }
        if (!r) { here = null; continue }
        const to = r.to, stays = to.page === n.at.page
        if (to.state === state && !stays && !to.ask) {
          const ways = n.from.map(x => x.replace(/ \[.*/, '')), returns = ways.includes(to.page)        // the button itself goes back
          if (r.back === null) { if (!isMenu(to.page) && !returns) fault(`${to.page} has no Back button`, `${id}, touch "${t.label}"`) }
          else if (!returns && r.back.page !== n.at.page && !(/^17 /.test(to.page) && /Home$/.test(r.back.page)) && !(ways.includes(r.back.page) && r.back.page.split(' ')[0] === n.at.page.split(' ')[0]))
            fault(`${n.at.page}: "${t.label}" opens ${to.page}, but Back there opens ${r.back.page}`, id)
          same[t.size + ' ' + to.page] = (same[t.size + ' ' + to.page] || 0) + 1
        }
        const key = n.state + name(to)
        if (to.state === state && !(stays && to.ask === n.at.ask) && !places.has(key) && n.way.length < 9) {
          const q = to.ask && n.state + without(to.page) + to.ask; places.set(key, true)
          if (!q || (!RUNS.test(to.ask) && !asked.has(q))) { if (q) asked.add(q); const x = { state: n.state, at: to, way: [...n.way, t], from: [...n.from, name(n.at)] }; if (q) queue.push(x); else queue.splice(queue.findIndex(y => y.at && y.at.ask) < 0 ? queue.length : queue.findIndex(y => y.at && y.at.ask), 0, x) }
        }
        const end = r.back || to; if (!(end.state === state && end.page === n.at.page && end.ask === n.at.ask)) here = null
      }
    } catch (e) { fault('The test stopped on ' + (n.at ? name(n.at) : 'Home') + ': ' + e.message.split('\n')[0]); try { await p.end() } catch {} p = null; state = '' } finally { active-- }
  }
  if (p) { for (const f of await p.evaluate(() => LOG)) fault('Error in a page: ' + f); await p.end() }
}
await Promise.all(Array.from({ length: Math.max(2, Math.min(6, os.availableParallelism())) }, (_, k) => worker(k)))
await browser.close(); server.close()
for (const s of STATES) { const n = pages[s] ? pages[s].size : 0; console.log(`${s}: ${n} pages`); if (n < LEAST[s]) fault(`Only ${n} pages opened (${s}). At least ${LEAST[s]} are expected`) }
console.log(`${touches} touches in ${Math.round((Date.now() - began) / 1000)} s` + (queue.length ? `. Out of time: ${queue.length} pages and questions not touched: ${queue.map(n => n.state + ' ' + name(n.at)).join(', ')}` : ', all links touched'))
if (faults.size) { console.error(`\n${faults.size} faults`); for (const [f, how] of faults) console.error('- ' + f + (how ? '\n    ' + how : '')); process.exit(1) }
console.log('No faults')
