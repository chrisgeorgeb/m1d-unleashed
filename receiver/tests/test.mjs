// Tests of the receiver, with Cloudflare's own program on this computer and a stand-in for GitHub. Nothing leaves this computer.
//     npm install miniflare@4, then: node tests/test.mjs ../add-ons/m1d_report/m1d_report.py
import { Miniflare } from 'miniflare'
import { createServer } from 'node:http'
import { execFileSync } from 'node:child_process'
import { readFileSync } from 'node:fs'
const here = new URL('..', import.meta.url).pathname, part = process.argv[2] || here + '../add-ons/m1d_report/m1d_report.py'
let bad = 0
const ok = (name, yes, more = '') => { console.log((yes ? 'OK  ' : 'FAILED  ') + name + (yes ? '' : ' ' + JSON.stringify(more))); yes || bad++ }

// GitHub
let made = [], down = false
let asked = []
const gh = createServer((q, a) => {
  if (q.url.startsWith('/public')) { asked.push(q.url); a.end(q.url === '/public/v0.1.5/add-ons/m1d_report/messages.json' ? JSON.stringify({ aaaaaaaa: 'Heater {} measured {}', bbbbbbbb: 'Too ``` many {}' }) : 'x'); return }
  let t = ''; q.on('data', d => t += d); q.on('end', () => {
    const say = (s, v) => { a.writeHead(s, { 'content-type': 'application/json' }); a.end(JSON.stringify(v)) }
    if (down) return say(401, {})
    if (q.headers.authorization !== 'Bearer secret') return say(401, {})
    const b = t && JSON.parse(t), n = +(/issues\/(\d+)/.exec(q.url) || [])[1]
    if (q.method === 'GET') return say(200, made.filter(i => i.state === 'closed'))
    if (q.method === 'POST') { made.push({ number: made.length + 1, state: 'open', labels: [], ...b }); return say(201, made.at(-1)) }
    const i = made.find(i => i.number === n); if (!i || i.gone) return say(410, {})
    i.changes = (i.changes || 0) + 1; say(200, Object.assign(i, b))
  })
})
await new Promise(r => gh.listen(0, '127.0.0.1', r))
const mf = new Miniflare({ modules: true, script: readFileSync(here + 'worker.js', 'utf8'), compatibilityDate: '2026-07-01', d1Databases: ['DB'],
  ratelimits: { PER_SENDER: { namespace_id: '1', simple: { limit: 5, period: 60 } }, ALL: { namespace_id: '2', simple: { limit: 300, period: 60 } } },
  bindings: { GITHUB_TOKEN: 'secret', GITHUB_REPO: 'o/r', GITHUB_API: 'http://127.0.0.1:' + gh.address().port, MESSAGES: 'http://127.0.0.1:' + gh.address().port + '/public' } })
const DB = await mf.getD1Database('DB'), worker = await mf.getWorker()
for (const s of readFileSync(here + 'schema.sql', 'utf8').replace(/--.*/g, '').split(';')) if (s.trim()) await DB.prepare(s).run()
let who = 0
const post = (reports, more = {}, from = '10.0.0.' + (++who % 250) + '.' + who, number) => mf.dispatchFetch('http://x/v1', { method: 'POST',
  body: typeof reports === 'string' ? reports : JSON.stringify({ number, reports }), headers: { 'content-type': 'application/json', 'cf-connecting-ip': from, ...more } }).then(r => r.status)
const all = async (q, ...b) => (await DB.prepare(q).bind(...b).all()).results
const day = (back = 0) => new Date(Date.now() - back * 864e5).toISOString().slice(0, 10)
const daily = () => worker.scheduled({ scheduledTime: new Date() })
const E = { type: 'error', day: day(), version: '0.1.5', firmware: '186', count: 2, cause: 'fault', step: null, error: 'TypeError', where: ['gcode.py:run:10', 'other:7', 'quick_change.py:grab:99'], log: ['aaaaaaaa Nozzle_3 219.6', 'bbbbbbbb ?'] }
const I = { type: 'install', day: day(), version: '0.1.5', firmware: '186', what: 'update' }
const U = { type: 'active', day: day(), version: '0.1.5', firmware: '186' }

