// The whole program in a real browser, against a pretend printer with the package's real m1d.py.
//     npm install puppeteer-core && node test/window.mjs [FOLDER_FOR_PICTURES]
// Needs Linux with Go, Python and Chrome (another place: CHROME=...). About a minute.
import p from 'puppeteer-core'; import { spawn, execFileSync } from 'child_process'; import rl from 'readline'; import http from 'http'; import fs from 'fs'
const here = new URL('..', import.meta.url).pathname, pics = process.argv[2], OUT = here + 'out/test/'; let bad = 0
const ok = (n, c, w) => { console.log(c ? 'OK  ' : 'FAIL', n, c ? '' : w || ''); if (!c) bad++ }, wait = ms => new Promise(r => setTimeout(r, ms))
const go = (...a) => execFileSync('go', a, { cwd: here, stdio: 'inherit' })
fs.mkdirSync(OUT, { recursive: true }); go('build', '-o', OUT + 'ssh', './test/ssh')
const pp = spawn('python3', ['-B', here + 'test/pretend_printer.py', here + '..', OUT + 'ssh'], { stdio: ['pipe', 'pipe', 'inherit'] }), lines = rl.createInterface(pp.stdout)[Symbol.asyncIterator]()
const next = async () => JSON.parse((await lines.next()).value), say = async w => { pp.stdin.write(w + '\n'); return next() }, P = await next()
go('build', '-o', OUT + 'setup', '.')
const start = async () => { const s = spawn(OUT + 'setup', ['-no-browser', '-look', '127.0.0.1', '-ssh', P.ssh, '-moonraker', P.moonraker, '-from', 'http://127.0.0.1:' + P.github]); s.gone = new Promise(r => s.on('exit', () => r(true))); return [s, (await rl.createInterface(s.stdout)[Symbol.asyncIterator]().next()).value] }
let [s, at] = await start()
const b = await p.launch({ executablePath: process.env.CHROME || '/usr/bin/google-chrome', args: ['--no-sandbox'], headless: 'new' }), g = await b.newPage(); await g.setViewport({ width: 760, height: 760, deviceScaleFactor: pics ? 2 : 1 })
g.on('pageerror', e => ok('no fault in the page', false, String(e)))
const text = () => g.evaluate(() => document.getElementById('view').innerText)
const has = async (w, t = 40000) => { try { await g.waitForFunction(w => document.getElementById('view').innerText.includes(w), { timeout: t }, w); return true } catch { console.log('   the page says:', await text()); return false } }
const click = w => g.evaluate(w => { const x = [...document.querySelectorAll('button')].find(b => b.innerText.startsWith(w)); if (!x || x.disabled) return false; x.click(); return true }, w)
const tick = () => g.evaluate(() => document.getElementById('agree').click())
const asks = () => has('Help improve by allowing'), press = async w => { await asks(); return click(w) }
let n = 0; const snap = async name => { if (!pics) return; for (const v of ['light', 'dark']) { await g.emulateMediaFeatures([{ name: 'prefers-color-scheme', value: v }]); await g.screenshot({ path: `${pics}/${String(n).padStart(2, '0')}-${name}-${v}.png`, fullPage: true }) } n++ }
const sign = async w => { await g.waitForSelector('#pass'); await g.type('#pass', w); await click('Sign in') }, enter = async () => { await has('Sovol M1D'); await click('Sovol M1D'); await sign('right') }
const same = c => c.printer && c.screen, exits = () => Promise.race([s.gone, wait(12000)])
try {
  await g.goto(at); ok('finds the printer', await has('Sovol M1D')); await snap('find')
  await say('none'); await click('Sovol M1D'); await sign('wrong'); ok('wrong password: says so', await has('refused this password')); await snap('password'); await sign('right')
  ok('nothing is published: says so', await has('no version to download')); await say('release'); await say('damaged'); await click('Try again'); ok('damaged download: says so', await has('The download is damaged')); await snap('damaged')
  await say('release 9.0.0 99'); await click('Try again'); ok('release for a newer program: says so', await has('needs a newer setup program')); ok('and the printer has nothing of it', !(await say('clean')).setup)
  await say('release 8.0.0'); await click('Try again'); ok('an old program offers the newest version', await has('ready for version 8.0.0')); await say('release'); await g.reload(); await enter()
  ok('check: ready', await has('The printer is ready for version')); let c = await say('clean'); ok('check changed nothing', same(c), JSON.stringify(c))
  ok('no install without the risk tick', !await click('Install')); await tick(); await snap('ready'); await click('Install'); ok('asks about reports, and says that it is optional', await asks() && /This is optional/.test(await text()) && /reports\.chrisgbrown\.com/.test(await text()))
  ok('the two answers look the same, none is chosen', await g.evaluate(() => { const [a, b] = ['Allow', 'No Thanks'].map(w => [...document.querySelectorAll('button')].find(b => b.innerText === w)); const s = e => { const c = getComputedStyle(e); return [c.backgroundColor, c.color, c.font, c.height, e.className].join() }; return s(a) === s(b) && document.activeElement !== a && document.activeElement !== b && !document.querySelector('input') })); ok('nothing started without an answer', same(await say('clean'))); await snap('reports')
  await say('print'); await press('No Thanks'); ok('refused in a print', await has('The installation stopped') && /print is running/.test(await text()), await text()); ok('and nothing changed', same(await say('clean'))); await snap('refused'); await say('idle')
  await click('Check the printer'); await has('ready for version'); await tick(); await say('bad'); await click('Install'); await press('Allow'); ok('Klipper does not start: goes back', await has('The installation stopped') && /reversed/.test(await text()), await text()); ok('all old files are back', (await say('clean')).printer)
  await click('Check the printer'); ok('then it is not installed', await has('ready for version')); await tick(); await click('Install'); ok('the answer is kept: does not ask again', await has('Installing') && !/Help improve by/.test(await text())); await wait(900); await snap('installing')
  await g.reload(); ok('page loaded again: shows the running job', await has('Installing', 5000)); await say('lose'); ok('network lost: says so', await has('No contact', 9000)); ok('network lost: ends well by itself', await has('The upgrades are on', 60000) && /without errors/.test(await text())); await snap('done')
  c = await say('clean'); ok('installed, with all parts and the screen', !c.printer && !c.screen && c.parts.includes('maintenance') && c.calls.join().includes('restart sovol_ui'), JSON.stringify(c))
  await click('Close'); ok('closes, takes its folder away', await has('Finished') && await exits() && !(await say('clean')).setup)

  ;[s, at] = await start(); await g.goto('about:blank'); await say('other'); await g.goto(at); await has('Another printer'); await click('Another printer'); await sign('right'); ok('another printer: asks first', await has("doesn't look like a Sovol M1D")); await say('m1d'); await sign('right')
  ok('knows what is on it', await has('is on the printer') && /Install again/.test(await text())); ok('the choice about reports is on the printer', c.reports === true, JSON.stringify(c.reports)); await snap('again')
  await click('Back up'); ok('backup', await has('Your settings are backed up')); await snap('backup'); await click('Check the printer'); await has('is on the printer'); await tick(); await click('Install again'); ok('does not ask a second time', await has('Installing') && !/Help improve by/.test(await text())); await has('The upgrades are on'); c = await say('clean'); ok('and the answer stays', c.reports === true, JSON.stringify(c.reports)); ok('all parts are still in', c.parts.length > 50, c.parts.join())
  const got = await say('asked'); await say('older'); await click('Check the printer'); ok('an older version: Update', await has('Version 0.0.1 Beta is on the printer') && /Update/.test(await text())); ok('the same version is not downloaded again', (await say('asked')).length === got.length); await say('newer'); await g.reload(); await enter(); ok('a newer version: does not go back', await has('has a newer version') && !/Install again|Update/.test(await text()))
  await click('Remove'); await has('Remove the upgrades?'); await click('Remove'); ok('remove', await has('The upgrades are off')); c = await say('clean'); ok('remove: screen as before, no part left', c.screen && !c.parts.length, JSON.stringify(c)); await snap('removed')
  // Everything but the settings backup that the owner asked for
  ok('remove: printer as before', c.printer || c.left.every(x => /m1d-(settings-backup|unleashed-state)/.test(x)), JSON.stringify(c.left))

  const u = new URL(at), K = u.hash.slice(1), ask = (path, h, body = '{}', method = 'POST') => new Promise(done => { const q = http.request({ host: u.hostname, port: u.port, path, method, headers: h || {} }, a => { a.resume(); done(a.statusCode) }); q.end(body) })
  ok('safe: no key, wrong key, other host name, GET', await ask('/start') === 403 && await ask('/start', { 'X-Key': 'x' }) === 403 && await ask('/start', { 'X-Key': K, Host: 'evil.example' }) === 403 && await ask('/progress', { 'X-Key': K }, '', 'GET') === 403 && await ask('/bye', {}, 'x') === 403 && await ask('/progress', { 'X-Key': K }) === 200)
  const no = o => ask('/start', { 'X-Key': K }, JSON.stringify(o)); ok('safe: unknown job, part or address', await no({ job: 'reboot; ls' }) === 400 && await no({ job: 'install', with: ['x; reboot'] }) === 400 && await no({ job: 'install', without: ['web_guard'] }) === 400 && await no({ job: 'install', reports: 'on; reboot' }) === 400 && await ask('/signin', { 'X-Key': K }, '{"address":"a b;c","password":"x"}') === 400); ok('shows the licences', await ask('/licences', {}, '', 'GET') === 200 && await ask('/licences', { Host: 'evil.example' }, '', 'GET') === 404); ok('and nothing started', (await say('clean')).parts.length === 0)
  await g.goto('about:blank'); ok('page closed: the program ends, folder gone', await exits() && !(await say('clean')).setup)
} finally { await b.close(); s.kill(); pp.stdin.end() }
console.log(bad ? bad + ' FAILED' : 'ALL OK'); process.exit(bad ? 1 : 0)
