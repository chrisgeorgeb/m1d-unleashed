// Turns the QML files of the touchscreen into JavaScript that runtime.js can run.
import * as acorn from 'acorn'
import fs from 'fs'; import path from 'path'
const OPT = { ecmaVersion: 2020, allowReturnOutsideFunction: true, sourceType: 'script' }
const JS = new Set('Math Date JSON Object Array String Number Boolean RegExp Error TypeError parseInt parseFloat isNaN isFinite encodeURIComponent decodeURIComponent undefined NaN Infinity Promise Map Set Symbol console arguments'.split(' '))
class P extends acorn.Parser {
  static stmt(src, pos) { const p = new P(OPT, src, pos); p.nextToken(); return p.parseStatement(null) }
}
// ---- free names -> $.name
function rewrite(src, node, params = []) {
  const edits = []
  const scopeOf = (fn) => { const s = new Set(); (fn.params || []).forEach(p => pat(p, s)); if (fn.id && fn.type === 'FunctionExpression') s.add(fn.id.name); vars(fn.body, s); return s }
  function pat(p, s) { if (p.type === 'Identifier') s.add(p.name); else if (p.type === 'AssignmentPattern') pat(p.left, s); else if (p.type === 'ArrayPattern') p.elements.forEach(e => e && pat(e, s)); else if (p.type === 'ObjectPattern') p.properties.forEach(e => pat(e.value || e.argument, s)); else if (p.type === 'RestElement') pat(p.argument, s) }
  function vars(n, s) {
    if (!n || typeof n !== 'object') return
    if (Array.isArray(n)) return n.forEach(x => vars(x, s))
    if (n.type === 'FunctionDeclaration') { s.add(n.id.name); return }
    if (n.type === 'FunctionExpression' || n.type === 'ArrowFunctionExpression') return
    if (n.type === 'VariableDeclarator') pat(n.id, s)
    if (n.type === 'CatchClause' && n.param) pat(n.param, s)
    for (const k in n) if (k !== 'type' && n[k] && typeof n[k] === 'object') vars(n[k], s)
  }
  const top = new Set(params); vars(node, top)
  function walk(n, scopes) {
    if (!n || typeof n !== 'object') return
    if (Array.isArray(n)) return n.forEach(x => walk(x, scopes))
    if (n.type === 'Identifier') { if (!scopes.some(s => s.has(n.name)) && !JS.has(n.name)) edits.push([n.start, '$.']); return }
    if (n.type === 'MemberExpression') { walk(n.object, scopes); if (n.computed) walk(n.property, scopes); return }
    if (n.type === 'Property') { if (n.computed) walk(n.key, scopes); if (n.shorthand) { if (!scopes.some(s => s.has(n.key.name)) && !JS.has(n.key.name)) edits.push([n.start, n.key.name + ': $.']); return } walk(n.value, scopes); return }
    if (/Function/.test(n.type)) { const s = [...scopes, scopeOf(n)]; walk(n.params, s); walk(n.body, s); return }
    if (n.type === 'LabeledStatement') return walk(n.body, scopes)
    if (n.type === 'BreakStatement' || n.type === 'ContinueStatement') return
    for (const k in n) if (k !== 'type' && n[k] && typeof n[k] === 'object') walk(n[k], scopes)
  }
  walk(node, [top])
  let t = src.slice(node.start, node.end); edits.sort((a, b) => b[0] - a[0])
  for (const [at, x] of edits) t = t.slice(0, at - node.start) + x + t.slice(at - node.start)
  return t
}
// ---- QML
function parseQml(file, src) {
  let i = 0; const imports = {}
  const line = () => file + ':' + src.slice(0, i).split('\n').length
  const fail = m => { throw new Error(line() + ' ' + m + ' near: ' + src.slice(i, i + 60)) }
  function ws() { for (;;) { const m = /^(\s+|\/\/[^\n]*|\/\*[\s\S]*?\*\/|;)/.exec(src.slice(i, i + 4000)); if (!m) return; i += m[0].length } }
  const at = re => { re.lastIndex = i; const m = re.exec(src); return m && m.index === i ? m : null }
  function value() {               // after the colon: { kind, code } or an object
    ws(); let m
    if (at(/[A-Z]\w*(\.\w+)?\s*\{/y) || at(/[A-Z]\w*\s+on\s+\w+\s*\{/y)) return { obj: object() }
    if (at(/\[\s*[A-Z]\w*\s*\{/y)) { i++; const l = []; for (;;) { ws(); if (src[i] === ']') { i++; return { objs: l } } if (src[i] === ',') { i++; continue } l.push(object()) } }
    if (at(/function\b/y)) { const n = acorn.parseExpressionAt(src, i, OPT); i = n.end; return { expr: rewrite(src, n) } }
    let n; try { n = P.stmt(src, i) } catch (e) { fail(e.message) }
    i = n.end
    if (n.type === 'ExpressionStatement') {
      const x = n.expression
      if (x.type === 'Literal' && !x.regex) return { lit: src.slice(x.start, x.end) }
      if (x.type === 'UnaryExpression' && x.operator === '-' && x.argument.type === 'Literal') return { lit: src.slice(x.start, x.end) }
      if (x.type === 'ArrowFunctionExpression') return { arrow: rewrite(src, x), expr: rewrite(src, x) }
      return { expr: rewrite(src, x), stmt: rewrite(src, x) }
    }
    return { body: rewrite(src, n), stmt: rewrite(src, n) }
  }
  function object() {
    ws(); let m = at(/([A-Z]\w*)(?:\s+on\s+([\w.]+))?\s*\{/y); if (!m) fail('object expected')
    const o = { t: m[1], on: m[2], line: line(), p: [], b: [], h: [], f: [], s: [], c: [], o: [] }; i += m[0].length
    for (;;) {
      ws(); if (src[i] === '}') { i++; return o }
      if (i >= src.length) fail('end')
      if (at(/[A-Z]\w*(\s+on\s+[\w.]+)?\s*\{/y)) { o.c.push(object()); continue }
      if (m = at(/signal\s+(\w+)\s*(?:\(([^)]*)\))?/y)) { i += m[0].length; o.s.push([m[1], (m[2] || '').split(',').map(x => x.trim().split(/\s+/)[1]).filter(Boolean)]); continue }
      if (at(/function\s/y)) { const n = P.stmt(src, i); i = n.end; o.f.push([n.id.name, rewrite(src, n)]); continue }
      if (m = at(/(default\s+)?(readonly\s+)?property\s+([\w<>.]+)\s+(\w+)\s*(:)?/y)) {
        i += m[0].length; const p = { n: m[4], k: m[3], def: !!m[1] }
        if (m[5]) p.v = value()
        o.p.push(p); continue
      }
      if (m = at(/id\s*:\s*(\w+)/y)) { i += m[0].length; o.id = m[1]; continue }
      if (m = at(/([\w.]+)\s*:/y)) {
        i += m[0].length; const v = value(), last = m[1].split('.').pop()
        if (/^on[A-Z]/.test(last)) o.h.push([m[1], v]); else if (v.obj || v.objs) o.o.push([m[1], v.objs || v.obj]); else o.b.push([m[1], v])
        continue
      }
      if (m = at(/([\w]+)\s*\{/y)) {        // grouped: font { family: ... }
        i += m[0].length
        for (;;) { ws(); if (src[i] === '}') { i++; break } const k = at(/([\w.]+)\s*:/y); i += k[0].length; o.b.push([m[1] + '.' + k[1], value()]) }
        continue
      }
      fail('not understood')
    }
  }
  for (;;) { ws(); const m = at(/(import|pragma)\s+([^\n;]+)/y); if (!m) break; i += m[0].length; const f = /"(.+\.js)"\s+as\s+(\w+)/.exec(m[2]); if (f) imports[f[2]] = f[1] }
  return { root: object(), imports }
}
const q = JSON.stringify
const fnOf = v => v.lit !== undefined ? v.lit : v.expr !== undefined ? `$=>(${v.expr})` : `$=>${v.body.startsWith('{') ? v.body : '{' + v.body + '}'}`
function emit(o) {
  const r = [`t:${q(o.t)}`, `l:${q(o.line)}`]
  if (o.id) r.push(`id:${q(o.id)}`)
  if (o.on) r.push(`on:${q(o.on)}`)
  if (o.p.length) r.push(`p:[${o.p.map(p => `[${q(p.n)},${q(p.k)},${p.def ? 1 : 0}${p.v ? ',' + (p.v.obj ? `{obj:${emit(p.v.obj)}}` : p.k === 'alias' ? q(p.v.expr.replace(/\$\./g, '')) : fnOf(p.v)) : ''}]`).join(',')}]`)
  if (o.b.length) r.push(`b:[${o.b.map(([n, v]) => `[${q(n)},${fnOf(v)}]`).join(',')}]`)
  if (o.h.length) r.push(`h:[${o.h.map(([n, v]) => v.arrow ? `[${q(n)},$=>(${v.arrow}),1]` : `[${q(n)},$=>{${v.stmt || v.expr || v.lit}}]`).join(',')}]`)
  if (o.f.length) r.push(`f:[${o.f.map(([n, c]) => `[${q(n)},$=>{${c};return ${n}}]`).join(',')}]`)
  if (o.s.length) r.push(`s:${q(o.s)}`)
  if (o.o.length) r.push(`o:[${o.o.map(([n, v]) => `[${q(n)},${Array.isArray(v) ? '[' + v.map(emit).join(',') + ']' : emit(v)}]`).join(',')}]`)
  if (o.c.length) r.push(`c:[${o.c.map(emit).join(',\n')}]`)
  return `{${r.join(',')}}`
}
// dir: the folder with the pages. edit(file, text): the text to use for a file, or null to leave the file out
export function compile(dir, edit = (f, s) => s) {
  let js = '// Made by build.mjs from the QML files of the touchscreen. Do not change by hand.\nconst PAGES = {}, SCRIPTS = {};\n'
  const all = fs.readdirSync(dir).sort(), read = f => fs.readFileSync(path.join(dir, f), 'utf8')
  for (const f of all.filter(f => f.endsWith('.js'))) {
    const s = read(f).replace(/^\.pragma.*$/m, '').replace(/^\.import.*$/mg, '')
    const names = acorn.parse(s, OPT).body.flatMap(n => n.type === 'FunctionDeclaration' ? [n.id.name] : n.type === 'VariableDeclaration' ? n.declarations.map(d => d.id.name) : [])
    js += `SCRIPTS[${q(f)}] = (function () {\n${s}\nreturn {${names.join(',')}}})();\n`
  }
  for (const f of all.filter(f => f.endsWith('.qml'))) {
    const s = edit(f, read(f)); if (s == null) continue
    const { root, imports } = parseQml(f, s); js += `PAGES[${q(f.slice(0, -4))}] = {imports:${q(imports)},root:${emit(root)}};\n`
  }
  return js
}
