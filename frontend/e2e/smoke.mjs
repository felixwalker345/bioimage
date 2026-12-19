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
// The first-use tutorial has its own test (e2e/tour.mjs); mark it done so it stays closed here.
await page.addInitScript(() => localStorage.setItem('bioimage.tour.v1.done', '1'))
const errors = []
page.on('pageerror', (e) => errors.push(e.message))
const check = (cond, msg) => {
  if (!cond) throw new Error(`FAILED: ${msg}`)
  console.log(`ok - ${msg}`)
}
// Inspector sections (Analyse | Results | Info) and the Display popover
const inspector = async (name) => page.getByTestId('inspector-tabs').getByText(name, { exact: true }).click()
const display = async (fn) => {
  await page.getByTestId('display-button').click()
  const pop = page.getByRole('dialog')
  await pop.waitFor()
  await fn(pop)
  await page.keyboard.press('Escape')
  await pop.waitFor({ state: 'detached' })
}
const view = async (name) => page.locator('[data-testid=view-control]:visible').getByText(name, { exact: true }).click()
const chooseMethod = async (name) => page.getByTestId(`method-${name}`).click()

await page.goto(base)
await page.getByTestId('load-sample').waitFor()
check(true, 'app loads with empty state')

// 1. OME-TIFF, 16-bit, 2 channels, calibrated
await page.locator('input[type=file]').first().setInputFiles(`${samples}/synthetic_nuclei_2ch.ome.tif`)
const meta = page.getByTestId('metadata-panel')
await inspector('Info')
await meta.getByText('ome-tiff').waitFor()
check(await meta.getByText('640 × 512 px').isVisible(), 'OME-TIFF dimensions shown')
check(await meta.getByText('uint16 (16-bit)').isVisible(), 'bit depth shown')
check(await meta.getByText('0.3250 × 0.3250 µm').isVisible(), 'calibration read from OME metadata')
check(await meta.getByText('OME-XML metadata').isVisible(), 'calibration source shown')
const img = page.getByAltText('Microscopy image')
await page.waitForFunction(() => document.querySelector('img[alt="Microscopy image"]')?.complete)
check((await img.evaluate((e) => e.naturalWidth)) === 640, 'display image rendered at full size')
await page.screenshot({ path: `${shots}/01_ome_tiff.png` })

// segmentation on channel 0 (Phases 2-3)
await inspector('Analyse')
// Cellpose-SAM is the default method when installed (decision D7), else StarDist; the classical checks
// below select the classical method explicitly.
const stardistAvailable = (await page.request.get(base + '/api/methods').then((r) => r.json()))
  .some((m) => m.name === 'stardist' && m.available)
const available = (await page.request.get(base + '/api/methods').then((r) => r.json())).filter((m) => m.available).map((m) => m.name)
const expectedDefault = available.includes('cellpose') ? 'cellpose' : available.includes('stardist') ? 'stardist' : 'classical-watershed'
check((await page.getByTestId(`method-${expectedDefault}`).getAttribute('aria-checked')) === 'true', `${expectedDefault} is the default method`)
await chooseMethod('classical-watershed')
await page.getByTestId('run-analysis').click()
await page.getByTestId('analysis-results').waitFor()
const nObj = Number(await page.getByTestId('n-objects').textContent())
check(/^\d+$/.test(await page.getByTestId('n-flagged').textContent()), 'number of QC-flagged nuclei reported')
check(nObj > 50 && nObj < 70, `segmentation finds a plausible number of nuclei (${nObj}; 60 synthetic)`)
check(await page.getByTestId('overlay').isVisible(), 'label overlay shown')
await page.waitForTimeout(300)
await page.screenshot({ path: `${shots}/04_segmentation.png` })

// click the first seed's nucleus and check it is highlighted
const overlaySrc = await page.getByTestId('overlay').getAttribute('src')
const analysisId = overlaySrc.split('/')[3]
const manifest = await page.evaluate(async (id) => (await fetch(`/api/detections/${id}`)).json(), analysisId)
const [row, col] = manifest.seeds[Math.floor(manifest.seeds.length / 2)]
const imgBox = await page.getByAltText('Microscopy image').boundingBox()
await page.mouse.click(imgBox.x + ((col + 0.5) * imgBox.width) / 640, imgBox.y + ((row + 0.5) * imgBox.height) / 512)
await page.getByTestId('nucleus-info').waitFor()
check(await page.getByTestId('highlight').isVisible(), 'clicked nucleus is outlined')
check(/µm²/.test(await page.getByTestId('nucleus-info').textContent()), 'nucleus area shown in µm² (calibrated image)')
await view('Outlines')
await display((pop) => pop.getByLabel(/^Show seeds/).check({ force: true }))
await page.waitForTimeout(300)
check((await page.locator('[data-testid=seed-layer] g').count()) === manifest.seeds.length, 'one marker per seed')
await page.screenshot({ path: `${shots}/05_outlines_selected.png` })
await view('Flagged')
await page.waitForTimeout(300)
check((await page.getByTestId('overlay').getAttribute('src')).includes('flagged'), 'flagged-nuclei overlay requested')
check(await page.getByTestId('flag-legend').isVisible(), 'flag colour legend shown')
const flaggedPng = await page.request.get(base + (await page.getByTestId('overlay').getAttribute('src')))
check(flaggedPng.ok() && flaggedPng.headers()['content-type'] === 'image/png', 'flagged overlay PNG served')
await page.screenshot({ path: `${shots}/11_flagged.png` })
await display(async (pop) => {
  await pop.getByRole('combobox', { name: 'Underlying image' }).click()
  await pop.getByRole('option', { name: 'Distance map' }).click()
  await page.waitForFunction(() => document.querySelector('img[alt="Microscopy image"]')?.src.includes('seed_map'))
  check(true, 'distance map layer can be shown')
  await pop.getByRole('combobox', { name: 'Underlying image' }).click()
  await pop.getByRole('option', { name: 'Original image' }).click()
})
await view('Nuclei')

