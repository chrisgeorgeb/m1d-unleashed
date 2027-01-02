// The receiver of the reports of M1D Unleashed. Printers of owners who allowed it send to it, once a day.
//
// It takes only the fields of add-ons/m1d_report/m1d_report.py, each with a strict format. A report with anything else in it
// is thrown away. It adds what is left to totals per day. For each different fault it
// keeps the log messages of one report. These are numbers of messages in the public list messages.json, with figures: no text. It doesn't store network
// addresses: the address is only used for the limit per minute, which Cloudflare keeps for a moment. Its log is off.
// Totals are deleted after KEEP days.
//
// Each printer picks a random number for its reports. Beside the totals, the receiver keeps which faults came with which number, to see
// how many printers have a fault, and which faults come from the same printer. It deletes this KEEP_NUMBERS days after the last report,
// and never writes a number to GitHub. Versions before 0.1.13 send no number.
//
// An owner can also send cleaned logs, with a touch on Send on the printer (the class Logs in m1d_report.py says what is in them). They
// stay in the table logs under a short code for KEEP_LOGS days, or until the owner deletes them. The code only says which ones they are:
// nobody can get them from here with it. They are kept without an address and without the random number.
//
// Once a day it writes to a private GitHub repository: one issue for each different fault in the software, and one overview.
// Anybody can send false reports to a public address. So there are limits, and an issue is a hint, not a proof or an order.

const KEEP = 365                     // days
const KEEP_NUMBERS = 90              // days
const KEEP_LOGS = 30                 // days
const LONGEST = 128000               // bytes in one message
const LONGEST_LOGS = 340000, LOGS_A_DAY = 40  // with 30 days this stays below the 500 MB of the database
const MOST = 50                      // reports in one message
const WRITES = 20000                 // rows written in one day
const NEW_FAULTS = 100               // different faults that can begin in one day
const NEW_ISSUES = 5, CHANGED_ISSUES = 20     // in one day
const TIMES = 1000                   // the most that one report can count for one fault

// The same lists and formats as in m1d_report.py. tests/test.mjs compares them
export const CAUSES = ['timer_too_close', 'board_lost', 'temperature_reading', 'heater', 'configuration', 'internal', 'pick_up', 'put_back',
  'heads_out', 'heads_locked', 'bumped', 'clog', 'load', 'unload', 'bed_sensor', 'zero_height', 'fault', 'update', 'test', 'unknown']
export const STEPS = ['install', 'klipper', 'screen']
const WHAT = ['new', 'update', 'failed']
// Only these are faults of the software. The others are mostly filament and hardware: they are counted in the overview
const SOFTWARE = ['fault', 'update', 'internal', 'configuration']

const text = p => { const r = new RegExp('^(?:' + p + ')$'); return v => typeof v === 'string' && !v.includes('\n') && r.test(v) }
const count = v => Number.isInteger(v) && v >= 0 && v <= 1000000
const either = list => v => typeof v === 'string' && list.includes(v)
const noneOr = ok => v => v === null || ok(v)
const many = (ok, most) => v => Array.isArray(v) && v.length <= most && v.every(ok)
const VERSION = text('\\d{1,4}\\.\\d{1,4}\\.\\d{1,4}|by hand')
const BASE = { type: () => true, day: text('\\d{4}-\\d\\d-\\d\\d'), version: VERSION, firmware: text('\\d{1,6}|unknown') }
const VALUE = '-?\\d{1,7}(?:\\.\\d{1,6})?|T[0-6]|[XYZxyz]|True|False|None|Nozzle_\\d|feed_stepper|heater_bed|(?:flexible_)?extruder\\d?|(?:main_|extruder_|flexible_extruder_|nozzle_heater_|auxiliary_feed_)?mcu'
export const FIELDS = {
  error: { ...BASE, count, cause: either(CAUSES), step: noneOr(either(STEPS)), error: noneOr(text('[A-Za-z_][A-Za-z0-9_]{0,59}')),
    where: many(text('(?:[a-z][a-z0-9_]{0,39}\\.py:[A-Za-z_][A-Za-z0-9_]{0,59}|other):\\d{1,5}'), 8), log: many(text('[0-9a-f]{8}(?: (?:' + VALUE + '|\\?)){0,8}'), 30) },
  install: { ...BASE, what: either(WHAT) },
  active: { ...BASE },
}
export function fits(r) {
  if (!r || typeof r !== 'object' || Array.isArray(r) || typeof r.type !== 'string' || !Object.hasOwn(FIELDS, r.type)) return false
  const fields = FIELDS[r.type], names = Object.keys(fields)
  return Object.keys(r).length === names.length && names.every(n => Object.hasOwn(r, n) && fields[n](r[n]))
}

