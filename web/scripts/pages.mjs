// Opens every page of a running app at computer and phone size. Fails on an error, a page that is too wide, or an accessibility fault.
// Usage: node scripts/pages.mjs http://127.0.0.1:8897 tonight movies ...   With SHOTS=folder it also saves pictures.
import { chromium } from '@playwright/test'
import { createRequire } from 'node:module'
import { mkdirSync } from 'node:fs'

const [,, base, ...pages] = process.argv
const axe = createRequire(import.meta.url).resolve('axe-core/axe.min.js')
const shots = process.env.SHOTS, bad = []
if (shots) mkdirSync(shots, { recursive: true })
const browser = await chromium.launch()
await Promise.all([1440, 390].map(async width => {
  const context = await browser.newContext({ viewport: { width, height: width > 600 ? 900 : 844 }, bypassCSP: true })
  const p = await context.newPage()
  let here = ''
  const say = text => bad.push(`${here} at ${width}: ${text}`)
  p.on('pageerror', e => say(`crashed, ${String(e).slice(0, 200)}`))
  p.on('response', r => { if (r.status() >= 400) say(`${r.status()} from ${new URL(r.url()).pathname}`) })
  for (const page of pages) {
    here = page
    await p.goto(`${base}/#/${page}`)
    await p.reload({ waitUntil: 'networkidle' }).catch(() => {})
    await p.waitForTimeout(250)
    const wide = await p.evaluate(() => document.documentElement.scrollWidth - innerWidth)
    if (wide > 0) say(`${wide} pixels too wide`)
    if (await p.locator('h1').count() !== 1) say('does not have one main heading')
    if (await p.locator('.loading').count()) say('still loading')
    await p.addScriptTag({ path: axe })
    const faults = await p.evaluate(async () => (await window.axe.run(document, { runOnly: ['wcag2a', 'wcag2aa'] })).violations.map(v => `${v.id}: ${v.nodes.length} times, first ${v.nodes[0].target}`))
    faults.forEach(say)
    if (shots) await p.screenshot({ path: `${shots}/${width}_${page.replaceAll('/', '_')}.png`, fullPage: true })
  }
}))
await browser.close()
console.log(bad.length ? [...new Set(bad)].join('\n') : `${pages.length} pages are right at computer and phone size.`)
process.exit(bad.length ? 1 : 0)