// quantification (Phase 4)
check(await page.getByTestId('analysis-results').getByText(/per mm²/).isVisible(), 'density reported for calibrated image')
await page.screenshot({ path: `${shots}/06_summary.png` })
await page.getByRole('tab', { name: /^Measurements/ }).click()
const tableRows = page.locator('[data-testid=measurement-table] tbody tr')
check((await tableRows.count()) === nObj, 'one table row per nucleus')
check(await page.getByText('Area (µm²)').first().isVisible(), 'area column in µm² for calibrated image')
await tableRows.nth(3).click()
await page.getByTestId('highlight').waitFor()
check(true, 'clicking a table row highlights the nucleus in the viewer')
await page.screenshot({ path: `${shots}/07_table.png` })
await page.getByRole('tab', { name: 'Charts' }).click()
await page.locator('[data-testid=scatter] .main-svg').first().waitFor()
check((await page.locator('[data-testid=histogram] .main-svg').count()) > 0, 'histogram rendered')
await page.waitForTimeout(500)
await page.screenshot({ path: `${shots}/08_charts.png` })
await page.getByTestId('export-menu').click()
const csvHref = await page.getByTestId('export-csv').getAttribute('href')
const zipHref = await page.getByTestId('export-zip').getAttribute('href')
await page.keyboard.press('Escape')
const csv = await (await page.request.get(base + csvHref)).text()
check(csv.trim().split('\n').length === nObj + 1, 'CSV export has a header and one row per nucleus')
const zip = await page.request.get(base + zipHref)
check(zip.ok() && (await zip.body()).length > 1000, 'ZIP export downloads')
await page.getByTestId('tab-cellcycle').click()
await page.locator('[data-testid=dna-histogram] .main-svg').first().waitFor({ timeout: 30000 })
check(await page.getByTestId('phase-table').isVisible(), 'cell-cycle phase table shown')
check(await page.getByTestId('cell-cycle-assumption').isVisible(), 'cell-cycle assumption stated')
check(await page.getByTestId('cell-cycle-warnings').isVisible(), 'warning shown for a small, synthetic population')
await page.getByRole('tab', { name: /^Measurements/ }).click()

// default method (D7): Cellpose-SAM, when installed. Slow on CPU, so run once only.
if (available.includes('cellpose')) {
  await inspector('Analyse')
  await chooseMethod('cellpose')
  await page.getByTestId('run-analysis').click()
  await page.waitForFunction(() => document.querySelector('[data-testid=result-method]')?.textContent.includes('Cellpose-SAM'), null, { timeout: 300000 })
  const nCp = Number(await page.getByTestId('n-objects').textContent())
  check(Math.abs(nCp - 60) <= 6, `Cellpose-SAM segments the synthetic image (${nCp} nuclei, 60 true)`)
  await page.screenshot({ path: `${shots}/14_cellpose.png` })
}

// deep-learning method (Phase 6), when installed
if (stardistAvailable) {
  await inspector('Analyse')
  await chooseMethod('stardist')
  await page.getByTestId('run-analysis').click()
  await page.waitForFunction(() => document.querySelector('[data-testid=result-method]')?.textContent.includes('StarDist'), null, { timeout: 120000 })
  const nSd = Number(await page.getByTestId('n-objects').textContent())
  check(Math.abs(nSd - 60) <= 6, `StarDist segments the synthetic image (${nSd} nuclei, 60 true)`)
  await display(async (pop) => check((await pop.getByRole('combobox', { name: 'Underlying image' }).count()) === 0, 'no classical-only layers offered for StarDist'))
  check((await page.locator('[data-testid=measurement-table] tbody tr').count()) === nSd, 'table follows the StarDist result')
  await page.screenshot({ path: `${shots}/09_stardist.png` })
}

if (available.includes('cellpose') || stardistAvailable) {
  await inspector('Results')
  await page.getByTestId('history').waitFor()
  check(true, 'previous runs listed once there is more than one')
}

