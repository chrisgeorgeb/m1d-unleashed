// Makes the simulator from the touchscreen's own pages:  node build.mjs [folder with the pages] [folder to write]
// M1D_VERSION=0.1.2 in front of it sets the version that the page Firmware Updates shows. For a website: BACK=/address/ adds a link below the screen, TITLE='Words' sets the title
import fs from 'fs'; import path from 'path'; import { fileURLToPath } from 'url'
import { compile } from './src/compile.mjs'
const here = path.dirname(fileURLToPath(import.meta.url)), at = (...p) => path.join(here, ...p)
const pages = path.resolve(process.argv[2] || at('../touchscreen/screen')), out = path.resolve(process.argv[3] || at('site'))

// Sovol's update page is not here, so the simulator opens the cover itself
const LOADER = /^ *Loader \{ source: "Upgrade\.qml" \}.*$/m
const COVER = '    UpgradeCover { visible: code !== 0; code: ui.demoUpdate; share: 40; onClosed: ui.demoUpdate = 0 }\n    property int demoUpdate: 0'
const edit = (file, text) => {
  if (file === 'Upgrade.qml') return null
  if (file !== 'Main.qml') return text
  if (!LOADER.test(text)) throw new Error('Main.qml no longer loads Upgrade.qml as build.mjs expects. Change LOADER in build.mjs')
  return text.replace(LOADER, COVER)
}
// Small pictures go in one file, so the page does not ask for hundreds of them
const pictures = (folder, name) => {
  const all = {}, walk = d => { for (const f of fs.readdirSync(path.join(pages, d), { withFileTypes: true }).sort((a, b) => a.name < b.name ? -1 : 1)) { const p = d + '/' + f.name; if (f.isDirectory()) walk(p); else if (p.endsWith('.png')) all[p] = 'data:image/png;base64,' + fs.readFileSync(path.join(pages, p), 'base64') } }
  walk(folder); fs.writeFileSync(path.join(out, folder + '.js'), `${name} = ${JSON.stringify(all)}\n`); return Object.keys(all).length
}
fs.rmSync(out, { recursive: true, force: true }); fs.mkdirSync(path.join(out, 'fonts'), { recursive: true })
fs.writeFileSync(path.join(out, 'pages.js'), compile(pages, edit))
const n = pictures('icons', 'window.ICONS'), m = pictures('anim', 'const ANIM')
for (const f of fs.readdirSync(path.join(pages, 'fonts'))) fs.copyFileSync(path.join(pages, 'fonts', f), path.join(out, 'fonts', f))
for (const f of fs.readdirSync(at('src'))) if (f !== 'compile.mjs') fs.copyFileSync(at('src', f), path.join(out, f))
const plain = s => s.replace(/[<>&"]/g, '')
const index = path.join(out, 'index.html'); fs.writeFileSync(index, fs.readFileSync(index, 'utf8').replace('VERSION_HERE', (process.env.M1D_VERSION || '1.0.0').replace(/[^\w.-]/g, ''))
  .replace('<!--BACK-->', process.env.BACK ? `<a href="${plain(process.env.BACK)}">Back</a>` : '').replace(/<title>.*?<\/title>/, t => process.env.TITLE ? `<title>${plain(process.env.TITLE)}</title>` : t))
fs.cpSync(at('pictures'), path.join(out, 'pictures'), { recursive: true })
const licence = fs.readdirSync(path.join(pages, 'icons')).find(f => /licen[cs]e/i.test(f)); if (licence) fs.copyFileSync(path.join(pages, 'icons', licence), path.join(out, 'LICENSE-icons.txt'))
console.log(`${out}: ${n} icons, ${m} pictures`)