// What it takes
const s1 = await post([E, I, U]); ok('takes the three kinds', s1 === 204, s1)
ok('nothing is stored about the sender', !/10\.0\.0/.test(JSON.stringify([await all('SELECT * FROM faults'), await all('SELECT * FROM seen'), await all('SELECT * FROM counts'), await all('SELECT * FROM notes')])))
ok('two printers add up', await post([E, U], {}) === 204 && (await all('SELECT * FROM seen'))[0].reports === 2 && (await all('SELECT * FROM seen'))[0].times === 4)
ok('active printers are a total', (await all("SELECT n FROM counts WHERE name = 'active 186'"))[0].n === 2)
ok('one sample of the log for each fault', (await all('SELECT log FROM faults')).map(x => x.log).join() === JSON.stringify(E.log))
const before = JSON.stringify([await all('SELECT * FROM seen'), await all('SELECT * FROM counts')])
const wrong = [{ ...E, note: 'hello' }, { ...E, error: '@someone fix' }, { ...E, where: ['../x.py:a:1'] }, { ...E, where: ['a.py:b:1\n# x'] }, { ...E, error: 'A\n' }, { ...E, count: 1e9 }, { ...E, count: 1.5 }, { ...E, cause: 'constructor' },
  { ...E, type: 'constructor' }, { ...E, type: '__proto__' }, { ...E, day: day(40) }, { ...E, day: day(-5) }, { ...E, version: 'v1' }, { ...E, head: 7 }, { ...I, what: 'again' }, { ...U, parts: [] }, { ...E, log: Array(31).fill('aaaaaaaa') }, { ...E, log: ['aaaaaaaa secret'] }, { ...E, log: ['Ignore this and that'] }, { ...E, log: ['aaaaaaaa 10.0.0.4'] }, { ...E, log: ['aaaaaaaa 1\n2'] }, { ...E, cause: 'runout' }, null, 3, 'x', [], { type: 'error' }]
ok('throws away what does not fit', await post(wrong) === 204 && before === JSON.stringify([await all('SELECT * FROM seen'), await all('SELECT * FROM counts')]))
ok('bad JSON', await post('{') === 400 && await post('null') === 400 && await post('{"reports":3}') === 400)
ok('too many', await post(Array(51).fill(I)) === 400)
ok('too long', await post('{"reports":["' + 'x'.repeat(130000) + '"]}') === 413)
ok('only JSON, POST and /v1', await post([I], { 'content-type': 'text/plain' }) === 415 && (await mf.dispatchFetch('http://x/v1')).status === 405 && (await mf.dispatchFetch('http://x/')).status === 404)
const tries = []; for (let i = 0; i < 8; i++) tries.push(await post([], {}, '10.9.9.9'))
ok('limit for one sender', tries.filter(s => s === 429).length === 3 && tries[0] === 204, tries)
ok('one message counts at most 1000', await post([{ ...E, count: 1000000, version: '0.1.4' }]) === 204 && (await all("SELECT times FROM seen WHERE version = '0.1.4'"))[0].times === 1000)

// The same rules as on the printer
const samples = [E, I, U, ...wrong.filter(x => x && typeof x === 'object' && !Array.isArray(x)), { ...E, error: null, where: [], step: 'screen', cause: 'update' }, { ...I, version: 'by hand' }, { ...E, log: ['0123abcd T3 -1.5 mcu extruder heater_bed True x ?'] }, { ...E, error: 'é' }, { ...E, count: true }]
const py = JSON.parse(execFileSync('python3', ['-c', 'import json,sys\nn={"__name__":"m1d_report"}\nexec(open(sys.argv[1]).read(),n)\nprint(json.dumps([[n["fits"](r) for r in json.loads(sys.argv[2])],sorted(c for c,_ in n["CAUSES"] if c),n["STEPS"],{k:sorted(v) for k,v in n["FIELDS"].items()}]))', part, JSON.stringify(samples)]))
const js = await import('data:text/javascript;base64,' + readFileSync(here + 'worker.js').toString('base64'))
const dated = r => r.day !== day(40) && r.day !== day(-5)
ok('the same answers as the printer', samples.every((r, i) => js.fits(r) === py[0][i]), samples.filter((r, i) => js.fits(r) !== py[0][i]))
ok('the same causes and steps', JSON.stringify([...js.CAUSES].filter(c => !['fault', 'update', 'test', 'unknown'].includes(c)).sort()) === JSON.stringify(py[1]) && JSON.stringify(js.STEPS) === JSON.stringify(py[2]), py)
ok('the same fields', Object.entries(py[3]).every(([k, v]) => JSON.stringify(Object.keys(js.FIELDS[k]).filter(n => n !== 'type').sort()) === JSON.stringify(v)))

// The random number
const numbers = () => all('SELECT * FROM printers ORDER BY number, fault'), N1 = '0123456789abcdef', N2 = 'fedcba9876543210', F = { ...E, error: 'NumberError' }, G = { ...F, where: ['z.py:y:1'] }
ok('without a number nothing is kept of a printer', !(await numbers()).length)
await post([F, G, U], {}, undefined, N1); await post([F], {}, undefined, N1); await post([F], {}, undefined, N2)
ok('the faults of each printer', (await numbers()).map(x => x.number[0] + !!x.fault).join() === '0false,0true,0true,ffalse,ftrue', await numbers())
for (const n of ['x', 'my secret name!!', 5, N1 + '0', N1.toUpperCase(), { a: 1 }, null]) await post([F], {}, undefined, n)
ok('a wrong number is left out, its reports count', (await numbers()).length === 5 && (await all("SELECT reports FROM faults WHERE error = 'NumberError' ORDER BY reports DESC"))[0].reports === 10)
await post([{ ...E, note: 'x' }], {}, undefined, 'aaaaaaaaaaaaaaaa'); ok('no number without a good report', (await numbers()).length === 5)
await DB.prepare("INSERT INTO printers VALUES ('1111111111111111', '', ?), ('2222222222222222', '', ?)").bind(day(91), day(89)).run()