// channel switch
await inspector('Analyse')
await chooseMethod('classical-watershed')
await inspector('Results')
check(await page.getByTestId('results-stale').isVisible(), 'results marked out of date after changing the method')
check((await page.getByTestId('run-analysis').textContent()).includes('Analyse again'), 'Analyse button offers to analyse again')
await display(async (pop) => {
  await pop.getByRole('combobox', { name: 'Channel' }).click()
  await pop.getByRole('option', { name: 'Marker (synthetic)' }).click()
  await page.waitForFunction(() => document.querySelector('img[alt="Microscopy image"]')?.src.includes('channel=1'))
})
check(true, 'channel switch requests channel 1')
check(await page.getByTestId('inspector-tabs').getByRole('radio', { name: 'Results' }).isDisabled(), 'results for the other channel are cleared')

// zoom with the wheel and read the cursor position in µm
const viewer = page.getByTestId('viewer')
const box = await viewer.boundingBox()
await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2)
for (let i = 0; i < 6; i++) await page.mouse.wheel(0, -300)
await page.waitForTimeout(200)
const pos = await page.getByTestId('cursor-position').textContent()
check(/px, .* µm/.test(pos), `cursor position reported in px and µm (${pos})`)
await page.screenshot({ path: `${shots}/02_zoomed_channel2.png` })

// 2. PNG, uncalibrated
await page.locator('input[type=file]').first().setInputFiles(`${samples}/synthetic_nuclei_8bit.png`)
await inspector('Info')
await meta.getByText('not calibrated (pixel units)').waitFor()
check(true, 'PNG shows as uncalibrated')
await page.waitForTimeout(200)
const zoom = await page.getByText(/^\d+%$/).textContent()
check(parseInt(zoom) < 200, `new image is fitted to the window (${zoom})`)

// manual calibration (Phase 7)
await page.getByTestId('calibration-input').fill('0.5')
await page.getByTestId('calibration-set').click()
await meta.getByText('0.5000 × 0.5000 µm').waitFor()
check(await meta.getByText('entered by user').isVisible(), 'manual calibration applied and labelled as user-entered')

// batch processing (Phase 7): both images, same method and settings
await page.getByTestId('batch-open').click()
await page.getByTestId('run-batch').click()
await page.getByTestId('batch-table').waitFor({ timeout: 120000 })
const batchRows = page.locator('[data-testid=batch-table] tbody tr')
const nImages = (await page.request.get(base + '/api/images').then((r) => r.json())).length
check((await batchRows.count()) === nImages, `batch table has one row per image (${nImages})`)
const batchCsv = await (await page.request.get(base + (await page.getByTestId('batch-csv').getAttribute('href')))).text()
const batchNames = new Set(batchCsv.trim().split('\n').slice(1).map((l) => l.split(',')[0]))
check(batchNames.size >= 2, `combined CSV contains nuclei from every image (${[...batchNames].join(', ')})`)
await page.screenshot({ path: `${shots}/10_batch.png` })
await page.getByTestId('open-compare').click()
await page.locator('[data-testid=compare-plot] .scatterlayer .trace').first().waitFor({ timeout: 30000 })
const nTraces = await page.locator('[data-testid=compare-plot] .scatterlayer .trace').count()
check(nTraces === nImages + 1, `comparison plot has one point cloud per image plus medians (${nTraces} traces)`)
const nPoints = await page.locator('[data-testid=compare-plot] .scatterlayer .trace .point').count()
check(nPoints > 50, `comparison plot shows individual nuclei (${nPoints} points)`)
await page.waitForTimeout(400)
await page.screenshot({ path: `${shots}/12_compare.png` })
await page.keyboard.press('Escape')
await page.getByTestId('compare-plot').waitFor({ state: 'detached' })
await page.getByTestId('open-cell-cycle').click()
await page.getByTestId('cell-cycle-per-image').waitFor({ timeout: 30000 })
check((await page.locator('[data-testid=cell-cycle-per-image] tbody tr').count()) === nImages, 'pooled cell cycle lists every image')
await page.keyboard.press('Escape')
await page.getByTestId('cell-cycle-per-image').waitFor({ state: 'detached' })
await batchRows.nth(1).getByRole('button').click()
await page.getByTestId('run-batch').waitFor({ state: 'detached' })
await inspector('Results')
await page.getByTestId('analysis-results').waitFor()
check(true, 'opening a batch result shows that image and its segmentation')

// 3. Invalid file gives a readable error
await page.locator('input[type=file]').first().setInputFiles({ name: 'notes.txt', mimeType: 'text/plain', buffer: Buffer.from('hello') })
await page.getByTestId('error').getByText('Unsupported file format').waitFor()
check(true, 'invalid file shows an error message')
await page.screenshot({ path: `${shots}/03_png_and_error.png` })

check(errors.length === 0, `no page errors ${errors.join('; ')}`)
await browser.close()
writeFileSync(`${shots}/RESULT.txt`, 'smoke test passed\n')
console.log('SMOKE TEST PASSED')
