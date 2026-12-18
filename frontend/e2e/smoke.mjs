// End-to-end smoke test: needs the backend on :8000 and `npm run dev` on :5173.
// Usage: CHROME=/usr/bin/google-chrome node e2e/smoke.mjs [screenshot-dir]
import { chromium } from 'playwright-core'
import { mkdirSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'

const base = process.env.BASE_URL ?? 'http://localhost:5173'
const samples = resolve(import.meta.dirname, '../../data/samples')
const shots = process.argv[2] ?? resolve(import.meta.dirname, 'screenshots')
mkdirSync(shots, { recursive: true })

const browser = await chromium.launch({ executablePath: process.env.CHROME ?? '/usr/bin/google-chrome' })
const page = await browser.newPage({ viewport: { width: 1440, height: 860 } })
const errors = []
page.on('pageerror', (e) => errors.push(e.message))
const check = (cond, msg) => {
  if (!cond) throw new Error(`FAILED: ${msg}`)
  console.log(`ok - ${msg}`)
}

await page.goto(base)
await page.getByText('No image selected.').waitFor()
check(true, 'app loads with empty state')

// 1. OME-TIFF, 16-bit, 2 channels, calibrated
await page.locator('input[type=file]').setInputFiles(`${samples}/synthetic_nuclei_2ch.ome.tif`)
const meta = page.getByTestId('metadata-panel')
await page.getByRole('tab', { name: 'Metadata' }).click()
await meta.getByText('ome-tiff').waitFor()
check(await meta.getByText('640 × 512 px').isVisible(), 'OME-TIFF dimensions shown')
check(await meta.getByText('uint16 (16-bit)').isVisible(), 'bit depth shown')
check(await meta.getByText('0.3250 × 0.3250 µm').isVisible(), 'calibration read from OME metadata')
check(await meta.getByText('OME-XML metadata').isVisible(), 'calibration source shown')
const img = page.getByAltText('Microscopy image')
await page.waitForFunction(() => document.querySelector('img[alt="Microscopy image"]')?.complete)
check((await img.evaluate((e) => e.naturalWidth)) === 640, 'display image rendered at full size')
await page.screenshot({ path: `${shots}/01_ome_tiff.png` })

// detection on channel 0 (Phase 2)
await page.getByRole('tab', { name: 'Analysis' }).click()
await page.getByTestId('run-detection').click()
await page.getByTestId('detection-results').waitFor()
const nSeeds = Number(await page.getByTestId('n-seeds').textContent())
check(nSeeds > 40 && nSeeds < 80, `detection finds a plausible number of seeds (${nSeeds}; 60 synthetic nuclei)`)
check(await page.getByTestId('overlay').isVisible(), 'mask overlay shown')
check((await page.locator('[data-testid=seed-layer] g').count()) === nSeeds, 'one marker per seed')
await page.waitForTimeout(300)
await page.screenshot({ path: `${shots}/04_detection.png` })
await page.getByText('Distance map', { exact: true }).click()
await page.waitForFunction(() => document.querySelector('img[alt="Microscopy image"]')?.src.includes('seed_map'))
check(true, 'distance map layer can be shown')
await page.waitForTimeout(300)
await page.screenshot({ path: `${shots}/05_distance_map.png` })
await page.getByText('Original', { exact: true }).click()

// channel switch
await page.getByRole('combobox', { name: 'Channel' }).click()
await page.getByRole('option', { name: 'Marker (synthetic)' }).click()
await page.waitForFunction(() => document.querySelector('img[alt="Microscopy image"]')?.src.includes('channel=1'))
check(true, 'channel switch requests channel 1')

// zoom with the wheel and read the cursor position in µm
const viewer = page.getByTestId('viewer')
const box = await viewer.boundingBox()
await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2)
for (let i = 0; i < 6; i++) await page.mouse.wheel(0, -300)
await page.waitForTimeout(200)
const pos = await page.getByTestId('cursor-position').textContent()
check(/px · .* µm/.test(pos), `cursor position reported in px and µm (${pos})`)
await page.screenshot({ path: `${shots}/02_zoomed_channel2.png` })

// 2. PNG, uncalibrated
await page.locator('input[type=file]').setInputFiles(`${samples}/synthetic_nuclei_8bit.png`)
await page.getByRole('tab', { name: 'Metadata' }).click()
await meta.getByText('not calibrated (pixel units)').waitFor()
check(true, 'PNG shows as uncalibrated')
await page.waitForTimeout(200)
const zoom = await page.getByText(/^\d+%$/).textContent()
check(parseInt(zoom) < 200, `new image is fitted to the window (${zoom})`)

// 3. Invalid file gives a readable error
await page.locator('input[type=file]').setInputFiles({ name: 'notes.txt', mimeType: 'text/plain', buffer: Buffer.from('hello') })
await page.getByTestId('error').getByText('Unsupported file format').waitFor()
check(true, 'invalid file shows an error message')
await page.screenshot({ path: `${shots}/03_png_and_error.png` })

check(errors.length === 0, `no page errors ${errors.join('; ')}`)
await browser.close()
writeFileSync(`${shots}/RESULT.txt`, 'smoke test passed\n')
console.log('SMOKE TEST PASSED')
