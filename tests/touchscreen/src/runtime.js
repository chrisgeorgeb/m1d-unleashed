// A small reader for the touchscreen pages: it runs the compiled QML in a web page.
// Values know what they were computed from, so a change goes on to everything that uses it.
let NOW = null, DEPTH = 0, STAMP = 0
const EAGER = [], DRAW = new Set()
const LOG = []
function trouble(e, where) { const m = where + ' ' + (e && e.message || e); if (LOG.length < 400 && !LOG.includes(m)) { LOG.push(m); if (window.SHOW_FAULTS) console.log('fault', m, e && e.stack ? e.stack.split('\n').slice(1, 4).join(' ') : '') } }

class Cell {
  constructor(value, cast) { this.v = value; this.cast = cast; this.fn = null; this.deps = null; this.users = new Set(); this.dirty = false; this.ver = 1; this.watch = null; this.draw = false; this.busy = false }
  get() { if (NOW && NOW !== this) { NOW.deps.set(this, 0); this.users.add(NOW) } if (this.dirty) this.renew(); if (NOW && NOW !== this) NOW.deps.set(this, this.ver); return this.v }
  peek() { const n = NOW; NOW = null; try { return this.get() } finally { NOW = n } }
  renew() {
    if (this.busy) return
    if (this.deps && this.deps.size) {      // only if something it uses is really different
      let same = true; this.busy = true
      for (const [d, ver] of this.deps) { if (d.dirty) { const n = NOW; NOW = null; d.renew(); NOW = n } if (d.ver !== ver) { same = false; break } }
      this.busy = false
      if (same) { this.dirty = false; return }
    }
    this.run()
  }
  run() {
    if (this.deps) for (const d of this.deps.keys()) d.users.delete(this)
    this.deps = new Map(); this.dirty = false; this.busy = true
    const n = NOW; NOW = this; let v = this.v, ok = true
    try { v = this.fn() } catch (e) { ok = false; trouble(e, this.name || '') } finally { NOW = n; this.busy = false }
    if (ok) this.take(v)
  }
  take(v) { if (this.cast) { v = this.cast(v); if (v === undefined) return false } if (Object.is(v, this.v)) return false; this.v = v; this.ver++; return true }
  bind(fn) { this.unbind(); this.fn = fn; this.mark(true) }
  unbind() { if (this.deps) for (const d of this.deps.keys()) d.users.delete(this); this.deps = null; this.fn = null; this.dirty = false }
  set(v) { if (this.fn) this.unbind(); if (this.take(v)) { this.spread(); if (this.watch) EAGER.push(this) ; settle() } }
  mark(self) { if (this.dirty) return; this.dirty = true; if (this.draw) DRAW.add(this); else if (this.watch) EAGER.push(this); this.spread() }
  spread() { for (const u of this.users) u.mark() }
  onChange(f) { if (!this.watch) { this.watch = []; this.seen = this.fn ? NaN : this.ver; if (this.dirty || this.fn) EAGER.push(this) } this.watch.push(f) }
}
function settle() {        // handlers run at once, also inside another handler, as in QML
  if (DEPTH || NOW) return
  for (let n = 0; EAGER.length; n++) {
    if (n > 200000) { trouble('too many changes', ''); EAGER.length = 0; break }
    const c = EAGER.shift(); if (c.gone) continue
    if (c.dirty) c.renew()
    if (c.seen === undefined || c.seen !== c.ver) { const first = c.seen !== c.seen; c.seen = c.ver; if (first && Object.is(c.v, c.first)) continue; for (const f of c.watch.slice()) f() }
  }
  if (DRAW.size) plan()
}
let planned = false
function plan() { if (!planned) { planned = true; queueMicrotask(paint) } }
function paint() { planned = false; let n = 0; while (DRAW.size && n++ < 50) { const l = [...DRAW]; DRAW.clear(); for (const c of l) if (!c.gone && c.dirty) { const n = NOW; NOW = null; c.renew(); NOW = n } } }
function hold(f) { DEPTH++; try { return f() } finally { DEPTH--; settle() } }
function effect(o, f) { const c = new Cell(); c.name = o.$line; c.fn = f; c.draw = true; c.dirty = true; DRAW.add(c); o.$own.push(c); return c }

