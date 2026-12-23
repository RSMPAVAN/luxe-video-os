// Starts the app with sample content and saves a picture of every screen. Usage: pnpm shots
import { chromium } from '@playwright/test'
import { spawn } from 'node:child_process'
import { createRequire } from 'node:module'
import { mkdirSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { fileURLToPath } from 'node:url'
import { join } from 'node:path'

const root = fileURLToPath(new URL('..', import.meta.url))
const out = join(root, 'screenshots')
mkdirSync(out, { recursive: true })
const base = 'http://127.0.0.1:5199/'
const server = spawn('node_modules/.bin/vite', ['--port', '5199', '--strictPort'], { cwd: root, env: { ...process.env, VITE_MOCK: '1' }, stdio: 'ignore' })
const csv = join(tmpdir(), 'luxe-sample-calendar.csv')
writeFileSync(csv, 'date,show,topic,language,platforms,notes\n2027-06-15,History of India,Sample: the ship that carried a temple,Telugu+English,Instagram+YouTube,\n2027-06-15,History of India,Sample: the forgotten port,Telugu,Instagram+YouTube,\n2027-06-17,POTTA MAN,Sample: the big form,Telugu,Instagram,\n17/06/2027,Histry of India,Sample: the glass road,Telugu,YouTube,\n2027-06-19,History of India,Sample: the first railway,Telugu,YouTube,\n')

const axe = createRequire(import.meta.url).resolve('axe-core/axe.min.js')
const SCREENS = [
  ['tonight', '#/tonight'],
  ['tonight-rework-open', '#/tonight', async p => { const li = p.locator('.waiting').nth(2); await li.getByRole('button', { name: 'Rework with my comments' }).click(); await li.getByRole('textbox').fill('The start is slow. Show the ship in the first second.') }],
  ['tonight-claude-limit', '?paused#/tonight'],
  ['tonight-empty', '#/settings', async p => { await p.getByRole('button', { name: 'Remove sample items' }).click(); await p.getByRole('button', { name: 'Yes, remove them' }).click(); await p.evaluate(() => { location.hash = '#/tonight' }); await p.waitForTimeout(6300) }],
  ['film-script', '#/film/4', async p => { await p.getByRole('button', { name: 'Source 1' }).first().click() }],
  ['film-script-telugu-edit', '#/film/4', async p => { await p.getByRole('button', { name: 'తెలుగు' }).click(); await p.getByRole('button', { name: 'Edit line 3' }).click(); await p.getByLabel('English meaning').fill('They did not cross a river. They crossed a whole sea.') }],
  ['film-script-speakers', '#/film/5'],
  ['film-script-approved', '#/film/12'],
  ['film-final', '#/film/3', async p => {
    await p.waitForTimeout(500); await p.getByRole('slider').fill('6'); await p.getByRole('button', { name: 'Pause and comment here' }).click(); await p.getByLabel('Comment at 0:06').fill('Hold this picture a little longer'); await p.getByRole('button', { name: 'Keep this comment' }).click()
    await p.getByRole('slider').fill('12.4'); await p.getByRole('button', { name: 'Pause and comment here' }).click(); await p.getByLabel('Comment at 0:12').fill('Say the name of the king here'); await p.getByLabel('This changes the spoken words').first().check(); await p.waitForTimeout(400) }],
  ['film-versions', '#/film/3', async p => { await p.getByRole('button', { name: 'YouTube' }).click(); for (const t of ['Compare versions', 'Cost and Claude use', 'Everything that happened']) await p.locator('summary', { hasText: t }).click(); await p.waitForTimeout(500) }],
  ...['idea', 'research', 'story', 'script', 'yes_script', 'places', 'shots', 'checks'].map(s => [`journey-${s}`, `#/film/3/${s}`]),
  ['journey-later', '#/film/6/edit'],
  ['journey-now', '#/film/6'],
  ['journey-stopped', '#/film/8'],
  ['journey-ready', '#/film/9'],
  ['journey-news-written', '#/film/1/written'],
  ['film-bulletin', '#/film/2', p => p.waitForTimeout(600)],
  ['film-post', '#/film/1'],
  ['calendar', '#/calendar'],
  ['calendar-fix', '#/calendar', async p => { await p.getByLabel('Calendar file').setInputFiles(csv); await p.getByText('need a fix').waitFor() }],
  ['shows', '#/shows'],
  ['library', '#/library', async p => { await p.getByRole('button', { name: '3D kit' }).click() }],
  ['news-desk', '#/news', async p => { await p.getByRole('button', { name: /rain expected/ }).click() }],
  ['crew', '#/crew', async p => { await p.getByRole('button', { name: 'Director', exact: true }).click() }],
  ['settings', '#/settings'],
]
const only = process.argv[2]
let bad = 0
try {
  for (let i = 0; i < 60; i++) { try { await fetch(base); break } catch { await new Promise(r => setTimeout(r, 250)) } }
  const browser = await chromium.launch()
  for (const [w, h] of [[1440, 900], [390, 844]]) {
    for (const [name, at, act] of SCREENS) {
      if (only && !name.includes(only)) continue
      const page = await browser.newPage({ viewport: { width: w, height: h }, deviceScaleFactor: w < 500 ? 2 : 1 })
      const errors = []
      page.on('pageerror', e => errors.push(e.message)); page.on('console', m => m.type() === 'error' && errors.push(m.text()))
      await page.goto(base + at); await page.waitForTimeout(700)
      if (act) await act(page)
      await page.evaluate(() => document.fonts.ready); await page.waitForTimeout(200)
      // measured, not only looked at: sideways overflow, small targets, small text
      const found = await page.evaluate(() => {
        const r = [], vis = e => { const b = e.getBoundingClientRect(); return b.width > 2 && b.height > 2 }
        if (document.documentElement.scrollWidth > innerWidth) r.push('sideways overflow ' + document.documentElement.scrollWidth)
        for (const e of document.querySelectorAll('button, select, input:not([type=checkbox]):not([type=file]), textarea, summary, nav a')) if (vis(e) && e.getBoundingClientRect().height < 43.5) r.push(`small target ${Math.round(e.getBoundingClientRect().height)} "${e.textContent.slice(0, 24)}"`)
        for (const e of document.querySelectorAll('main *')) if (vis(e) && !e.closest('[aria-hidden]') && [...e.childNodes].some(n => n.nodeType === 3 && n.data.trim()) && parseFloat(getComputedStyle(e).fontSize) < 15) r.push('small text ' + e.textContent.slice(0, 24))
        for (const e of document.querySelectorAll('.problem')) r.push('message on screen: ' + e.textContent)
        return r
      })
      for (const x of [...found.splice(0), ...errors]) { bad++; console.log(`${name} ${w}: ${x}`) }
      await page.addScriptTag({ path: axe })
      const ax = await page.evaluate(() => { const st = document.createElement('style'); st.textContent = '.decision, .journey > nav { position: static !important; max-height: none !important; overflow: visible !important }'; document.head.append(st)
        return window.axe.run({ exclude: ['.phone-buttons'] }, { runOnly: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'] }).finally(() => st.remove()) })
      for (const v of ax.violations) found.push(`axe ${v.id}: ${v.nodes.length}x ${v.nodes[0].target} ${v.nodes[0].any[0]?.message ?? ''}`)
      for (const v of ax.incomplete.filter(v => v.id === 'color-contrast')) found.push(`axe could not measure contrast: ${v.nodes.map(n => n.target).slice(0, 4)}`)
      for (const x of found.splice(0)) { bad++; console.log(`${name} ${w}: ${x}`) }
      await page.screenshot({ path: join(out, `${name}-${w}.png`), fullPage: false })
      await page.screenshot({ path: join(process.env.FULL_DIR ?? out, `${name}-${w}${process.env.FULL_DIR ? '' : '-full'}.png`), fullPage: true })
      await page.close()
    }
  }
  await browser.close()
} finally { server.kill() }
console.log(bad ? `${bad} problems` : 'no overflow, small targets, small text or page errors')
