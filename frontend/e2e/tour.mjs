// End-to-end test of the first-use tutorial: needs the backend on :8000 and `npm run dev` on :5173,
// with an empty workspace. Usage: node e2e/tour.mjs [screenshot-dir] [width] [height]
import { chromium } from 'playwright-core'
import { mkdirSync } from 'node:fs'
import { resolve } from 'node:path'

const base = process.env.BASE_URL ?? 'http://localhost:5173'
const shots = process.argv[2] ?? resolve(import.meta.dirname, 'screenshots/tour')
const width = Number(process.argv[3] ?? 1440)
const height = Number(process.argv[4] ?? 860)
mkdirSync(shots, { recursive: true })

const browser = await chromium.launch({ executablePath: process.env.CHROME ?? '/usr/bin/google-chrome' })
const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1.5 })
const errors = []
page.on('pageerror', (e) => errors.push(e.message))
const check = (cond, msg) => {
  if (!cond) throw new Error(`FAILED: ${msg}`)
  console.log(`ok - ${msg}`)
}
const card = page.getByTestId('tour-card')
const next = page.getByTestId('tour-next')
const shot = async (n) => {
  await page.waitForTimeout(400)
  await page.screenshot({ path: `${shots}/tour_${String(n).padStart(2, '0')}.png` })
}

await page.goto(base)
await card.waitFor()
check(true, 'tutorial opens on first launch')
check(await next.isDisabled(), 'step 1 waits for an image')
await shot(1)
await page.getByTestId('tour-action').click()
await page.getByText('bbbc039_u2os_hoechst_A09_s1.tif').first().waitFor()
await next.waitFor({ state: 'visible' })
await page.waitForFunction(() => !document.querySelector('[data-testid="tour-next"]').disabled)
check(true, 'Load sample image loads the real BBBC039 image and unlocks Next')

let step = 1
const advance = async () => {
  await next.click()
  step += 1
  await page.getByText(`Step ${step} of`).waitFor()
  await shot(step)
}
for (let i = 0; i < 4; i++) await advance() // open, viewer, metadata, method
await advance() // run
check(await next.isDisabled(), 'run step waits for an analysis')
await page.getByTestId('tour-action').click()
await page.waitForFunction(() => !document.querySelector('[data-testid="tour-next"]').disabled, null, { timeout: 300000 })
check(true, 'Analyse for me finishes a segmentation and unlocks Next')
await shot(step)
for (let i = 0; i < 6; i++) await advance() // outlines, results, table, cell cycle, batch, export
check((await next.textContent()) === 'Finish', 'last step offers Finish')
await next.click()
await card.waitFor({ state: 'detached' })
check(await page.evaluate(() => localStorage.getItem('bioimage.tour.v1.done')) === '1', 'finishing is remembered')
await page.reload()
await page.getByTestId('help-menu').waitFor()
await page.waitForTimeout(800)
check(!(await card.isVisible().catch(() => false)), 'tutorial stays closed after reload')
await page.getByTestId('help-menu').click()
await page.getByTestId('tour-open').click()
await card.waitFor()
check(true, 'Help menu reopens the tutorial')
check(errors.length === 0, `no page errors ${errors.join('; ')}`)
await browser.close()
