// Draws the pictures and small films used only by the mock (VITE_MOCK=1).
import { chromium } from '@playwright/test'
import { execFileSync } from 'node:child_process'
import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const out = new URL('../src/mock/media/', import.meta.url).pathname.replaceAll('%20', ' ')
const tmp = mkdtempSync(join(tmpdir(), 'luxe-mock-'))
const ship = (x, y, s) => `<g transform="translate(${x} ${y}) scale(${s})">
  <path d="M-150 0H150L108 62H-112Z" fill="#5b3320"/><path d="M-150 0H150L142 14H-142Z" fill="#a8653a"/>
  <path d="M-6 0V-230H6V0Z" fill="#3b2418"/><path d="M10 -222C120 -190 128 -80 96 -26H10Z" fill="#e8d7b4"/><path d="M-10 -200C-92 -170 -104 -80 -84 -30H-10Z" fill="#d8c096"/>
  <path d="M150 0C190 -20 196 -60 178 -92C172 -50 150 -30 132 0Z" fill="#a8653a"/><path d="M0 -230L46 -246L0 -262Z" fill="#b5402c"/></g>`
const sea = (w, h, y, sun) => `<rect width="${w}" height="${h}" fill="#f0a868"/><rect width="${w}" height="${y * .55}" fill="#d97f5a"/><circle cx="${w * .68}" cy="${y - h * .1}" r="${sun}" fill="#ffe2a6"/>
  <rect y="${y}" width="${w}" height="${h - y}" fill="#1f5e66"/>`
const waves = (w, y, c, a) => `<path d="M-120 ${y}${Array.from({ length: 30 }, () => `q30 -${a} 60 0t60 0`).join('')}V${y + 900}H-120Z" fill="${c}"/>`
const film = big => `<svg xmlns="http://www.w3.org/2000/svg" width="540" height="960">${sea(540, 960, 560, 78)}${ship(90, 575, .38)}${ship(455, 566, .26)}${waves(540, 592, '#2b7780', 9)}${ship(275, 690, big)}${waves(540, 730, '#195058', 14)}${waves(540, 840, '#123f47', 16)}</svg>`
const vert = film
const post = `<svg xmlns="http://www.w3.org/2000/svg" width="864" height="1080" font-family="Kohinoor Telugu, Helvetica Neue"><rect width="864" height="1080" fill="#13292b"/>
  <path d="M0 560C160 500 250 610 420 560S700 480 864 540V1080H0Z" fill="#1d4a4c"/><path d="M0 690C190 640 300 740 470 690S720 620 864 670V1080H0Z" fill="#286466"/>
  <path d="M120 420a70 70 0 0 1 134-26 56 56 0 0 1 84 70H140a44 44 0 0 1-20-44Z" fill="#c9d6d4"/><g stroke="#8fc7cb" stroke-width="7"><path d="M160 500l-18 46M220 500l-18 46M280 500l-18 46"/></g>
  <text x="60" y="150" font-size="70" font-weight="700" fill="#fff">కోస్తాలో ఈ రాత్రి</text><text x="60" y="240" font-size="70" font-weight="700" fill="#fff">వర్షాలు</text>
  <text x="60" y="930" font-size="34" fill="#dfe9e7">Sample picture, not real news</text><text x="60" y="1000" font-size="28" fill="#b9c9c6">Source: Sample weather office</text></svg>`
const wide = `<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720" font-family="Kohinoor Telugu, Helvetica Neue"><rect width="1280" height="720" fill="#152a2c"/><rect x="700" y="90" width="480" height="380" rx="8" fill="#22494b"/>
  <path d="M740 420l90-120 70 60 110-160 130 220z" fill="#37B4AA"/><rect x="0" y="560" width="1280" height="160" fill="#0E1414"/><text x="70" y="635" font-size="46" font-weight="650" fill="#fff">రాత్రి 9 గంటల వార్తలు</text>
  <text x="70" y="685" font-size="28" fill="#b9c9c6">Sample bulletin, not real news</text><path d="M210 560c0-150 60-190 150-190s150 40 150 190z" fill="#33585a"/><circle cx="360" cy="270" r="80" fill="#4a7476"/></svg>`

const b = await chromium.launch()
const p = await b.newPage()
const shot = async (svg, w, h, file, type = 'png') => {
  await p.setViewportSize({ width: w, height: h })
  await p.setContent(`<style>body{margin:0}svg{display:block}</style>${svg}`)
  await p.screenshot({ path: file, type, ...(type === 'jpeg' ? { quality: 82 } : {}) })
}
await shot(vert(.9), 540, 960, join(tmp, 'v2.png'))
await shot(vert(.6), 540, 960, join(tmp, 'v1.png'))
await shot(vert(.9), 540, 960, out + 'ship.jpg', 'jpeg')
await shot(post, 864, 1080, out + 'post.jpg', 'jpeg')
await shot(wide, 1280, 720, out + 'bulletin.jpg', 'jpeg')
await b.close()
const ff = (...a) => execFileSync('ffmpeg', ['-y', '-loglevel', 'error', ...a])
const zoom = (img, w, h, sec, file) => ff('-loop', '1', '-i', img, '-f', 'lavfi', '-i', 'sine=f=196:r=44100', '-t', String(sec), '-vf',
  `scale=${w * 2}:-2,zoompan=z='1+0.0006*on':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s=${w}x${h}:fps=15,format=yuv420p`, '-af', 'volume=0.05', '-c:v', 'libx264', '-crf', '30', '-preset', 'fast', '-c:a', 'aac', '-b:a', '32k', '-movflags', '+faststart', file)
zoom(join(tmp, 'v1.png'), 540, 960, 24, out + 'ship_v1.mp4')
zoom(join(tmp, 'v2.png'), 540, 960, 24, out + 'ship_v2.mp4')
zoom(out + 'bulletin.jpg', 854, 480, 20, out + 'bulletin.mp4')
