// The time of the simulator. All parts of the page use it, so the printer, the pages and their times stay together at each speed.
// CLOCK.speed(5): five times as quick. CLOCK.skip(60): goes 60 seconds on at once, and each event occurs in its order.
const CLOCK = (() => {
  const RealDate = Date, realNow = Date.now.bind(Date), perf = performance.now.bind(performance), every = window.setInterval.bind(window)
  window.REAL_NOW = realNow
  let base = realNow(), zero = perf(), v = 0, r = perf(), rate = 1, id = 1e6, busy = false, skipping = false; const list = new Map()
  const run = (to, limit) => {
    const t0 = perf(); busy = true
    for (;;) {
      let n = null; for (const x of list.values()) if (x.due <= to && (!n || x.due < n.due || (x.due === n.due && x.id < n.id))) n = x
      if (!n) { v = Math.max(v, to); break }
      v = Math.max(v, n.due); if (n.every) n.due = Math.max(v, n.due + n.every); else list.delete(n.id)
      try { n.f(...n.a) } catch (e) { console.error(e) }
      if (limit && perf() - t0 > limit) break
    }
    busy = false; r = perf()
  }
  const add = (f, ms, a, rep) => { const x = { id: ++id, f, a, due: v + Math.max(rep ? 4 : 0, +ms || 0), every: rep ? Math.max(4, +ms || 0) : 0 }; list.set(x.id, x); return x.id }
  window.setTimeout = (f, ms, ...a) => add(f, ms, a, false); window.setInterval = (f, ms, ...a) => add(f, ms, a, true)
  window.clearTimeout = window.clearInterval = i => { list.delete(i) }
  const now = () => busy ? v : v + Math.min(40, perf() - r) * rate
  performance.now = () => zero + now()
  window.requestAnimationFrame = f => add(() => f(performance.now()), skipping ? 50 : 16 * Math.max(1, rate), [], false); window.cancelAnimationFrame = window.clearTimeout
  window.Date = class extends RealDate { constructor(...a) { if (a.length) super(...a); else super(base + now()) } static now() { return Math.round(base + now()) } }
  every(() => { if (!busy) run(v + Math.min(2000, perf() - r) * rate, 25) }, 8)
  return { get rate() { return rate }, speed(x) { rate = x }, seconds: () => now() / 1000, skip(s) { skipping = true; run(v + s * 1000); skipping = false }, real: every }
})()