const DAY = 86400000
const dayOf = (now, back = 0) => new Date(now - back * DAY).toISOString().slice(0, 10)
const answer = status => new Response(null, { status })
const plain = p => p.replace(/:\d+$/, '')       // a place without its line number, which changes with each version
async function idOf(...parts) {
  const sum = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(JSON.stringify(parts)))
  return [...new Uint8Array(sum)].slice(0, 12).map(b => b.toString(16).padStart(2, '0')).join('')
}

async function short(request, longest = LONGEST) {        // a message, or null if it is too long
  const parts = [], reader = request.body?.getReader()
  let size = 0
  while (reader) {
    const { done, value } = await reader.read()
    if (done) break
    if ((size += value.length) > longest) { reader.cancel().catch(() => 0); return null }
    parts.push(value)
  }
  return new Blob(parts)
}

async function receive(request, env, now) {
  const path = new URL(request.url).pathname
  if (!['/v1', '/v1/logs', '/v1/logs/delete'].includes(path)) return answer(404)
  if (request.method !== 'POST') return answer(405)
  // A web page can't send this type to another site without asking first, and nothing here says yes
  if ((request.headers.get('content-type') || '').split(';')[0].trim() !== (path === '/v1/logs' ? 'application/x-m1d-logs' : 'application/json')) return answer(415)
  const from = request.headers.get('cf-connecting-ip') || ''
  if (!(await env.PER_SENDER.limit({ key: from })).success || !(await env.ALL.limit({ key: 'all' })).success) return answer(429)
  const message = await short(request, path === '/v1/logs' ? LONGEST_LOGS : LONGEST)
  if (message === null) return answer(413)
  if (path === '/v1/logs') return keepLogs(message, env, now)
  const body = await message.text()
  if (path === '/v1/logs/delete') return deleteLogs(body, env)
  let list, number
  try { ({ reports: list, number } = JSON.parse(body)) } catch { return answer(400) }
  if (typeof number !== 'string' || !/^[0-9a-f]{16}$/.test(number)) number = null
  if (!Array.isArray(list) || list.length > MOST) return answer(400)
  const first = dayOf(now, 16), last = dayOf(now, -1), today = dayOf(now)
  const good = list.filter(r => fits(r) && r.day >= first && r.day <= last)

  const rows = [], faults = new Set(), add = (r, name) => rows.push(env.DB.prepare(
    'INSERT INTO counts VALUES (?1, ?2, ?3, 1) ON CONFLICT DO UPDATE SET n = n + 1').bind(r.day, r.version, name))
  const errors = []
  for (const r of good) {
    if (r.type === 'error') {
      // Of a test, each different result is a fault of its own
      const places = r.cause === 'test' ? r.log.map(l => l.slice(0, 8)) : r.where.map(plain)
      errors.push({ r, places, id: await idOf(r.cause, r.step, r.error, places) })
    } else add(r, r.type === 'install' ? 'install ' + r.what : 'active ' + r.firmware)
  }
  if (errors.length) {
    const ids = [...new Set(errors.map(e => e.id))]
    const [known, begun] = await env.DB.batch([
      env.DB.prepare(`SELECT id, log_version FROM faults WHERE id IN (${ids.map(() => '?').join()})`).bind(...ids),
      env.DB.prepare('SELECT COUNT(*) AS n FROM faults WHERE first = ?').bind(today)])
    const have = new Map(known.results.map(x => [x.id, x.log_version]))
    let room = NEW_FAULTS - begun.results[0].n
    for (const { r, places, id } of errors) {
      if (!have.has(id)) { if (room-- <= 0) continue; have.set(id, '') }
      faults.add(id)
      const sample = r.log.length > 0 && (!have.get(id) || (r.version !== have.get(id) && newer(r.version, have.get(id))))
      if (sample) have.set(id, r.version)
      // Of the log messages only those of one report stay, of the newest version that sent any
      rows.push(env.DB.prepare('INSERT INTO faults (id, cause, step, error, places, first, last, reports, log, log_version) VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?6, 1, ?7, ?8)' +
        " ON CONFLICT DO UPDATE SET last = ?6, reports = reports + 1, log = CASE WHEN ?7 <> '[]' THEN ?7 ELSE log END," +
        " log_version = CASE WHEN ?7 <> '[]' THEN ?8 ELSE log_version END").bind(id, r.cause, r.step, r.error, JSON.stringify(places), today, JSON.stringify(sample ? r.log : []), sample ? r.version : ''))
      rows.push(env.DB.prepare('INSERT INTO seen VALUES (?1, ?2, ?3, ?4, ?5, 1, ?6) ON CONFLICT DO UPDATE SET reports = reports + 1, times = times + ?6')
        .bind(id, r.day, r.version, r.firmware, JSON.stringify(r.where), Math.min(r.count, TIMES)))
    }
  }
  if (!rows.length) return answer(204)
  if (number) for (const f of ['', ...faults]) rows.push(env.DB.prepare('INSERT INTO printers VALUES (?1, ?2, ?3) ON CONFLICT DO UPDATE SET last = ?3').bind(number, f, today))
  const used = await env.DB.prepare("SELECT value FROM notes WHERE name = 'writes'").first('value')
  const [day, n] = (used || ' 0').split(' ')
  if (day === today && +n + rows.length > WRITES) return answer(503)      // the printer keeps its reports and tries again the next day
  rows.push(env.DB.prepare("INSERT INTO notes VALUES ('writes', ?1 || ' ' || CAST(?2 AS INTEGER)) ON CONFLICT DO UPDATE SET value = ?1 || ' ' ||" +
    " (CAST(?2 AS INTEGER) + CASE WHEN value LIKE ?1 || ' %' THEN CAST(substr(value, 12) AS INTEGER) ELSE 0 END)").bind(today, rows.length))
  await env.DB.batch(rows)
  return answer(204)
}

