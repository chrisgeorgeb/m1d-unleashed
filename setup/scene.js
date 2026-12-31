// The moving drawing of a tool change, from the project page. drawing(svg) starts it, and it
// stops by itself when the svg is no longer on the page.
//
// This file may be distributed under the terms of the GNU GPLv3 license.
const drawing = (() => {
const NS = 'http://www.w3.org/2000/svg', O = '#ff9a3c', s = '#d5dde4', f = '#2a3138', f2 = '#353e47', S = {}
const g = (b, w = 1.1) => `<g fill="none" stroke="${s}" stroke-width="${w}" stroke-linejoin="round" stroke-linecap="round">${b}</g>`
  const thin = b => g(b, .6), R = (x, y, w, h, r = 1, k = f) => `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${k}"/>`
  const C = 'M12 15h52l4 6v62l-6.500 17.500h-47L8 83V21z', line = (n, x0, dx, y1, y2) => Array.from({ length: n }, (_, i) => `<path d="M${x0 + i * dx} ${y1}V${y2}"/>`).join('')
  const cover = g(`${R(34, 0, 8, 8)}${R(15, 6, 46, 11, 1.5)}<path d="${C}" fill="${f}"/><path d="M27.500 21L30 7h16l2.500 14z" fill="${f}"/>`) + thin(`<path d="M8 21h60M8 83h60M15.500 100.500L19 83M60.500 100.500L57 83"/>${Array.from({ length: 11 }, (_, i) => { const xa = 17.5 + (i - 3) * 6.2 - 5, t0 = Math.max(0, 17.5 - xa), t1 = Math.min(38, 58.5 - xa); return t1 - t0 > 5 ? `<path d="M${xa + t0} ${69 - t0 * .95}L${xa + t1} ${69 - t1 * .95}"/>` : '' }).join('')}`)
  const tip = on => g(`${R(21, 100, 34, 6)}<rect x="26" y="106" width="24" height="6" rx="1" fill="${on ? O : f}" ${on ? `stroke="${O}"` : ''}/><path d="M31 112h14v3l-5.500 7.500h-3L31 115z" fill="${f}"/>`)
  for (const on of [0, 1]) { const e = on ? '-on' : ''; S['head' + e] = [76, 124, tip(on) + cover]
    S['tool' + e] = [76, 124, g(`${R(34, 0, 8, 14, 0)}${R(32, 12, 12, 13)}<path d="M29 24h18l13 12v31l-6 5H22l-6-5V36z" fill="${f}"/>${R(16, 50, 44, 14, 1.5, f2)}<circle cx="27.500" cy="57" r="5" fill="${f}"/><circle cx="48.500" cy="57" r="5" fill="${f}"/>${R(29, 72, 18, 9)}<rect x="25" y="81" width="26" height="22" rx="2" fill="${on ? O : f}" ${on ? `stroke="${O}"` : ''}/><path d="M31 103h14v4l-5.500 12h-3L31 107z" fill="${f}"/>`) + thin(`${[38, 41, 44, 47].map(y => `<path d="M17 ${y}h42"/>`).join('')}<circle cx="27.500" cy="57" r="2"/><circle cx="48.500" cy="57" r="2"/><path d="M29 75h18M29 78h18"/>`)] }
  S['head-empty'] = [76, 124, cover]
  S.beam = [460, 26, g(`${R(6, 2, 448, 20)}${R(1, 1, 12, 22, 1.5, f2)}${R(447, 1, 12, 22, 1.5, f2)}`) + thin(`<path d="M13 8.500h434M13 15.500h434"/>${Array.from({ length: 18 }, (_, i) => `<circle cx="${19 + i * 24.8}" cy="12" r="1.500"/>`).join('')}${line(109, 14, 4, 2, 4.5)}${line(109, 14, 4, 19.5, 22)}`)]
  S.sled = [92, 40, g(`${R(1, 5, 90, 29, 3, f2)}`) + thin(`${R(18, 10, 56, 19, 1)}${[[9, 11], [9, 28], [83, 11], [83, 28]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r="2.600"/>`).join('')}`)]
  S.dock = [58, 40, g(`${R(1, 1, 56, 13, 1.5, f2)}${R(4, 14, 7, 22, 1)}${R(47, 14, 7, 22, 1)}`) + thin(R(13, 4, 32, 7)) + '<circle cx="29" cy="7.500" r="1.800" fill="#3fcf8c"/>']
  S.bedside = [380, 30, g(`${R(1, 1, 378, 4)}${R(6, 5, 368, 13, 1, f2)}${[40, 190, 340].map(x => R(x - 6, 18, 12, 9)).join('')}`) + thin('<path d="M6 9h368"/>')]
  S.stage = [500, 236, thin(Array.from({ length: 24 }, (_, i) => `<path d="M${i * 22 - 3} 0V236" stroke-opacity=".09"/>`).join('') + Array.from({ length: 11 }, (_, i) => `<path d="M0 ${8 + i * 22}H500" stroke-opacity=".09"/>`).join(''))]
// One symbol for each drawing
const need = Object.keys(S)
const lib = document.createElementNS(NS, 'svg'); lib.setAttribute('width', 0); lib.setAttribute('height', 0); lib.setAttribute('aria-hidden', 'true'); lib.style.position = 'absolute'
lib.innerHTML = need.map(n => `<symbol id="s-${n}" viewBox="0 0 ${S[n][0]} ${S[n][1]}" preserveAspectRatio="none">${S[n][2]}</symbol>`).join(''); document.body.append(lib)
const clamp = x => x < 0 ? 0 : x > 1 ? 1 : x, mix = (a, b, k) => a + (b - a) * k
const step = (c, a, b) => { const x = clamp((c - a) / (b - a)); return x * x * (3 - 2 * x) }
const pulse = (c, a, b, k) => step(c, a, a + k) * (1 - step(c, b - k, b))
const el = (p, n, o = {}) => { const e = document.createElementNS(NS, n); set(e, o); p.append(e); return e }
const set = (e, o) => { for (const k in o) { const v = typeof o[k] === 'number' ? Math.round(o[k] * 100) / 100 : o[k]; if (e['_' + k] !== v) { e['_' + k] = v; e.setAttribute(k, v) } } }
const pic = (p, n, x, y, w, h, o = {}) => el(p, 'use', { href: '#s-' + n, x, y, width: w, height: h, ...o })
const box = (p, x, y, w, h, fill, rx = 2, o = {}) => el(p, 'rect', { x, y, width: w, height: h, rx, fill, ...o })
// A toolhead: cold and hot drawing on top of each other
const head = (p, k, name = 'head') => { const g = el(p, 'g'); pic(g, name, 0, 0, 76 * k, 124 * k); const on = pic(g, name + '-on', 0, 0, 76 * k, 124 * k, { opacity: 0 })
  return (x, y, lit = 0, show = 1, z = 1) => { set(g, { transform: `translate(${x.toFixed(1)} ${y.toFixed(1)}) scale(${z.toFixed(3)})`, opacity: show }); set(on, { opacity: lit }) } }

const docks = p => { const at = n => 54 + n * 78.4, tools = []; pic(p, 'bedside', 60, 204, 380, 26)
  for (let i = 0; i < 6; i++) pic(p, 'dock', at(i) - 31, 4, 62, 43)
  for (let i = 0; i < 6; i++) { tools[i] = head(p, .68, 'tool'); tools[i](at(i) - 26, 14) }
  const beam = pic(p, 'beam', 0, 106, 500, 25), sled = pic(p, 'sled', 0, 0, 80, 35), bare = pic(p, 'head-empty', 0, 0, 52, 84), full = head(p, .68)
  return (x, up, held) => { const y = 14 + 88 * (1 - up); set(beam, { y: y + 4 }); set(sled, { x: x - 40, y: y - 1 }); set(bare, { x: x - 26, y, opacity: held < 0 ? 1 : 0 }); full(x - 26, y, held < 0 ? 0 : 1, held < 0 ? 0 : 1)
    for (let i = 0; i < 6; i++) tools[i](at(i) - 26, 14, 0, held === i ? 0 : 1) } }
const change = (time, parts, extra = 0) => p => { const draw = docks(p), all = parts.reduce((a, x) => a + x[0], 0), k = time / all
  return t => { t %= 63.2; const turn = Math.floor(t / (time + extra)), c = Math.min(time, t - turn * (time + extra)) / k, was = turn * 5 % 6, now = (turn + 1) * 5 % 6, at = n => 54 + n * 78.4
    const m = {}; let e = 0, x = 250, n = 0
    for (const [d, w] of parts) { if (w) m[w === 'up' || w === 'down' ? w + (w === 'up' ? ++n : n) : w] = step(c, e, e + d); e += d }
    x = mix(mix(mix(250, at(was), m.to), at(now), m.go), 250, m.back)
    draw(x, m.up1 - m.down1 + m.up2 - m.down2, m.down1 === 0 ? was : m.down2 > 0 ? now : -1) } }
const scene = change(4.6, [[.62, 'to'], [.42, 'up'], [.3, ''], [.42, 'down'], [.62, 'go'], [.42, 'up'], [.3, ''], [.42, 'down'], [.62, 'back']], .8)
return svg => {
  svg.setAttribute('viewBox', '0 0 500 236'); pic(svg, 'stage', 0, 0, 500, 236); const draw = scene(svg); let t = 0, last = performance.now(); draw(0)
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return
  const frame = now => { if (!svg.isConnected) return; t += Math.min(.1, (now - last) / 1000); last = now; draw(t); requestAnimationFrame(frame) }
  requestAnimationFrame(frame)
}
})()