// ---- types of values
const CAST = { int: v => v === undefined || v === null ? undefined : Math.trunc(Number(v)) || 0, real: v => v === undefined || v === null ? undefined : Number(v), double: v => v === undefined ? undefined : Number(v), string: v => v === undefined || v === null ? undefined : String(v), bool: v => !!v, color: v => v === undefined || v === null ? undefined : String(v), var: v => v === undefined ? null : v }
const START = { int: 0, real: 0, double: 0, string: '', bool: false, color: '#000000', var: null, url: '' }
CAST.var = undefined; START.var = undefined; CAST.url = CAST.string
function rgbaOf(s) {
  s = String(s); let m
  if (s === 'transparent' || s === '') return [0, 0, 0, 0]
  if (m = /^#([0-9a-f]{3})$/i.exec(s)) return [...m[1]].map(c => parseInt(c + c, 16) / 255).concat(1)
  if (m = /^#([0-9a-f]{6})$/i.exec(s)) return [0, 2, 4].map(i => parseInt(m[1].substr(i, 2), 16) / 255).concat(1)
  if (m = /^#([0-9a-f]{8})$/i.exec(s)) { const a = [0, 2, 4, 6].map(i => parseInt(m[1].substr(i, 2), 16) / 255); return [a[1], a[2], a[3], a[0]] }
  return ({ white: [1, 1, 1, 1], black: [0, 0, 0, 1], red: [1, 0, 0, 1] })[s] || [0, 0, 0, 1]
}
const css = s => { const c = rgbaOf(s); return c[3] === 1 ? `rgb(${c.slice(0, 3).map(x => Math.round(x * 255)).join(',')})` : `rgba(${c.slice(0, 3).map(x => Math.round(x * 255)).join(',')},${+c[3].toFixed(3)})` }
const hex = (r, g, b, a = 1) => '#' + (a < 1 ? [a, r, g, b] : [r, g, b]).map(x => Math.round(Math.max(0, Math.min(1, x)) * 255).toString(16).padStart(2, '0')).join('')
function hsv(s) { const [r, g, b] = rgbaOf(s), M = Math.max(r, g, b), m = Math.min(r, g, b), d = M - m; return [d ? ((M === r ? (g - b) / d + 6 : M === g ? (b - r) / d + 2 : (r - g) / d + 4) % 6) / 6 : -1, M ? d / M : 0, M] }
;['r', 'g', 'b', 'a'].forEach((k, i) => Object.defineProperty(String.prototype, k, { get() { return rgbaOf(this)[i] }, configurable: true }))
;['hsvHue', 'hsvSaturation', 'hsvValue'].forEach((k, i) => Object.defineProperty(String.prototype, k, { get() { return hsv(this)[i] }, configurable: true }))
const Qt = { LeftToRight: 0, RightToLeft: 1,
  AlignLeft: 1, AlignRight: 2, AlignHCenter: 4, AlignTop: 32, AlignBottom: 64, AlignVCenter: 128, Horizontal: 1, Vertical: 2, LeftButton: 1,
  rgba: (r, g, b, a) => hex(r, g, b, a),
  hsva(h, s, v, a) { h = ((h % 1) + 1) % 1 * 6; const i = Math.floor(h), f = h - i, p = v * (1 - s), q = v * (1 - f * s), t = v * (1 - (1 - f) * s); return hex(...[[v, t, p], [q, v, p], [p, v, t], [p, q, v], [t, p, v], [v, p, q]][i % 6], a) },
  darker(c, k = 2) { const [h, s, v] = hsv(c); return Qt.hsva(Math.max(0, h), s, v / k, 1) },
  lighter(c, k = 1.5) { return Qt.darker(c, 1 / k) },
  callLater(f, ...a) { setTimeout(() => f(...a), 0) },
  formatDate(d, f) { const M = 'January February March April May June July August September October November December'.split(' '), D = 'Sunday Monday Tuesday Wednesday Thursday Friday Saturday'.split(' '); return f.replace(/yyyy|MMMM|MMM|MM|M|dddd|ddd|dd|d/g, x => ({ yyyy: d.getFullYear(), MMMM: M[d.getMonth()], MMM: M[d.getMonth()].slice(0, 3), MM: ('0' + (d.getMonth() + 1)).slice(-2), M: d.getMonth() + 1, dddd: D[d.getDay()], ddd: D[d.getDay()].slice(0, 3), dd: ('0' + d.getDate()).slice(-2), d: d.getDate() })[x]) },
  binding: f => ({ $bind: f }), createComponent: () => null, resolvedUrl: u => u, openUrlExternally() {},
}
Qt.formatTime = Qt.formatDateTime = Qt.formatDate

// ---- names: the ids of a file, the object itself, the file's own object, then the file that uses it
class Ctx { constructor(up, file) { this.up = up; this.file = file; this.ids = {}; this.root = null; this.cells = null } }
const GLOBAL = Object.create(null)
function scope(o, ctx, extra) {
  const memo = new Map()
  const where = name => {
    let w = memo.get(name); if (w) return w
    if (extra && name in extra) w = [extra, 0]
    else {
      for (let c = ctx, first = true; c && !w; c = c.up, first = false) {
        if (c.ids[name] !== undefined) w = [c.ids, 0]
        else if (c.cells && c.cells[name]) w = [c.cells, 1]
        else if (first && o && name in o) w = [o, 0]
        else if (c.imports && c.imports[name]) w = [c.imports, 0]
        else if (c.root && name in c.root) w = [c.root, 0]
      }
      if (!w && name in GLOBAL) w = [GLOBAL, 0]
    }
    if (!w) return null
    memo.set(name, w); return w
  }
  return new Proxy(Object.create(null), {
    get(_, name) { if (typeof name === 'symbol') return undefined; const w = where(name); if (!w) { trouble('unknown name ' + name, (o && o.$line) || ''); return undefined } return w[1] ? w[0][name].get() : w[0][name] },
    set(_, name, v) { const w = where(name); if (!w) { trouble('cannot set ' + name, (o && o.$line) || ''); return true } w[0][name] = v; return true },
    has: () => true,
  })
}

// ---- objects
const camel = s => s.charAt(0).toUpperCase() + s.slice(1)
class QObj {
  constructor() { this.$c = Object.create(null); this.$own = []; this.$sig = Object.create(null); this.$kids = [] }
  $cell(name) { let c = this.$c[name]; if (!c) { const d = this.constructor.$props[name]; c = this.$c[name] = new Cell(typeof d[1] === 'function' ? d[1]() : d[1], d[0] ? CAST[d[0]] : undefined); c.name = (this.$line || '') + ' ' + name; if (d[2]) { c.fn = d[2].bind(this); c.dirty = true } } return c }
  $signal(name, params) { const list = []; const f = (...a) => { for (const h of list.slice()) { try { h(...a) } catch (e) { trouble(e, (this.$line || '') + ' ' + name) } } settle() }; f.list = list; f.params = params || []; f.connect = h => list.push(h); f.disconnect = h => { const i = list.indexOf(h); if (i >= 0) list.splice(i, 1) }; this.$sig[name] = f; Object.defineProperty(this, name, { value: f, configurable: true, writable: true }); return f }
  $addProp(name, kind, value) { const c = this.$c[name] = new Cell(value !== undefined ? value : START[kind], CAST[kind]); c.first = START[kind]; c.name = (this.$line || '') + ' ' + name; Object.defineProperty(this, name, { get: () => c.get(), set: v => c.set(v), configurable: true, enumerable: true }); if (!(name + 'Changed' in this)) Object.defineProperty(this, name + 'Changed', { value: () => { c.ver++; c.spread(); if (c.watch) EAGER.push(c); settle() }, configurable: true }); return c }
  destroy() { if (this.$gone) return; this.$gone = true; for (const k of this.$kids.slice()) k.destroy && k.destroy(); for (const c of this.$own) { c.gone = true; c.unbind() } for (const k in this.$c) { const c = this.$c[k]; c.gone = true; c.unbind() } if (this.$leave) this.$leave() }
  $complete() {}
  $hear(name, f) {        // name of a signal, or of a property that changes
    const m = /^(.*)Changed$/.exec(name)
    if (this.$sig[name]) { this.$sig[name].list.push(f); return this.$sig[name].params }
    if (m) { const p = m[1]; const c = this.$c[p] || (this.constructor.$props[p] && this.$cell(p)); if (c) { if (!('first' in c)) c.first = START[c.kind] ?? c.v; c.onChange(f); return [] } const up = m[1].charAt(0).toUpperCase() === m[1].charAt(0) ? null : this.$c[camel(p)]; if (up) { up.onChange(f); return [] } }
    return null
  }
}
QObj.$props = {}
function props(cls, table) {        // name: [kind, start, computed]
  cls.$props = Object.assign(Object.create(null), Object.getPrototypeOf(cls).$props, Object.prototype.hasOwnProperty.call(cls, '$props') ? cls.$props : null, table)
  for (const n in table) if (!n.includes('.')) Object.defineProperty(cls.prototype, n, { get() { return this.$cell(n).get() }, set(v) { this.$cell(n).set(v) }, configurable: true })
}
function group(cls, name, keys) {   // font.family and so on
  const table = {}; for (const k in keys) table[name + '.' + k] = keys[k]
  props(cls, table)
  Object.defineProperty(cls.prototype, name, { get() { const o = this; if (!o['$g' + name]) { const g = {}; for (const k in keys) Object.defineProperty(g, k, { get: () => o.$cell(name + '.' + k).get(), set: v => o.$cell(name + '.' + k).set(v) }); Object.defineProperty(o, '$g' + name, { value: g }) } return o['$g' + name] }, configurable: true })
}
const computed = f => [null, undefined, f]

const lineOf = (o, edge) => ({ o, edge })
class Item extends QObj {
  constructor() { super(); this.$list = new Cell([]); this.$line = '' }
  $makeEl() { const e = document.createElement('div'); e.className = 'q'; return e }
  $start() { this.$el = this.$makeEl(); this.$inner = this.$el; this.$el.$o = this }
  get children() { return this.$list.get() }
  get left() { return lineOf(this, 0) } get right() { return lineOf(this, 1) } get horizontalCenter() { return lineOf(this, .5) }
  get top() { return lineOf(this, 0) } get bottom() { return lineOf(this, 1) } get verticalCenter() { return lineOf(this, .5) }
  $add(k, after) {
    this.$kids.push(k); k.$parent = this
    if (!(k instanceof Item)) return
    k.$cell('parent').set(this)
    const l = this.$list.peek().slice(); const i = after ? l.indexOf(after) : -1; const box = this.$inner
    if (after) { let j = i + 1; while (j < l.length && l[j].$madeBy === after && l[j] !== k) j++; const next = l[j]; l.splice(j, 0, k); box.insertBefore(k.$el, next ? next.$el : null) } else { l.push(k); box.appendChild(k.$el) }
    this.$list.set(l)
  }
  $drop(k) { this.$kids = this.$kids.filter(x => x !== k); this.$list.set(this.$list.peek().filter(x => x !== k)); if (k.$el) k.$el.remove() }
  $leave() { if (this.$parent && !this.$parent.$gone) this.$parent.$drop(this) }
  $sideX(l) { const p = this.parent; return (l.o === p ? 0 : l.o.x) + l.edge * l.o.width }
  $sideY(l) { const p = this.parent; return (l.o === p ? 0 : l.o.y) + l.edge * l.o.height }
  $a(n) { return this.$c['anchors.' + n] ? this.$c['anchors.' + n].get() : undefined }
  $am(n) { const v = this.$c['anchors.' + n]; if (v && (v.fn || v.set1)) return v.get(); const m = this.$c['anchors.margins']; return m ? m.get() || 0 : 0 }
  $complete() {
    const s = this.$el.style
    effect(this, () => { s.display = this.$cell('visible').get() ? '' : 'none' })
    effect(this, () => { if (!this.visible) return; s.left = this.x + 'px'; s.top = this.y + 'px'; s.width = Math.max(0, this.width) + 'px'; s.height = Math.max(0, this.height) + 'px' })
    if (this.$c.opacity) effect(this, () => { s.opacity = this.opacity })
    if (this.$c.z) effect(this, () => { s.zIndex = this.z })
    if (this.$c.clip) effect(this, () => { s.clipPath = this.clip ? 'inset(0)' : '' })
    if (this.$c.rotation || this.$c.scale || this instanceof Img) effect(this, () => { s.transform = (this.rotation ? `rotate(${this.rotation}deg)` : '') + (this.scale !== 1 ? ` scale(${this.scale})` : '') })
    if (this.$c.transformOrigin) effect(this, () => { s.transformOrigin = ['0 0', '50% 0', '100% 0', '0 50%', '50% 50%', '100% 50%', '0 100%', '50% 100%', '100% 100%'][this.transformOrigin] || '50% 50%' })
  }
  childAt(x, y) { return this.children.slice().reverse().find(c => c.visible && x >= c.x && x < c.x + c.width && y >= c.y && y < c.y + c.height) || null }
  mapToItem(o, x, y) { const a = placeOf(this), b = o ? placeOf(o) : [0, 0]; if (x && typeof x === 'object') { y = x.y; x = x.x } return { x: x + a[0] - b[0], y: y + a[1] - b[1] } }
  mapFromItem(o, x, y) { const a = placeOf(this), b = o ? placeOf(o) : [0, 0]; return { x: x + b[0] - a[0], y: y + b[1] - a[1] } }
  forceActiveFocus() {}
}
function placeOf(i) { let x = 0, y = 0; const n = NOW; NOW = null; for (; i; i = i.parent) { x += i.x; y += i.y; const p = i.parent; if (p && p.$flick) { x -= p.contentX; y -= p.contentY } } NOW = n; return [x, y] }
const F = () => 0
props(Item, {
  parent: [null, null], z: ['real', 0], opacity: ['real', 1], clip: ['bool', false], rotation: ['real', 0], scale: ['real', 1], transformOrigin: ['int', 4], smooth: ['bool', true], objectName: ['string', ''], focus: ['bool', false], antialiasing: ['bool', true],
  ownVisible: ['bool', true], ownEnabled: ['bool', true], ownX: ['real', 0], ownY: ['real', 0], ownWidth: ['real', undefined], ownHeight: ['real', undefined],
  visible: computed(function () { const p = this.parent; return this.ownVisible && (!p || p.visible) }),
  enabled: computed(function () { const p = this.parent; return this.ownEnabled && (!p || p.enabled) }),
  implicitWidth: ['real', 0, F], implicitHeight: ['real', 0, F],
  width: computed(function () { const f = this.$a('fill'); if (f) return f.width - this.$am('leftMargin') - this.$am('rightMargin'); const l = this.$a('left'), r = this.$a('right'); if (l && r) return this.$sideX(r) - this.$am('rightMargin') - this.$sideX(l) - this.$am('leftMargin'); const w = this.ownWidth; return w === undefined ? this.implicitWidth : w }),
  height: computed(function () { const f = this.$a('fill'); if (f) return f.height - this.$am('topMargin') - this.$am('bottomMargin'); const l = this.$a('top'), r = this.$a('bottom'); if (l && r) return this.$sideY(r) - this.$am('bottomMargin') - this.$sideY(l) - this.$am('topMargin'); const w = this.ownHeight; return w === undefined ? this.implicitHeight : w }),
  x: computed(function () {
    const p = this.parent, f = this.$a('fill'); if (f) return (f === p ? 0 : f.x) + this.$am('leftMargin')
    const c = this.$a('centerIn'); if (c) return (c === p ? 0 : c.x) + (c.width - this.width) / 2 + (this.$a('horizontalCenterOffset') || 0)
    let l; if (l = this.$a('left')) return this.$sideX(l) + this.$am('leftMargin')
    if (l = this.$a('right')) return this.$sideX(l) - this.$am('rightMargin') - this.width
    if (l = this.$a('horizontalCenter')) return this.$sideX(l) - this.width / 2 + (this.$a('horizontalCenterOffset') || 0)
    if (p && p.$places) { const q = p.$places.get(this); if (q && q[0] !== null) return q[0] }
    return this.ownX }),
  y: computed(function () {
    const p = this.parent, f = this.$a('fill'); if (f) return (f === p ? 0 : f.y) + this.$am('topMargin')
    const c = this.$a('centerIn'); if (c) return (c === p ? 0 : c.y) + (c.height - this.height) / 2 + (this.$a('verticalCenterOffset') || 0)
    let l; if (l = this.$a('top')) return this.$sideY(l) + this.$am('topMargin')
    if (l = this.$a('bottom')) return this.$sideY(l) - this.$am('bottomMargin') - this.height
    if (l = this.$a('verticalCenter')) return this.$sideY(l) - this.height / 2 + (this.$a('verticalCenterOffset') || 0)
    if (p && p.$places) { const q = p.$places.get(this); if (q && q[1] !== null) return q[1] }
    return this.ownY }),
})
const A = {}; for (const k of ['fill', 'centerIn', 'left', 'right', 'top', 'bottom', 'horizontalCenter', 'verticalCenter']) A[k] = [null, undefined]; for (const k of ['margins', 'leftMargin', 'rightMargin', 'topMargin', 'bottomMargin', 'horizontalCenterOffset', 'verticalCenterOffset']) A[k] = ['real', 0]
group(Item, 'anchors', A)
// Writing width writes its own value; reading gives what the anchors make of it
const OWN = { visible: 'ownVisible', enabled: 'ownEnabled', x: 'ownX', y: 'ownY', width: 'ownWidth', height: 'ownHeight' }
for (const n in OWN) { const get = Object.getOwnPropertyDescriptor(Item.prototype, n).get; Object.defineProperty(Item.prototype, n, { get, set(v) { this.$cell(OWN[n]).set(v) }, configurable: true }) }
const setCell = (o, n) => o instanceof Item && OWN[n] && !Object.prototype.hasOwnProperty.call(o, n) ? o.$cell(OWN[n]) : (o.$c[n] || o.$cell(n))

class Rect extends Item {
  $complete() {
    super.$complete(); const s = this.$el.style
    effect(this, () => {
      if (!this.visible) return
      const g = this.gradient, w = this['$c']['border.width'] ? this.border.width : this.$c['border.color'] ? 1 : 0
      if (g) s.background = `linear-gradient(${g.orientation === 1 ? 'to right' : 'to bottom'}, ${g.$kids.map(k => css(k.color) + ' ' + k.position * 100 + '%').join(', ')})`
      else s.background = css(this.color)
      s.borderRadius = Math.min(this.radius, this.width / 2, this.height / 2) + 'px'
      s.boxShadow = w > 0 ? `inset 0 0 0 ${w}px ${css(this.border.color)}` : ''
    })
  }
}
props(Rect, { color: ['color', '#ffffff'], radius: ['real', 0], gradient: [null, null] })
group(Rect, 'border', { width: ['real', 1], color: ['color', '#000000'] })

// ---- words
const pen = document.createElement('canvas').getContext('2d'), WIDE = new Map(), HIGH = new Map()
const FAMILY = 'Barlow, "Noto Sans SC", system-ui, sans-serif'
const fontOf = (w, px) => `${w} ${px}px ${FAMILY}`
const lineH = px => Math.round(px) + Math.round(px * .2)
function wide(t, w, px) { const k = w + '|' + px + '|' + t; let v = WIDE.get(k); if (v === undefined) { pen.font = fontOf(w, px); v = 0; for (const l of t.split('\n')) v = Math.max(v, pen.measureText(l).width); v = Math.ceil(v * 100) / 100; WIDE.set(k, v) } return v }
let ruler
function rows(t, w, px, width, mode) {  // how many rows the words take, and the widest
  const k = [w, px, width, mode, t].join('|'); let v = HIGH.get(k); if (v) return v
  if (!ruler) { ruler = document.createElement('div'); ruler.style.cssText = 'position:absolute;visibility:hidden;left:0;top:-9999px;white-space:pre-wrap'; document.body.appendChild(ruler) }
  ruler.style.font = fontOf(w, px); ruler.style.lineHeight = lineH(px) + 'px'; ruler.style.width = width + 'px'; ruler.style.overflowWrap = mode > 1 ? 'anywhere' : 'normal'; ruler.innerHTML = ''
  const s = document.createElement('span'); s.textContent = t; ruler.appendChild(s)
  v = [Math.max(1, Math.round(ruler.offsetHeight / lineH(px))), s.offsetWidth]; HIGH.set(k, v); return v
}
class Text extends Item {
  $start() { super.$start(); this.$words = document.createElement('div'); this.$words.className = 'w'; this.$el.appendChild(this.$words) }
  $complete() {
    super.$complete(); const s = this.$words.style
    effect(this, () => {
      if (!this.visible) return
      const t = this.text, b = this.$box, px = b.px, h = this.height
      if (this.textFormat === 2) { if (this.$words.innerHTML !== t) this.$words.innerHTML = t } else if (this.$words.textContent !== b.shown) this.$words.textContent = b.shown
      s.color = css(this.color); s.font = fontOf(b.w, px); s.lineHeight = b.line + 'px'
      const al = this.horizontalAlignment; s.textAlign = al & 4 ? 'center' : al & 2 ? 'right' : 'left'
      s.whiteSpace = b.wrap ? 'pre-wrap' : 'pre'; s.overflowWrap = this.wrapMode > 1 ? 'anywhere' : ''
      s.textOverflow = b.cut ? 'ellipsis' : ''; s.overflow = b.cut ? 'hidden' : 'visible'
      if (b.wrap && b.cut) { s.display = '-webkit-box'; s.webkitBoxOrient = 'vertical'; s.webkitLineClamp = b.rows } else { s.display = ''; s.webkitLineClamp = '' }
      s.width = this.width + 'px'
      if (!b.wrap && !b.cut && b.wide > this.width) { const d = (al & 4 ? .5 : al & 2 ? 1 : 0) * (b.wide - this.width); s.marginLeft = -d + 'px'; s.width = b.wide + 2 + 'px' } else s.marginLeft = ''
      const v = this.verticalAlignment; s.top = (v & 128 ? (h - b.high) / 2 : v & 64 ? h - b.high : 0) + 'px'
    })
  }
}
const givenWidth = o => { const c = o.$c; return !!((c.ownWidth && (c.ownWidth.fn || c.ownWidth.v !== undefined)) || c['anchors.fill'] || (c['anchors.left'] && c['anchors.right'])) }
props(Text, {
  text: ['string', ''], color: ['color', '#000000'], elide: ['int', 0], wrapMode: ['int', 0], maximumLineCount: ['int', 9999], horizontalAlignment: ['int', 1], verticalAlignment: ['int', 32], textFormat: ['int', 0], lineHeight: ['real', 1], leftPadding: ['real', 0], topPadding: ['real', 0], fontSizeMode: ['int', 0], minimumPixelSize: ['int', 12], renderType: ['int', 0], lineHeightMode: ['int', 0],
  weight: computed(function () { const m = /(\d{3})/.exec(this.font.family); return m ? +m[1] : this.font.bold ? 600 : 400 }),
  $box: computed(function () {
    const t = this.text, w = this.weight; let px = this.font.pixelSize; const given = givenWidth(this), W = given ? this.width : Infinity
    if (this.fontSizeMode && given && !this.wrapMode) while (px > this.minimumPixelSize && wide(t, w, px) > W) px--
    const line = lineH(px) * this.lineHeight, most = this.maximumLineCount
    if (this.textFormat === 2) return { w, px, line, wrap: true, cut: false, shown: '', rows: 1, high: this.$words.offsetHeight || 2000, wide: W }
    if (this.wrapMode && given) {
      const [n, wd] = rows(t, w, px, Math.max(1, W), this.wrapMode); let r = Math.min(n, most)
      if (this.elide && this.$c.ownHeight && this.ownHeight !== undefined) r = Math.min(r, Math.max(1, Math.floor((this.ownHeight + 1) / line)))
      return { w, px, line, wrap: true, cut: r < n, rows: r, high: r * line, wide: wd, shown: t }
    }
    let wd = wide(t, w, px), shown = t, cut = given && this.elide > 0 && wd > W + .5, n = t.split('\n').length
    if (cut && this.elide === 1) { let i = 1; while (i < t.length && wide('…' + t.slice(i), w, px) > W) i++; shown = '…' + t.slice(i); cut = false; wd = wide(shown, w, px) }
    return { w, px, line, wrap: false, cut, rows: Math.min(n, most), high: Math.min(n, most) * line, wide: cut ? W : wd, shown }
  }),
  implicitWidth: ['real', 0, function () { const t = this.text; return t === '' ? 0 : wide(t, this.weight, this.font.pixelSize) + this.leftPadding }],
  implicitHeight: ['real', 0, function () { return this.$box.high }],
  contentWidth: computed(function () { return this.$box.wide }), contentHeight: computed(function () { return this.$box.high }), paintedWidth: computed(function () { return this.$box.wide }), paintedHeight: computed(function () { return this.$box.high }),
  lineCount: computed(function () { return (this.$box || { rows: 1 }).rows }), truncated: computed(function () { return this.$box.cut }),
})
group(Text, 'font', { family: ['string', '400'], pixelSize: ['int', 16], bold: ['bool', false], weight: ['int', 50], letterSpacing: ['real', 0], capitalization: ['int', 0] })

// ---- pictures
const PICTURE = { base: '', map: u => u }
class Img extends Item {
  $makeEl() { const e = super.$makeEl(); this.$img = document.createElement('img'); this.$img.alt = ''; this.$img.draggable = false; e.appendChild(this.$img); return e }
  $start() { super.$start(); this.$img.onload = () => hold(() => { this.$cell('$natural').set([this.$img.naturalWidth, this.$img.naturalHeight]); this.status = 1 }); this.$img.onerror = () => { this.status = 3 } }
  $complete() {
    super.$complete(); effect(this, () => {
      if (!this.visible) return
      const u = PICTURE.map(this.source); this.$img.style.objectFit = this.fillMode === 1 ? 'contain' : this.fillMode === 2 ? 'cover' : 'fill'
      if (u !== this.last) { this.last = u; if (!u) { this.$img.removeAttribute('src'); this.$img.style.visibility = 'hidden'; this.status = 0 } else { this.$img.style.visibility = ''; this.status = 2; this.$img.src = (window.ICONS || {})[u] || u } }
    })
  }
}
props(Img, { source: ['string', ''], fillMode: ['int', 0], mipmap: ['bool', false], asynchronous: ['bool', false], cache: ['bool', true], status: ['int', 0], $natural: [null, [0, 0]], mirror: ['bool', false], progress: ['real', 1],
  implicitWidth: ['real', 0, function () { return this.$natural[0] }], implicitHeight: ['real', 0, function () { return this.$natural[1] }] })
group(Img, 'sourceSize', { width: ['int', 0], height: ['int', 0] })

// ---- rows, columns, grids
class Placer extends Item {
  get $places() { return this.$layout.map }
  get $kidsShown() { return this.$list.get().filter(k => !(k instanceof Repeater) && k.ownVisible && k.width > 0 && k.height > 0) }
}
props(Placer, { spacing: ['real', 0], $layout: computed(() => ({ map: new Map(), w: 0, h: 0 })), implicitWidth: ['real', 0, function () { return this.$layout.w }], implicitHeight: ['real', 0, function () { return this.$layout.h }] })
class Row extends Placer {}
props(Row, { layoutDirection: ['int', 0], $layout: computed(function () { const m = new Map(); let x = 0, h = 0, s = this.spacing; const back = this.layoutDirection === 1, all = back ? this.width : 0; for (const k of this.$kidsShown) { m.set(k, [back ? all - x - k.width : x, null]); x += k.width + s; h = Math.max(h, k.height) } return { map: m, w: m.size ? x - s : 0, h } }) })
class Column extends Placer {}
props(Column, { $layout: computed(function () { const m = new Map(); let y = 0, w = 0, s = this.spacing; for (const k of this.$kidsShown) { m.set(k, [null, y]); y += k.height + s; w = Math.max(w, k.width) } return { map: m, h: m.size ? y - s : 0, w } }) })
class Grid extends Placer {}
props(Grid, { columns: ['int', 0], rows: ['int', 0], columnSpacing: ['real', undefined], rowSpacing: ['real', undefined], flow: ['int', 0],
  $layout: computed(function () {
    const l = this.$kidsShown, s = this.spacing, n = this.columns || (this.rows ? Math.ceil(l.length / this.rows) : 4), cs = this.columnSpacing ?? s, rs = this.rowSpacing ?? s, w = [], h = []
    l.forEach((k, i) => { const c = i % n, r = Math.floor(i / n); w[c] = Math.max(w[c] || 0, k.width); h[r] = Math.max(h[r] || 0, k.height) })
    const m = new Map(); l.forEach((k, i) => { const c = i % n, r = Math.floor(i / n); let x = 0, y = 0; for (let j = 0; j < c; j++) x += w[j] + cs; for (let j = 0; j < r; j++) y += h[j] + rs; m.set(k, [x, y]) })
    return { map: m, w: w.reduce((a, b) => a + b + cs, w.length ? -cs : 0), h: h.reduce((a, b) => a + b + rs, h.length ? -rs : 0) }
  }) })

// ---- many of the same
const plainData = v => v === null || typeof v !== 'object' && typeof v !== 'function' || (Array.isArray(v) ? v.every(plainData) : Object.getPrototypeOf(v) === Object.prototype && Object.values(v).every(plainData))
const alike = (a, b) => { if (a === b) return true; try { return plainData(a) && plainData(b) && JSON.stringify(a) === JSON.stringify(b) } catch (e) { return false } }
const listOf = m => typeof m === 'number' ? Array.from({ length: Math.max(0, Math.trunc(m)) }, (_, i) => i) : Array.isArray(m) ? m : m && m.length ? Array.from(m) : []
function fillFrom(host, model, make) {      // keeps what is already there, and gives it the new data
  const l = listOf(model), have = host.$made
  hold(() => {
    while (have.length > l.length) { const o = have.pop(); if (o) o.destroy() }
    l.forEach((d, i) => { if (have[i]) { const c = have[i].$ctx.cells.modelData; if (!alike(c.v, d)) c.set(d) } else have.push(make(d, i)) })
    host.count = l.length
  })
}
class Repeater extends Item {
  constructor() { super(); this.$made = [] }
  $complete() { super.$complete(); this.$el.style.display = 'none'; const c = this.$cell('model'); this.$delegate = this.delegate || this.$kidsDef; const go = () => { if (this.$gone) return; fillFrom(this, c.peek(), (d, i) => make(this.$delegate, this.$dctx, { modelData: d, index: i }, k => { k.$madeBy = this; this.$parent.$add(k, this) })) }; c.first = {}; c.onChange(go); go() }
  itemAt(i) { return this.$made[i] || null }
  destroy() { if (!this.$gone) { for (const o of this.$made.splice(0)) o.destroy() } super.destroy() }
}
props(Repeater, { model: [null, undefined], delegate: [null, null], count: ['int', 0] })

class Flickable extends Item {
  constructor() { super(); this.$flick = false; this.$signal('movementEnded'); this.$signal('flickEnded'); this.$signal('movementStarted') }
  $start() { super.$start(); this.$el.classList.add('flick'); this.$room = new Item(); this.$room.$start(); this.$room.$flick = false; this.$inner = document.createElement('div'); this.$inner.className = 'q'; this.$el.appendChild(this.$inner)
    this.$el.addEventListener('scroll', () => { if (this.$gone) return; hold(() => { this.contentY = this.$el.scrollTop; this.contentX = this.$el.scrollLeft }); clearTimeout(this.$t); this.$t = setTimeout(() => this.$gone || this.movementEnded(), 160) }, { passive: true }); this.$flick = true }
  get contentItem() { return this }
  $complete() {
    super.$complete(); const e = this.$el
    effect(this, () => { if (!this.visible) return; const can = this.interactive; e.style.overflowY = can && this.$fullHeight > this.height + .5 ? 'auto' : 'hidden'; e.style.overflowX = 'hidden'; this.$inner.style.width = this.width + 'px'; this.$inner.style.height = Math.max(this.height, this.$fullHeight) + 'px' })
    effect(this, () => { if (!this.visible) return; const y = Math.max(0, Math.min(this.contentY, Math.max(0, this.$fullHeight - this.height))); if (Math.abs(e.scrollTop - y) > 1) { queueMicrotask(() => { e.scrollTop = y }) } })
  }
}
props(Flickable, { contentX: ['real', 0], contentY: ['real', 0], contentWidth: ['real', -1], contentHeight: ['real', -1], interactive: ['bool', true], boundsBehavior: ['int', 0], flickableDirection: ['int', 0], cacheBuffer: ['int', 0], moving: ['bool', false], pressDelay: ['int', 0], maximumFlickVelocity: ['real', 0], flickDeceleration: ['real', 0],
  $fullHeight: computed(function () { const h = this.contentHeight; return h < 0 ? this.height : h }),
  atYEnd: computed(function () { return this.contentY + this.height >= this.$fullHeight - 1 }), atYBeginning: computed(function () { return this.contentY <= 0 }),
  visibleArea: computed(function () { const o = this; return { get yPosition() { return o.$fullHeight > 0 ? o.contentY / o.$fullHeight : 0 }, get heightRatio() { return o.$fullHeight > 0 ? Math.min(1, o.height / o.$fullHeight) : 1 } } }) })
class ListView extends Flickable {
  constructor() { super(); this.$made = []; this.$signal('added') }
  get $places() { return this.$layout.map }
  $complete() {
    super.$complete()
    if (this.$footer) this.$foot = make(this.$footer, this.$dctx, null, k => this.$add(k))
    if (this.$header) this.$head = make(this.$header, this.$dctx, null, k => this.$add(k))
    const c = this.$cell('model'); const d = this.$delegateDef
    const go = () => { if (this.$gone) return; fillFrom(this, c.peek(), (x, i) => make(d, this.$dctx, { modelData: x, index: i }, k => { k.$at = i; this.$add(k) })); this.$madeCount.set(this.$made.length) }
    c.first = {}; c.onChange(go); go()
  }
  get $madeCount() { return this.$mc || (this.$mc = new Cell(0)) }
  positionViewAtIndex(i, mode) { setTimeout(() => { if (this.$gone) return; const k = this.$made[i]; if (!k) return; const y = k.y, h = k.height, H = this.height; if (mode === 0) this.contentY = Math.max(0, Math.min(y, this.contentHeight - H)); else if (y < this.contentY) this.contentY = y; else if (y + h > this.contentY + H) this.contentY = y + h - H }, 0) }
  positionViewAtBeginning() { this.contentY = 0 }
  positionViewAtEnd() { setTimeout(() => { if (!this.$gone) this.contentY = Math.max(0, this.$fullHeight - this.height) }, 0) }
  itemAt() { return null }
  forceLayout() {}
  indexAt(x, y) { const m = this.$layout.map; for (let i = 0; i < this.$made.length; i++) { const k = this.$made[i], at = k && m.get(k); if (!at) continue; const X = at[0] || 0, Y = at[1] || 0, w = this.cellWidth || this.width, h = this.cellHeight || k.height; if (x >= X && x < X + w && y >= Y && y < Y + h) return i } return -1 }
}
props(ListView, { model: [null, undefined], delegate: [null, null], count: ['int', 0], spacing: ['real', 0], orientation: ['int', 2], currentIndex: ['int', -1],
  $layout: computed(function () { this.$madeCount.get(); this.$list.get(); const m = new Map(); let y = 0, n = 0; if (this.$head) { m.set(this.$head, [null, 0]); y += this.$head.height + this.spacing } for (const k of this.$made) if (k) { m.set(k, [null, y]); y += k.height + this.spacing; n++ } if (n) y -= this.spacing; if (this.$foot) { m.set(this.$foot, [null, y]); y += this.$foot.height } return { map: m, h: y } }),
  contentHeight: ['real', 0, function () { return this.$layout.h }] })
class GridView extends ListView {}
props(GridView, { snapMode: ['int', 0], cellWidth: ['real', 100], cellHeight: ['real', 100],
  $layout: computed(function () { this.$madeCount.get(); this.$list.get(); const m = new Map(), n = Math.max(1, Math.floor(this.width / this.cellWidth)), w = this.cellWidth, h = this.cellHeight; this.$made.forEach((k, i) => k && m.set(k, [i % n * w, Math.floor(i / n) * h])); return { map: m, h: Math.ceil(this.$made.length / n) * h } }) })

// ---- touch
let DOWN = null
const SCREEN = { el: null, scale: 1 }
class MouseArea extends Item {
  constructor() { super(); for (const s of ['clicked', 'pressed_', 'released', 'canceled', 'pressAndHold', 'entered', 'exited', 'doubleClicked', 'positionChanged', 'wheel']) this.$signal(s, ['mouse']) }
  $start() { super.$start(); this.$el.classList.add('touch') }
  $complete() {
    super.$complete()
    effect(this, () => { if (!this.visible) return; this.$el.style.pointerEvents = this.enabled ? 'auto' : 'none'; this.$el.style.cursor = this.enabled && (this.$sig.clicked.list.length || this.$sig.pressed_.list.length || this.$sig.positionChanged.list.length) ? 'pointer' : 'default' })
    this.$el.addEventListener('pointerdown', e => press(this, e))
  }
  $hear(name, f) { return super.$hear(name === 'pressed' ? 'pressed_' : name, f) }
  $at(e) { const r = this.$el.getBoundingClientRect(); return { x: (e.clientX - r.left) / SCREEN.scale, y: (e.clientY - r.top) / SCREEN.scale, button: 1, accepted: true } }
}
props(MouseArea, { pressed: ['bool', false], containsMouse: ['bool', false], hoverEnabled: ['bool', false], preventStealing: ['bool', false], mouseX: ['real', 0], mouseY: ['real', 0], propagateComposedEvents: ['bool', false], acceptedButtons: ['int', 1], containsPress: computed(function () { return this.pressed }) })
// Qt's area for several fingers, here with one: the mouse
class MultiPointTouchArea extends MouseArea {
  constructor() { super(); this.$pt = { x: 0, y: 0, pressed: false }; for (const x of ['gestureStarted', 'updated']) this.$signal(x, ['p']); this.preventStealing = true }
  $hear(name, f) {
    const p = this.$pt, put = m => { if (m) { p.x = m.x; p.y = m.y } return [p] }
    if (name === 'pressed') { super.$hear('pressed', m => f(put(m))); return [] }
    if (name === 'updated') { super.$hear('positionChanged', m => f(put(m))); return [] }
    if (name === 'released') { super.$hear('released', m => f(put(m))); return [] }
    return super.$hear(name, f)
  }
}
props(MultiPointTouchArea, { minimumTouchPoints: ['int', 1], maximumTouchPoints: ['int', 1], mouseEnabled: ['bool', true] })
function press(area, e) {
  if (e.button > 0 || !e.isPrimary) return
  const m = area.$at(e)
  area.mouseX = m.x; area.mouseY = m.y; area.pressed = true; area.pressed_(m)
  if (!m.accepted) {        // it lets the touch through to what is below
    area.pressed = false; const s = area.$el.style, old = s.pointerEvents; s.pointerEvents = 'none'
    const below = document.elementFromPoint(e.clientX, e.clientY), o = below && below.closest('.touch'); setTimeout(() => { if (s.pointerEvents === 'none' && area.enabled) s.pointerEvents = old }, 0)
    if (o && o.$o) press(o.$o, e)
    return
  }
  e.stopPropagation()
  let flick = area.parent; while (flick && !(flick instanceof Flickable && flick.$el.style.overflowY === 'auto')) flick = flick.parent
  DOWN = { area, x: e.clientX, y: e.clientY, id: e.pointerId, flick, top: flick ? flick.contentY : 0, mouse: e.pointerType === 'mouse', drag: false }
  if (area.preventStealing || DOWN.mouse) { try { area.$el.setPointerCapture(e.pointerId) } catch (x) {} }
  if (area.preventStealing) e.preventDefault()
}
function letGo(cancel, e) {
  const d = DOWN; if (!d) return; DOWN = null
  const a = d.area; if (a.$gone) return
  const m = e ? a.$at(e) : { x: 0, y: 0 }
  if (d.drag) return
  a.pressed = false
  if (cancel) { a.canceled(); return }
  a.released(m)
  if (a.enabled && m.x >= 0 && m.y >= 0 && m.x <= a.width && m.y <= a.height) a.clicked(m)
}
window.addEventListener('pointermove', e => {
  const d = DOWN; if (!d || e.pointerId !== d.id) return
  if (d.drag) { d.flick.$el.scrollTop = d.top - (e.clientY - d.y) / SCREEN.scale; return }
  if (d.mouse && d.flick && !d.area.preventStealing && Math.abs(e.clientY - d.y) / SCREEN.scale > 12) { d.drag = true; d.area.pressed = false; d.area.canceled(); return }
  const m = d.area.$at(e); d.area.mouseX = m.x; d.area.mouseY = m.y; d.area.positionChanged(m)
})
window.addEventListener('pointerup', e => { if (DOWN && e.pointerId === DOWN.id) letGo(false, e) })
window.addEventListener('pointercancel', e => { if (DOWN && e.pointerId === DOWN.id) letGo(true, e) })
window.addEventListener('pointerdown', e => {       // drag the empty part of a list with the mouse
  if (e.pointerType !== 'mouse' || DOWN) return; const f = e.target.closest && e.target.closest('.flick'); if (!f || f.style.overflowY !== 'auto') return
  DOWN = { area: { $gone: true }, x: e.clientX, y: e.clientY, id: e.pointerId, flick: f.$o, top: f.scrollTop, mouse: true, drag: true }
})

// ---- what isn't seen
class Timer extends QObj {
  constructor() { super(); this.$signal('triggered') }
  start() { this.running = true } stop() { this.running = false }
  restart() { hold(() => { this.$cell('running').set(false) }); this.$clear(); this.$cell('running').set(true); this.$go() }
  $complete() { const c = this.$cell('running'); c.first = false; c.onChange(() => c.peek() ? this.$go() : this.$clear()); const i = this.$cell('interval'); i.first = i.v; i.onChange(() => { if (c.peek() && this.$h) { this.$clear(); this.$go(true) } }); if (c.peek()) this.$go() }
  $clear() { clearTimeout(this.$h); this.$h = 0 }
  $go(again) { if (this.$h || this.$gone) return; if (this.$cell('triggeredOnStart').peek() && !again) setTimeout(() => this.$gone || !this.$cell('running').peek() || this.triggered(), 0)
    const tick = () => { this.$h = 0; if (this.$gone) return; const r = this.$cell('repeat').peek(); if (!r) this.$cell('running').set(false); this.triggered(); if (r && this.$cell('running').peek() && !this.$h) this.$h = setTimeout(tick, Math.max(16, this.$cell('interval').peek())) }
    this.$h = setTimeout(tick, Math.max(0, this.$cell('interval').peek())) }
  $leave() { this.$clear() }
}
props(Timer, { interval: ['int', 1000], repeat: ['bool', false], running: ['bool', false], triggeredOnStart: ['bool', false] })
class Connections extends QObj {
  $complete() { const c = this.$cell('target'); const go = () => { const t = c.peek(); for (const off of this.$off || []) off(); this.$off = []; if (!t || !t.$hear) return
      for (const [n, f] of this.$handlers) { const sig = n.charAt(2).toLowerCase() + n.slice(3); let live = true; const names = []; const got = t.$hear(sig, (...a) => { if (live && !this.$gone) f(names, a) }); if (got) names.push(...got); this.$off.push(() => { live = false }) } }
    c.first = {}; c.onChange(go); go() }
}
props(Connections, { target: [null, null], ignoreUnknownSignals: ['bool', false], enabled: ['bool', true] })
class Binder extends QObj { $complete() { const c = new Cell(); c.fn = () => [this.target, this.property, this.when, this.value]; c.dirty = true; c.first = {}; this.$own.push(c); c.onChange(() => { const [t, p, w, v] = c.v; if (t && w) t[p] = v }) } }
props(Binder, { target: [null, null], property: ['string', ''], value: [null, undefined], when: ['bool', true] })
class Anim extends QObj {
  constructor() { super(); this.$signal('stopped'); this.$signal('finished') }
  start() { this.running = true } stop() { this.running = false } restart() { this.stop(); this.start() }
  $complete() { const c = this.$cell('running'); c.first = false; if (this.$on && !(c.fn || c.v)) c.v = true; c.onChange(() => c.peek() ? this.$go() : this.$end()); if (c.peek()) this.$go() }
  $end() { cancelAnimationFrame(this.$r); this.$r = 0 }
  $go() {
    const t = this.target || this.$parent, p = this.property || this.$on, el = t.$el
    if (p === 'rotation' && this.loops < 0) { el.style.animation = `turn ${this.duration}ms linear infinite`; const c = this.$cell('running'); if (!this.$w) { this.$w = 1; c.onChange(() => { el.style.animation = c.peek() ? `turn ${this.duration}ms linear infinite` : '' }) } return }
    const a = this.from === undefined ? t[p] : this.from, b = this.to, t0 = performance.now(), d = this.duration
    const step = n => { if (this.$gone) return; const k = Math.min(1, (n - t0) / d), e = this.$c['easing.type'] ? 1 - Math.pow(1 - k, 3) : k; t[p] = a + (b - a) * e; if (k < 1) this.$r = requestAnimationFrame(step); else { this.$r = 0; this.running = false; this.finished() } }
    this.$r = requestAnimationFrame(step)
  }
  $leave() { this.$end() }
}
props(Anim, { target: [null, null], property: ['string', ''], from: [null, undefined], to: [null, undefined], duration: ['int', 250], loops: ['int', 1], running: ['bool', false] })
group(Anim, 'easing', { type: ['int', 0] })
// Animators: the browser moves the picture itself, as the drawing thread does in Qt
const ANIMATED = { X: 'left', Y: 'top', Opacity: 'opacity' }
class Animator extends QObj {
  start() { this.running = true } stop() { this.running = false } restart() { this.stop(); this.start() }
  $complete() { if (this.$parent instanceof SeqAnim) return; mover(this, () => [this]) }
}
props(Animator, { target: [null, null], from: ['real', 0], to: ['real', 0], duration: ['int', 250], loops: ['int', 1], running: ['bool', false] })
const animator = k => { const c = class extends Animator {}; c.prototype.$css = ANIMATED[k]; return c }
const XAnimator = animator('X'), YAnimator = animator('Y'), OpacityAnimator = animator('Opacity')
class PauseAnimation extends QObj {}
props(PauseAnimation, { duration: ['int', 250] })
class SeqAnim extends QObj { $complete() { mover(this, () => this.$kids.filter(k => k instanceof Animator || k instanceof PauseAnimation)) } }
props(SeqAnim, { loops: ['int', 1], running: ['bool', false] })
function mover(o, list) {
  let a = null; const c = new Cell(); c.fn = () => o.running && list().map(k => [k.from, k.to, k.duration]).join(); c.dirty = true; c.first = {}; o.$own.push(c)
  const go = () => { if (a) { a.cancel(); a = null } if (!c.v) return
    const all = list(), l = all.filter(k => k instanceof Animator); let was = l[0].from; const steps = all.map(k => k instanceof Animator ? (was = k.to, k) : { from: was, to: was, duration: k.duration }), sum = steps.reduce((s, k) => s + k.duration, 0), css = l[0].$css, u = css === 'opacity' ? '' : 'px'; let at = 0; const f = []
    for (const k of steps) { f.push({ [css]: k.from + u, offset: at / sum }); at += k.duration; f.push({ [css]: k.to + u, offset: Math.min(1, at / sum) }) }
    a = l[0].target.$el.animate(f, { duration: sum, iterations: o.loops < 0 ? Infinity : o.loops }); const z = l[l.length - 1]; a.onfinish = () => { hold(() => { z.target[css === 'left' ? 'x' : css === 'top' ? 'y' : css] = z.to; o.running = false }) } }
  c.onChange(go); go()
}
class Behavior extends QObj { $complete() {
  if (!CSSMOVES.has(this.$on)) return this.$count()
  const p = ({ x: 'left', y: 'top' })[this.$on] || this.$on, a = this.$kids[0]; const o = this.$parent; setTimeout(() => { if (o.$el) o.$el.style.transition = `${p} ${a ? a.duration : 200}ms` }, 0) } }
props(Behavior, { enabled: ['bool', true] })
const CSSMOVES = new Set(['x', 'y', 'width', 'height', 'opacity', 'rotation', 'scale', 'color'])
// a property that is no CSS value (a number that counts): the binding moves to a hidden cell, and the property follows it
Behavior.prototype.$count = function () {
  const o = this.$parent, c = o.$cell(this.$on), a = this.$kids[0], src = new Cell(c.v, c.cast); let r = 0
  if (!c.fn) return
  src.fn = c.fn; src.dirty = true; const first = src.peek(); c.unbind(); c.set(first); this.$own.push(src)
  src.onChange(() => {
    cancelAnimationFrame(r); const to = src.peek(), from = c.peek(); if (to === from) return
    if (!this.enabled) { c.set(to); return }
    const t0 = performance.now(), d = a ? a.duration : 250
    const step = n => { if (this.$gone || o.$gone) return; const k = Math.max(0, Math.min(1, (n - t0) / d)); c.set(k < 1 ? from + (to - from) * k * (2 - k) : to); if (k < 1) r = requestAnimationFrame(step) }
    r = requestAnimationFrame(step)
  })
}
class Canvas extends Item {
  constructor() { super(); this.$signal('paint', ['region']) }
  $makeEl() { const e = super.$makeEl(); this.$can = document.createElement('canvas'); e.appendChild(this.$can); return e }
  getContext() { return this.$x }
  requestPaint() { if (!this.$tick) this.$tick = new Cell(0); this.$tick.set((this.$tick.v || 0) + 1) }
  $complete() {
    super.$complete(); if (!this.$tick) this.$tick = new Cell(0); this.available = true
    effect(this, () => { this.$tick.get(); if (!this.visible) return; const w = Math.round(this.width), h = Math.round(this.height); if (w < 1 || h < 1) return
      if (this.$can.width !== w * 2 || this.$can.height !== h * 2) { this.$can.width = w * 2; this.$can.height = h * 2 }
      const x = this.$x = this.$can.getContext('2d'); x.setTransform(2, 0, 0, 2, 0, 0); x.clearRect(0, 0, w, h); if (!x.$r) { x.$r = 1; x.reset = () => { x.setTransform(2, 0, 0, 2, 0, 0); x.clearRect(0, 0, this.$can.width, this.$can.height) } }
      const n = NOW; NOW = null; try { x.beginPath(); this.paint() } finally { NOW = n } })
  }
}
props(Canvas, { available: ['bool', false], renderTarget: ['int', 0], renderStrategy: ['int', 0] })
class Loader extends Item {
  constructor() { super(); this.$signal('loaded') }
  $complete() { super.$complete(); const c = new Cell(); c.fn = () => this.active && this.source ? this.source.replace(/\.qml$/, '') : ''; c.dirty = true; c.first = ''; this.$own.push(c)
    const go = () => { const old = this.item; if (old) { this.item = null; old.destroy() } if (!c.v) { this.status = 0; return }
      hold(() => { const o = createFile(c.v, this.$dctx, k => { k.$cell('ownWidth').bind(() => this.width); k.$cell('ownHeight').bind(() => this.height); this.$add(k) }); this.item = o; this.status = 1 }); this.loaded() }
    c.onChange(go) }
}
props(Loader, { active: ['bool', true], source: ['string', ''], item: [null, null], status: ['int', 0], asynchronous: ['bool', false], sourceComponent: [null, null] })
class FontLoader extends QObj {}
props(FontLoader, { source: ['string', ''], name: computed(function () { return 'Barlow ' + (/\d{3}/.exec(this.source) || ['400'])[0] }), status: ['int', 1] })
class Gradient extends QObj {}
props(Gradient, { orientation: ['int', 2] })
class GradientStop extends QObj {}
props(GradientStop, { position: ['real', 0], color: ['color', '#000000'] })
class QtObject extends QObj {}
class FontMetrics extends QObj { advanceWidth(t) { const m = /(\d{3})/.exec(this.font.family); return t ? wide(String(t), m ? +m[1] : 400, this.font.pixelSize) : 0 } }
group(FontMetrics, 'font', { family: ['string', '400'], pixelSize: ['int', 16], bold: ['bool', false] })

const TYPES = { PauseAnimation, XAnimator, YAnimator, OpacityAnimator, SequentialAnimation: SeqAnim, FontMetrics, Item, Rectangle: Rect, Text, Image: Img, Row, Column, Grid, Repeater, Flickable, ListView, GridView, MouseArea, MultiPointTouchArea, Timer, Connections, Binding: Binder, NumberAnimation: Anim, RotationAnimation: Anim, Behavior, Canvas, Loader, FontLoader, Gradient, GradientStop, QtObject }
const E = (cls, o) => Object.assign(cls, o)
Object.assign(GLOBAL, {
  Qt, Text: { AlignLeft: 1, AlignRight: 2, AlignHCenter: 4, AlignTop: 32, AlignBottom: 64, AlignVCenter: 128, ElideNone: 0, ElideLeft: 1, ElideMiddle: 2, ElideRight: 3, NoWrap: 0, WordWrap: 1, WrapAnywhere: 3, Wrap: 4, WrapAtWordBoundaryOrAnywhere: 4, PlainText: 0, RichText: 2, StyledText: 3, HorizontalFit: 1, VerticalFit: 2, Fit: 3 },
  Image: { Null: 0, Ready: 1, Loading: 2, Error: 3, Stretch: 0, PreserveAspectFit: 1, PreserveAspectCrop: 2 }, Loader: { Null: 0, Ready: 1, Loading: 2, Error: 3 }, Flickable: { StopAtBounds: 0 }, ListView: { Contain: 4, Horizontal: 1, Vertical: 2 }, GridView: { Contain: 4, SnapToRow: 1 },
  Gradient: { Horizontal: 1, Vertical: 2 }, Animation: { Infinite: -1 }, Easing: { OutCubic: 6, Linear: 0, InOutQuad: 3 }, Canvas: {}, console, Component: {}, MouseArea: {}, Item: { TopLeft: 0, Top: 1, TopRight: 2, Left: 3, Center: 4, Right: 5, BottomLeft: 6, Bottom: 7, BottomRight: 8 }, Grid: { TopToBottom: 1, LeftToRight: 0 },
})

// ---- making objects from the compiled pages
const BUILTIN_METHODS = ['restart', 'start', 'stop', 'positionViewAtEnd', 'positionViewAtBeginning', 'positionViewAtIndex', 'requestPaint', 'getContext', 'mapToItem', 'mapFromItem', 'childAt', 'itemAt', 'indexAt', 'forceLayout', 'forceActiveFocus', 'destroy']
function build(d, ctx, finish, attach) {
  let o
  if (TYPES[d.t]) {
    o = new TYPES[d.t](); o.$line = d.l; o.$ctx = ctx; if (o.$start && o instanceof Item) o.$start()
    for (const m of BUILTIN_METHODS) if (typeof o[m] === 'function') { const f = o[m].bind(o); Object.defineProperty(o, m, { value: f, configurable: true, writable: true }) }
  } else if (PAGES[d.t]) o = fileRoot(d.t, ctx, finish)
  else throw new Error('No type ' + d.t + ' at ' + d.l)
  if (attach) attach(o)
  apply(o, d, ctx, finish)
  return o
}
function fileRoot(name, up, finish) { const c = new Ctx(up, name), p = PAGES[name]; c.imports = {}; for (const k in p.imports) c.imports[k] = SCRIPTS[p.imports[k]]; const o = build(Object.assign({}, p.root, { file: 1 }), c, finish); o.$file = name; o.$dctx2 = c; if (o.$defaultLater) o.$defaultTo = o.$defaultLater; return o }
function apply(o, d, ctx, finish) {
  if (d.file || !ctx.root) ctx.root = o
  if (d.id) ctx.ids[d.id] = o
  o.$dctx = ctx
  const $ = scope(o, ctx), late = []
  for (const s of d.s || []) o.$signal(s[0], s[1])
  for (const [name, code] of d.f || []) { const f = code($); Object.defineProperty(o, name, { value: (...a) => { return hold0(() => f(...a), o, name) }, configurable: true, writable: true }) }
  for (const [name, kind, def, v] of d.p || []) {
    if (def) o.$default = name
    if (kind === 'alias') { const path = v.split('.'); const root = () => ctx.ids[path[0]]; Object.defineProperty(o, name, { get: () => path.slice(1).reduce((x, k) => x[k], root()), set: x => { path.slice(1, -1).reduce((y, k) => y[k], root())[path[path.length - 1]] = x }, configurable: true }); if (def) o.$defaultLater = root; continue }
    const K = CAST[kind] || START[kind] !== undefined ? kind : 'var'
    if (v && v.obj) { o.$addProp(name, 'var'); o[name] = build(v.obj, ctx, finish, k => { k.$parent = o; o.$kids.push(k) }); continue }
    if (typeof v === 'function') { const c = o.$addProp(name, K); c.fn = () => v($); c.dirty = true } else { const c = o.$addProp(name, K, v === undefined ? undefined : v === null ? null : CAST[K] ? CAST[K](v) : v) }
  }
  for (const [name, v] of d.b || []) {
    let c
    if (o.$c[name] && !(o instanceof Item && OWN[name] && !Object.prototype.hasOwnProperty.call(o, name))) c = o.$c[name]
    else if (o.constructor.$props[name]) c = setCell(o, name)
    else { const desc = Object.getOwnPropertyDescriptor(o, name); if (desc && desc.set) { late.push(() => { if (typeof v === 'function') { const e = new Cell(); e.fn = () => v($); e.dirty = true; e.first = {}; o.$own.push(e); e.onChange(() => { o[name] = e.v }) } else o[name] = v }); continue } trouble('no property ' + name + ' in ' + d.t, d.l); continue }
    c.unbind(); c.set1 = true; c.name = d.l + ' ' + name
    if (typeof v === 'function') { if (!('first' in c)) c.first = c.v; c.fn = () => v($); c.dirty = true } else { c.v = c.cast ? c.cast(v) : v; c.ver++ }
  }
  for (const [name, v] of d.o || []) {
    if (name === 'delegate') { o.$delegateDef = v.t === 'Component' ? v.c[0] : v; if (o instanceof Repeater) o.$kidsDef = o.$delegateDef }
    else if (name === 'footer') o.$footer = v.t === 'Component' ? v.c[0] : v
    else if (name === 'header') o.$header = v.t === 'Component' ? v.c[0] : v
    else { const x = build(v, ctx, finish, k => { o.$kids.push(k) }); o[name] = x }
  }
  if (o instanceof Connections) { o.$handlers = (d.h || []).map(([n, code, arrow]) => [n, handler(o, ctx, $, code, arrow)]) }
  else for (const [name, code, arrow] of d.h || []) {
    if (name === 'Component.onCompleted') { finish.push([9, () => { try { code($) } catch (e) { trouble(e, d.l) } }]); continue }
    if (name === 'Component.onDestruction') continue
    const sig = name.charAt(2).toLowerCase() + name.slice(3), names = [], f = handler(o, ctx, $, code, arrow)
    const hook = () => { const got = o.$hear(sig, (...a) => f(names, a)); if (got) names.push(...got); else trouble('no signal ' + sig + ' in ' + d.t, d.l) }
    hook()
  }
  finish.push([5, () => { if (!d.file) o.$complete() }], ...late.map(f => [6, f]))
  if (o instanceof Repeater) { if (d.c) o.$kidsDef = d.c[0] }
  else for (const k of d.c || []) {
    if (k.t === 'Component') { if (k.id) ctx.ids[k.id] = { createObject: (parent) => make(k.c[0], ctx, null, x => parent.$add ? parent.$add(x) : 0) }; continue }
    build(k, ctx, finish, x => {
      if (k.on) { x.$on = k.on; x.$parent = o; o.$kids.push(x); return }
      const to = o.$defaultTo ? o.$defaultTo() : o
      if (to.$add) to.$add(x); else { to.$kids.push(x); x.$parent = to }
    })
  }
}
const hold0 = (f) => f()
function handler(o, ctx, $, code, arrow) {
  if (arrow) return (names, a) => { try { code($)(...a) } catch (e) { trouble(e, o.$line) } }
  return (names, a) => { let s = $; if (names.length) { const x = Object.create(null); names.forEach((n, i) => { x[n] = a[i] }); s = scope(o, ctx, x) } try { code(s) } catch (e) { trouble(e, o.$line) } }
}
function finishAll(list) { list.sort((a, b) => a[0] - b[0]); for (const [, f] of list) f() }
function make(d, up, cells, attach) {           // a delegate, with its own names
  const c = new Ctx(up, up.file); if (cells) { c.cells = {}; for (const k in cells) c.cells[k] = new Cell(cells[k]) }
  return hold(() => { const fin = []; const o = build(d, c, fin, x => { x.$ctx = c; attach && attach(x) }); o.$ctx = c; finishAll(fin); return o })
}
function createFile(name, up, attach) { return hold(() => { const fin = [], o = fileRoot(name, up, fin); if (attach) attach(o); fin.push([5, () => o.$complete()]); finishAll(fin); return o }) }