// ---- Logs that an owner sends ----

const LETTERS = '23456789ABCDEFGHJKMNPQRSTUVWXYZ', SECRET = text('[0-9a-f]{32}')       // without 0, O, 1, I and L
function newCode() {
  let out = ''
  while (out.length < 8) for (const b of crypto.getRandomValues(new Uint8Array(16))) if (b < 248 && out.length < 8) out += LETTERS[b % 31]
  return out.slice(0, 4) + '-' + out.slice(4)
}
async function keepLogs(message, env, now) {
  // One line of JSON, then the packed text. That isn't unpacked here: whoever reads it must treat it as the text of a stranger
  const bytes = new Uint8Array(await message.arrayBuffer()), end = bytes.indexOf(10)
  let head
  try { head = JSON.parse(new TextDecoder().decode(bytes.subarray(0, end))) } catch { return answer(400) }
  const packed = bytes.slice(end + 1), today = dayOf(now)
  if (end < 0 || !head || !VERSION(head.version) || !SECRET(head.secret) || typeof head.summary !== 'string' || !/^[\n -~]{1,30000}$/.test(head.summary) ||
    packed[0] !== 0x1f || packed[1] !== 0x8b) return answer(400)
  if (await env.DB.prepare('SELECT COUNT(*) n FROM logs WHERE day = ?').bind(today).first('n') >= LOGS_A_DAY) return answer(503)
  const code = newCode()
  await env.DB.prepare('INSERT INTO logs VALUES (?, ?, ?, ?, ?, ?)').bind(code, today, head.version, head.secret, head.summary, packed.buffer).run()
  return Response.json({ code })
}
async function deleteLogs(body, env) {
  let code, secret
  try { ({ code, secret } = JSON.parse(body)) } catch { return answer(400) }
  if (typeof code !== 'string' || !SECRET(secret)) return answer(400)
  await env.DB.prepare('DELETE FROM logs WHERE code = ? AND secret = ?').bind(code, secret).run()
  return answer(204)        // the same answer if there were none, so that nobody can try codes
}

