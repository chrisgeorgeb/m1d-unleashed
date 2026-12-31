// What a person does with their hands at the printer: they put filament in, and pull it out after an unload.
// Nobody has to do it here. It occurs by itself some seconds after a page shows that it is necessary
const HANDS = (() => {
  const WAIT = 4000, names = { in: n => `Filament goes in for T${n}`, out: n => `Filament comes out of T${n}` }
  let next = null, words = '', until = 0
  const now = () => performance.now()
  // The toolhead that the person looks at, on the pages with filament. null: another page is open, or lies above it
  const looked = () => (UI.page === 3 || UI.page === 21) && SIM.texts().includes('Load') ? UI.selected : null
  function wants() {
    const s = SIM.state(); if (s.job || s.feeding != null || (s.print && s.print.state !== 'paused')) return null
    for (let n = 1; n < 7; n++) if (s.afs[n].there && s.afs[n].loose && !s.afs[n].loaded) return ['out', n]
    if (s.t0.old && s.t0.at === 2) return ['out', 0]
    const n = looked(); if (n == null) return null
    if (n === 0) return s.t0.at < 2 ? ['in', 0] : null
    return s.afs[n].there ? null : ['in', n]
  }
  const same = (a, b) => a && b && a[0] === b[0] && a[1] === b[1]
  function look() {
    const w = wants(); if (!w) { next = null; return }
    if (!next || !same(next.w, w)) { next = { w, at: now() + WAIT }; return }
    if (now() < next.at) return
    next = null; const [what, n] = w
    hold(() => what === 'in' ? n ? SIM.insert(n) : SIM.pushZero() : n ? SIM.pull(n) : SIM.pullZero())
    words = names[what](n); until = now() + 5000
  }
  return { start() { setInterval(look, 500) }, words: () => now() < until ? words : '' }
})()