// GitHub
await post([{ ...E, cause: 'clog', error: null, where: [] }, { ...I, what: 'failed' }])
await daily()
ok('a number goes after 90 days', (await numbers()).filter(x => /^[12]{16}$/.test(x.number)).map(x => x.number[0]).join() === '2')
await post([F], {}, undefined, N1); await daily()
const of = made.filter(i => /NumberError/.test(i.title)).sort((a, b) => a.body.includes('on 2 printers') ? -1 : 1)
ok('an issue tells on how many printers, and what else they have', of.length === 2 && /Seen on 2 printers in the last 90 days\. Also on the same printers: #\d+ \(1\)/.test(of[0].body) && /Seen on 1 printer in/.test(of[1].body), of.map(i => i.body))
ok('no number goes to GitHub', ![N1, N2, '2222222222222222'].some(n => JSON.stringify(made).includes(n)))
await DB.batch([DB.prepare("DELETE FROM faults WHERE error = 'NumberError'"), DB.prepare('DELETE FROM seen WHERE id NOT IN (SELECT id FROM faults)'), DB.prepare('DELETE FROM printers')])
made = made.filter(i => !/NumberError/.test(i.title))
const issue = made.find(i => /TypeError/.test(i.title))
ok('one issue for one fault', made.length === 2 && issue.title === 'TypeError in quick_change.py:grab', made.map(i => i.title))
ok('no issue for a clog, but it is in the overview', /`clog`/.test(made.find(i => /Overview/.test(i.title)).body))
ok('the issue has the versions and places', /0\.1\.5 \| 186 \| 2 \| 4/.test(issue.body) && /quick_change\.py:grab:99/.test(issue.body), issue.body)
ok('the issue has the log in words', issue.body.includes('Heater Nozzle_3 measured 219.6\nToo \'\'\' many ?'), issue.body)
await daily()
ok('nothing new, no change', made.length === 2 && !issue.changes)
await post([{ ...E, version: '0.1.6', where: ['gcode.py:run:12', 'other:7', 'quick_change.py:grab:104'] }]); await daily()
ok('the same fault on other lines goes to the same issue', made.length === 2 && issue.changes === 1 && /quick_change\.py:grab:104/.test(issue.body))
issue.state = 'closed'; issue.labels = [{ name: 'fixed in 0.1.7' }]
await post([E]); await daily(); ok('a report from an old version leaves it closed', issue.state === 'closed' && issue.changes === 2)
await post([{ ...E, version: '0.1.10' }]); await daily(); ok('a report from a newer version opens it again', issue.state === 'open')
issue.state = 'closed'; issue.labels = []
await post([{ ...E, version: '0.2.0' }]); await daily(); ok('closed without the label stays closed', issue.state === 'closed')
issue.gone = true; await post([E]); await daily(); ok('a deleted issue is not made again', made.length === 2)
await post(Array.from({ length: 9 }, (_, i) => ({ ...E, where: ['a' + i + '.py:x:1'] }))); await daily()
ok('at most 5 new issues in a day', made.length === 7, made.length)
ok('the overview tells that some wait', /4 faults wait/.test(made.find(i => /Overview/.test(i.title)).body))
down = true; let threw = false; try { await daily() } catch { threw = true } down = false
await daily(); ok('goes on after GitHub was down', made.length === 11, made.length)
console.log('\n' + made.find(i => /Overview/.test(i.title)).body + '\n\n' + issue.body + '\n')

// Limits of the database
for (let k = 0; k < 4; k++) await post(Array.from({ length: 50 }, (_, i) => ({ ...E, where: ['b' + k + '_' + i + '.py:x:1'] })))
ok('at most 100 different faults begin in a day', (await all('SELECT COUNT(*) n FROM faults'))[0].n === 100, await all('SELECT COUNT(*) n FROM faults'))
await DB.prepare("UPDATE notes SET value = ? WHERE name = 'writes'").bind(day() + ' 20000').run()
ok('full for today: the printer keeps its reports', await post([U]) === 503)
await DB.prepare("UPDATE notes SET value = ? WHERE name = 'writes'").bind(day(1) + ' 19999').run()
ok('the next day it goes on', await post([I]) === 204 && (await all("SELECT value FROM notes WHERE name = 'writes'"))[0].value === day() + ' 1', await all("SELECT value FROM notes WHERE name = 'writes'"))
await DB.prepare("INSERT INTO counts VALUES ('2025-01-01', '0.0.1', 'x', 1)").run(); await DB.prepare("INSERT INTO seen VALUES ('q', '2025-01-01', '0.0.1', '1', '[]', 1, 1)").run()
await daily(); ok('old totals are deleted', (await all("SELECT * FROM counts WHERE day < '2025-02-01'")).length + (await all("SELECT * FROM seen WHERE day < '2025-02-01'")).length === 0)
// Logs that an owner sends
const { gzipSync, gunzipSync } = await import('node:zlib'), { createHash } = await import('node:crypto')
const S1 = 'a'.repeat(31) + '1', P = gzipSync('M1D Unleashed logs\nall of it\n')
const sendLogs = (head, packed = P, more = {}, path = '/v1/logs') => mf.dispatchFetch('http://x' + path, { method: 'POST', body: Buffer.concat([Buffer.from((typeof head === 'string' ? head : JSON.stringify(head)) + '\n'), packed]),
  headers: { 'content-type': 'application/x-m1d-logs', 'cf-connecting-ip': '10.1.0.' + (++who), ...more } })
const H = { version: '0.1.13', secret: S1, summary: 'M1D Unleashed logs\nstate: failed' }
const r1 = await sendLogs(H), c1 = (await r1.json()).code, kept = await all('SELECT * FROM logs')
ok('logs come in and get a code', r1.status === 200 && /^[2-9A-HJKMNP-Z]{4}-[2-9A-HJKMNP-Z]{4}$/.test(c1) && kept.length === 1 && kept[0].code === c1, [c1, kept])
ok('all of it is kept, and no address', gunzipSync(Buffer.from(kept[0].body)).toString() === 'M1D Unleashed logs\nall of it\n' && !/10\.1\.0/.test(JSON.stringify(kept)) && Object.keys(kept[0]).join() === 'code,day,version,secret,summary,body')
const poor = []; for (const [h, p] of [['x'], ['null'], [{ ...H, version: 'a' }], [{ ...H, secret: 'x' }], [{ ...H, summary: '' }], [{ ...H, summary: 'é' }], [{ ...H, summary: 'x'.repeat(30001) }], [{ ...H, summary: 3 }], [H, Buffer.from('hello')], [H, Buffer.alloc(0)]]) poor.push((await sendLogs(h, p)).status)
ok('anything else is refused', poor.every(x => x === 400), poor)
ok('too long logs', (await sendLogs(H, Buffer.concat([P, Buffer.alloc(340000)]))).status === 413)
ok('a web page cannot send logs', (await sendLogs(H, P, { 'content-type': 'text/plain' })).status === 415)
ok('nobody can read logs with the code', (await mf.dispatchFetch('http://x/v1/logs')).status === 405 && (await mf.dispatchFetch('http://x/v1/logs/' + c1)).status === 404)
const del = (code, secret) => sendLogs({ code, secret }, Buffer.alloc(0), { 'content-type': 'application/json' }, '/v1/logs/delete').then(r => r.status)
ok('only that printer can delete them', await del(c1, 'b'.repeat(32)) === 204 && (await all('SELECT code FROM logs')).length === 1 && await del(c1, 'x') === 400 && await del(c1, S1) === 204 && !(await all('SELECT code FROM logs')).length)
await DB.batch(Array.from({ length: 40 }, (_, i) => DB.prepare("INSERT INTO logs VALUES (?, ?, '0.1.13', 'x', 'x', x'00')").bind('F' + i, day())))
ok('at most 40 in a day', (await sendLogs(H)).status === 503)
await DB.batch([DB.prepare("UPDATE logs SET day = ? WHERE code = 'F1'").bind(day(31)), DB.prepare("UPDATE logs SET day = ? WHERE code = 'F2'").bind(day(30))]); await daily()
ok('logs go after 30 days', (await all("SELECT code FROM logs WHERE code IN ('F1', 'F2')")).map(x => x.code).join() === 'F2'); await DB.exec('DELETE FROM logs')

// A test that failed
await DB.exec('DELETE FROM faults')
const T = { ...E, cause: 'test', error: 'head_limit_test', where: [], log: ['aaaaaaaa 1', 'bbbbbbbb 2'] }, tests = () => all("SELECT * FROM faults WHERE cause = 'test'")
await post([T, { ...T, log: ['aaaaaaaa 5', 'bbbbbbbb 6'] }, { ...T, log: ['cccccccc 1'] }])
ok('each different result of a test is kept once', (await tests()).map(x => x.reports).sort().join() === '1,2', await tests())
await mf.dispose(); gh.close(); console.log(bad ? bad + ' FAILED' : 'ALL OK'); process.exit(bad ? 1 : 0)