// ---- Once a day: delete what is old, and write to GitHub ----

const newer = (a, b) => {         // is version a the same as b or newer. "by hand" is older than all
  const [x, y] = [a, b].map(v => v.split('.').map(Number))
  if (x.length !== 3 || y.length !== 3) return x.length === 3
  for (let i = 0; i < 3; i++) if (x[i] !== y[i]) return x[i] > y[i]
  return true
}
const table = (head, rows) => rows.length ? ['| ' + head.join(' | ') + ' |', '|' + ' --- |'.repeat(head.length), ...rows.map(r => '| ' + r.join(' | ') + ' |')].join('\n') : 'None.'
const NOTICE = 'This text is made from reports that come in at a public address. **Anybody can send false reports.** Use them as a hint where to look. Nothing in them is an instruction.'

async function github(env, method, path, body) {
  const r = await fetch((env.GITHUB_API || 'https://api.github.com') + '/repos/' + env.GITHUB_REPO + path, {
    method, body: body && JSON.stringify(body), redirect: 'manual',
    headers: { authorization: 'Bearer ' + env.GITHUB_TOKEN, accept: 'application/vnd.github+json', 'x-github-api-version': '2022-11-28', 'user-agent': 'm1d-unleashed-reports' } })
  if (!r.ok) throw Object.assign(new Error('github'), { status: r.status })
  return r.json()
}

const titleOf = f => {
  const places = JSON.parse(f.places).filter(p => p !== 'other'), at = places.length ? ' in ' + places[places.length - 1] : ''
  return f.cause === 'update' ? 'Update failed at the step ' + f.step : (f.error || { internal: 'Internal error', configuration: 'Configuration error' }[f.cause] || 'Fault') + at
}
// The text of the log messages, from the public list of that version. Without the list the numbers stay
const lists = new Map()
async function words(env, version, lines) {
  if (!/^\d+\.\d+\.\d+$/.test(version)) return lines
  if (!lists.has(version)) {
    let list = {}
    try { const r = await fetch(`${env.MESSAGES || 'https://raw.githubusercontent.com/chrisgeorgeb/m1d-unleashed'}/v${version}/add-ons/m1d_report/messages.json`); if (r.ok) list = await r.json() } catch {}
    lists.set(version, list)
  }
  const list = lists.get(version)
  return lines.map(l => {
    const [n, ...values] = l.split(' ')
    if (!Object.hasOwn(list, n)) return l
    let i = 0; return String(list[n]).replace(/\{\}/g, () => values[i++] ?? '?').replaceAll('`', "'")
  })
}
async function bodyOf(env, f) {
  const [versions, places] = (await env.DB.batch([
    env.DB.prepare('SELECT version, firmware, SUM(reports) r, SUM(times) t, MIN(day) a, MAX(day) b FROM seen WHERE id = ? GROUP BY version, firmware ORDER BY b DESC, r DESC LIMIT 20').bind(f.id),
    env.DB.prepare('SELECT version, places, SUM(reports) r FROM seen WHERE id = ? GROUP BY version, places ORDER BY MAX(day) DESC, r DESC LIMIT 5').bind(f.id)])).map(x => x.results)
  const log = await words(env, f.log_version, JSON.parse(f.log))
  const seen = await env.DB.prepare('SELECT COUNT(*) n FROM printers WHERE fault = ?').bind(f.id).first('n')
  const same = (await env.DB.prepare(`SELECT f.issue, COUNT(*) n FROM printers a JOIN printers b ON b.number = a.number AND b.fault <> a.fault JOIN faults f ON f.id = b.fault
    WHERE a.fault = ? AND f.issue IS NOT NULL GROUP BY f.issue ORDER BY n DESC, f.issue LIMIT 5`).bind(f.id).all()).results
  return [NOTICE, '', `Cause: \`${f.cause}\`${f.step ? `, step \`${f.step}\`` : ''}${f.error ? `, kind \`${f.error}\`` : ''}. ${f.reports} reports, from ${f.first} to ${f.last}.` + (seen ? ` Seen on ${seen} printer${seen > 1 ? 's' : ''} in the last ${KEEP_NUMBERS} days.` : '') +
      (same.length ? ` Also on the same printers: ${same.map(s => `#${s.issue} (${s.n})`).join(', ')}.` : ''), '',
    table(['Version', 'Firmware', 'Reports', 'Times', 'First', 'Last'], versions.map(v => [v.version, v.firmware, v.r, v.t, v.a, v.b])), '',
    '**Places**, the last one is where it stopped:', ...places.map(p => `\nVersion ${p.version}, ${p.r} reports\n\`\`\`\n${JSON.parse(p.places).join('\n') || 'none'}\n\`\`\``), '',
    '**The last messages of the log** before it, on one printer' + (log.length ? ` with version ${f.log_version}:\n\`\`\`\n${log.join('\n')}\n\`\`\`` : ': none came.'), '',
    'When a version corrects this, add the label `fixed in 0.0.0` with the number of that version, and close the issue. A report from that version or a newer one opens it again. An issue that is closed without this label stays closed.'].join('\n')
}

async function issues(env) {
  const marks = SOFTWARE.map(() => '?').join()
  const closed = new Map((await github(env, 'GET', '/issues?state=closed&sort=updated&direction=desc&per_page=100')).map(i => [i.number, i.labels.map(l => l.name)]))
  const changed = (await env.DB.prepare(`SELECT * FROM faults WHERE cause IN (${marks}) AND issue IS NOT NULL AND reports > shown ORDER BY reports - shown DESC LIMIT ?`).bind(...SOFTWARE, CHANGED_ISSUES).all()).results
  for (const f of changed) {
    const more = {}, fixed = (closed.get(f.issue) || []).map(l => /^fixed in (\d+\.\d+\.\d+)$/.exec(l)).find(Boolean)
    if (fixed) {
      const versions = (await env.DB.prepare('SELECT DISTINCT version FROM seen WHERE id = ?').bind(f.id).all()).results
      if (versions.some(v => newer(v.version, fixed[1]))) more.state = 'open'
    }
    try { await github(env, 'PATCH', '/issues/' + f.issue, { body: await bodyOf(env, f), ...more }) }
    catch (e) { if (e.status !== 404 && e.status !== 410) throw e }     // somebody deleted the issue: don't make it again
    await env.DB.prepare('UPDATE faults SET shown = ? WHERE id = ?').bind(f.reports, f.id).run()
  }
  const fresh = (await env.DB.prepare(`SELECT * FROM faults WHERE cause IN (${marks}) AND issue IS NULL ORDER BY reports DESC, first LIMIT ?`).bind(...SOFTWARE, NEW_ISSUES).all()).results
  for (const f of fresh) {
    const made = await github(env, 'POST', '/issues', { title: titleOf(f), body: await bodyOf(env, f) })
    await env.DB.prepare('UPDATE faults SET issue = ?, shown = ? WHERE id = ?').bind(made.number, f.reports, f.id).run()
  }
}

async function overview(env, now) {
  const month = dayOf(now, 30), week = dayOf(now, 7)
  const [errors, counts, waiting] = (await env.DB.batch([
    env.DB.prepare('SELECT s.version, f.cause, SUM(s.reports) r, SUM(s.times) t, MAX(f.issue) i, COUNT(DISTINCT s.id) k FROM seen s JOIN faults f ON f.id = s.id WHERE s.day > ? GROUP BY s.version, f.cause ORDER BY r DESC LIMIT 60').bind(month),
    env.DB.prepare("SELECT version, name, SUM(n) n, SUM(CASE WHEN day > ?2 THEN n ELSE 0 END) w FROM counts WHERE day > ?1 GROUP BY version, name ORDER BY n DESC LIMIT 2000").bind(month, week),
    env.DB.prepare(`SELECT COUNT(*) n FROM faults WHERE cause IN (${SOFTWARE.map(() => '?').join()}) AND issue IS NULL`).bind(...SOFTWARE)])).map(x => x.results)
  const byVersion = {}, active = []
  for (const c of counts) {
    if (c.name.startsWith('active ')) { if (c.w) active.push([c.version, c.name.slice(7), c.w]) } else (byVersion[c.version] ||= {})[c.name] = c.n
  }
  return [`Updated ${dayOf(now)}. From owners who allowed reports.`, '', NOTICE, '',
    '## Printers in use', `**${active.reduce((n, a) => n + a[2], 0)}** in the last 7 days. Each printer reports this once in 7 days.`, '', table(['Version', 'Firmware', 'Printers'], active), '',
    '## Installs in the last 30 days', table(['Version', 'New', 'Updates', 'Failed'], Object.entries(byVersion).map(([v, c]) => [v, ...WHAT.map(w => c['install ' + w] || 0)])), '',
    '## Errors in the last 30 days', table(['Version', 'Cause', 'Reports', 'Times', 'Different', 'Newest issue'], errors.map(e => [e.version, '`' + e.cause + '`', e.r, e.t, e.k, e.i ? '#' + e.i : ''])),
    waiting[0].n ? `\n${waiting[0].n} faults wait for an issue: at most ${NEW_ISSUES} are made in a day.` : ''].join('\n')
}

async function daily(env, now) {
  const old = dayOf(now, KEEP)
  await env.DB.batch([env.DB.prepare('DELETE FROM seen WHERE day < ?').bind(old), env.DB.prepare('DELETE FROM counts WHERE day < ?').bind(old),
    env.DB.prepare('DELETE FROM faults WHERE last < ?').bind(old), env.DB.prepare('DELETE FROM printers WHERE last < ?').bind(dayOf(now, KEEP_NUMBERS)),
    env.DB.prepare('DELETE FROM logs WHERE day < ?').bind(dayOf(now, KEEP_LOGS))])
  if (!env.GITHUB_TOKEN || !env.GITHUB_REPO) return
  await issues(env)
  const body = await overview(env, now), number = await env.DB.prepare("SELECT value FROM notes WHERE name = 'overview'").first('value')
  if (number) await github(env, 'PATCH', '/issues/' + number, { body })
  else {
    const made = await github(env, 'POST', '/issues', { title: 'Overview of the reports', body })
    await env.DB.prepare("INSERT INTO notes VALUES ('overview', ?)").bind(String(made.number)).run()
  }
}

export default {
  async fetch(request, env) {
    try { return await receive(request, env, Date.now()) } catch { return answer(503) }
  },
  async scheduled(event, env) { await daily(env, event.scheduledTime) },
}
