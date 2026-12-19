// Typed client for the BioImage backend. Types mirror bioimage_engine.io.ImageMetadata.

export interface Calibration {
  pixel_size_x: number | null
  pixel_size_y: number | null
  source: 'ome' | 'imagej' | 'user' | 'none'
  unit: 'µm' | 'px'
  is_calibrated: boolean
}

export interface ImageMetadata {
  filename: string
  format: 'png' | 'jpeg' | 'tiff' | 'ome-tiff' | 'imagej-tiff'
  dtype: string
  bit_depth: number
  shape_tczyx: [number, number, number, number, number]
  original_axes: string
  channel_names: string[]
  is_rgb: boolean
  value_min: number
  value_max: number
  calibration: Calibration
  warnings: string[]
  extra: Record<string, unknown>
  size_t: number
  size_c: number
  size_z: number
  height: number
  width: number
  calibration_from_file?: Calibration
}

export interface ImageRecord {
  id: string
  uploaded_at: string
  sha256: string
  size_bytes: number
  metadata: ImageMetadata
}

export type ContrastMode = 'percentile' | 'full-range' | 'dtype-range'

export interface PlaneSelection {
  channel: number
  z: number
  t: number
  mode: ContrastMode
}

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function check(res: Response): Promise<Response> {
  if (res.ok) return res
  let message = `${res.status} ${res.statusText}`
  try {
    const body = await res.json()
    if (typeof body.detail === 'string') message = body.detail
  } catch {
    /* response was not JSON */
  }
  throw new ApiError(res.status, message)
}

export async function listImages(): Promise<ImageRecord[]> {
  return (await check(await fetch('/api/images'))).json()
}

export async function uploadImage(file: File): Promise<ImageRecord> {
  const form = new FormData()
  form.append('file', file)
  return (await check(await fetch('/api/images', { method: 'POST', body: form }))).json()
}

export interface SampleInfo {
  name: string
  title: string
  description: string
  kind: 'real' | 'synthetic'
  available: boolean
}

export async function listSamples(): Promise<SampleInfo[]> {
  return (await check(await fetch('/api/samples'))).json()
}

/** Copy one of the bundled sample images into the workspace, as if uploaded. */
export async function loadSample(name: string): Promise<ImageRecord> {
  return (await check(await fetch(`/api/samples/${encodeURIComponent(name)}`, { method: 'POST' }))).json()
}

export async function deleteImage(id: string): Promise<void> {
  await check(await fetch(`/api/images/${id}`, { method: 'DELETE' }))
}

export function displayUrl(id: string, s: PlaneSelection): string {
  const q = new URLSearchParams({
    channel: String(s.channel),
    z: String(s.z),
    t: String(s.t),
    mode: s.mode,
  })
  return `/api/images/${id}/display.png?${q}`
}

// ---------------------------------------------------------------- detection (Phase 2)

export interface PreprocessParams {
  background: 'none' | 'opening'
  background_radius: number
  denoise: 'none' | 'gaussian' | 'median'
  denoise_size: number
}

export interface DetectionParams {
  threshold_method: 'otsu' | 'li' | 'triangle' | 'local' | 'manual'
  threshold_value: number | null
  threshold_scale: number
  local_block_size: number
  local_offset: number
  min_area: number
  fill_holes: boolean
  opening_radius: number
  seed_source: 'distance' | 'intensity'
  min_seed_distance: number
  seed_smoothing: number
}

export interface DetectionRequest {
  plane: { channel: number; z: number; t: number }
  preprocess: PreprocessParams
  detection: DetectionParams
}

export interface DetectionParamInfo {
  defaults: DetectionRequest
  // JSON Schema from the backend; used for help text only.
  descriptions: Record<string, string>
}

export interface DetectionResult {
  id: string
  kind: 'detection'
  created_at: string
  inputs: Record<string, unknown>
  params: { preprocess: PreprocessParams; detection: DetectionParams }
  results: {
    threshold: number | null
    n_seeds: number
    n_components: number
    foreground_fraction: number
    warnings: string[]
  }
  software: Record<string, string>
  seeds: [number, number][]
}

export type DetectionLayer = 'processed' | 'seed_map' | 'background' | 'mask'

export async function getDetectionParams(): Promise<DetectionParamInfo> {
  const body = await (await check(await fetch('/api/detection-params'))).json()
  const descriptions: Record<string, string> = {}
  for (const def of Object.values(body.schema.$defs ?? {}) as { properties?: object }[]) {
    for (const [k, v] of Object.entries(def.properties ?? {})) {
      if ((v as { description?: string }).description) descriptions[k] = (v as { description: string }).description
    }
  }
  return { defaults: body.defaults, descriptions }
}

export async function runDetection(imageId: string, req: DetectionRequest): Promise<DetectionResult> {
  const res = await fetch(`/api/images/${imageId}/detections`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(req),
  })
  if (res.status === 422) {
    const body = await res.json()
    const detail = Array.isArray(body.detail)
      ? body.detail.map((d: { loc: string[]; msg: string }) => `${d.loc.slice(1).join('.')}: ${d.msg}`).join('; ')
      : body.detail
    throw new ApiError(422, detail)
  }
  return (await check(res)).json()
}

export function layerUrl(analysisId: string, layer: AnalysisLayer): string {
  return `/api/analyses/${analysisId}/layers/${layer}.png`
}

// ---------------------------------------------------------------- segmentation (Phase 3)

export interface SegmentationParams {
  landscape: 'distance' | 'intensity'
  compactness: number
  intensity_smoothing: number
}

export interface ClassicalParams {
  preprocess: PreprocessParams
  detection: DetectionParams
  segmentation: SegmentationParams
}

/** Parameters of a deep-learning method: a flat set of numbers / strings (or null = model default). */
export type GenericParams = Record<string, number | string | null>
export type MethodParams = ClassicalParams | GenericParams

export interface MethodInfo {
  name: string
  title: string
  description: string
  available: boolean
  defaults: MethodParams
  descriptions: Record<string, string>
}

export const isClassical = (name: string) => name === 'classical-watershed'

// Preferred default methods, best first: the first one that is installed is selected.
// D7 (Felix, 2026-12-19, after the BBBC038 check): Cellpose-SAM; replaces D6 (StarDist).
export const DEFAULT_METHODS = ['cellpose', 'stardist', 'classical-watershed']

export interface SegmentationResult {
  id: string
  kind: 'segmentation'
  created_at: string
  inputs: Record<string, unknown>
  params: (ClassicalParams | GenericParams) & { method: string }
  results: {
    layers: string[]
    n_objects: number
    n_seeds: number
    threshold: number | null
    border_labels: number[]
    warnings: string[]
    summary: PopulationSummary
  }
  software: Record<string, string>
  seeds: [number, number][]
}

export type AnalysisLayer = DetectionLayer | 'landscape' | 'labels' | 'outlines' | 'flagged'

export interface NucleusInfo {
  label: number
  area_px?: number
  centroid?: [number, number]
  bbox?: [number, number, number, number]
  touches_border?: boolean
  polygon?: [number, number][]
}

function schemaDescriptions(schema: { $defs?: object; properties?: object }): Record<string, string> {
  const out: Record<string, string> = {}
  for (const def of [schema, ...(Object.values(schema.$defs ?? {}) as object[])] as { properties?: object }[]) {
    for (const [k, v] of Object.entries(def.properties ?? {})) {
      const d = (v as { description?: string }).description
      if (d) out[k] = d
    }
  }
  return out
}

export async function getMethods(): Promise<MethodInfo[]> {
  const body = await (await check(await fetch('/api/methods'))).json()
  return body.map((m: MethodInfo & { schema: object }) => ({
    name: m.name,
    title: m.title,
    description: m.description,
    available: m.available ?? true,
    defaults: m.defaults,
    descriptions: schemaDescriptions(m.schema),
  }))
}

export async function runSegmentation(
  imageId: string,
  plane: { channel: number; z: number; t: number },
  method: string,
  params: MethodParams,
): Promise<SegmentationResult> {
  const res = await fetch(`/api/images/${imageId}/segmentations`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ plane, method, params }),
  })
  return (await check(res)).json()
}

export async function nucleusAt(analysisId: string, row: number, col: number): Promise<NucleusInfo> {
  const q = new URLSearchParams({ row: String(row), col: String(col) })
  return (await check(await fetch(`/api/analyses/${analysisId}/objects/at?${q}`))).json()
}

// ---------------------------------------------------------------- measurements (Phase 4)

export interface MeasurementColumn {
  name: string
  unit: string
  description: string
}

export type MeasurementRow = Record<string, number | boolean | null>

export interface MeasurementTable {
  columns: MeasurementColumn[]
  rows: MeasurementRow[]
}

export interface FeatureSummary {
  n: number
  mean: number
  sd: number | null
  median: number
  q25: number
  q75: number
  min: number
  max: number
  unit: string
}

export interface PopulationSummary {
  count: number
  count_interior: number
  count_touching_border: number
  count_saturated: number
  count_flagged?: number
  flag_counts?: Record<string, number>
  image_area_px: number
  intensity_background: number | null
  features: Record<string, FeatureSummary | null>
  clark_evans_R?: number
  image_area_mm2?: number
  density_per_mm2?: number
  pixel_size_um?: number
}

export async function getMeasurements(analysisId: string): Promise<MeasurementTable> {
  return (await check(await fetch(`/api/analyses/${analysisId}/measurements`))).json()
}

export async function nucleusByLabel(analysisId: string, label: number): Promise<NucleusInfo> {
  return (await check(await fetch(`/api/analyses/${analysisId}/objects/${label}`))).json()
}

export function exportUrl(analysisId: string, kind: 'csv' | 'zip'): string {
  return `/api/analyses/${analysisId}/export.${kind}`
}

// ---------------------------------------------------------------- jobs, history, calibration (Phase 7)

export type JobStatus = 'queued' | 'running' | 'done' | 'failed' | 'interrupted' | 'cancelled'

export interface JobItem {
  image_id: string
  filename: string
  status: JobStatus
  analysis_id: string | null
  n_objects: number | null
  seconds: number | null
  error: string | null
}

export interface Job {
  id: string
  created_at: string
  status: JobStatus
  method: string
  params: MethodParams
  plane: { channel: number; z: number; t: number }
  total: number
  done: number
  current: string | null
  items: JobItem[]
  cancel_requested?: boolean
}

export async function createJob(
  imageIds: string[],
  plane: { channel: number; z: number; t: number },
  method: string,
  params: MethodParams,
): Promise<Job> {
  const res = await fetch('/api/jobs', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ image_ids: imageIds, plane, method, params }),
  })
  return (await check(res)).json()
}

export async function getJob(id: string): Promise<Job> {
  return (await check(await fetch(`/api/jobs/${id}`))).json()
}

/** Poll a job until it finishes; onProgress is called after every poll. */
export async function waitForJob(id: string, onProgress: (job: Job) => void, intervalMs = 400): Promise<Job> {
  for (;;) {
    const job = await getJob(id)
    onProgress(job)
    if (job.status !== 'queued' && job.status !== 'running') return job
    await new Promise((r) => setTimeout(r, intervalMs))
  }
}

/** Ask a job to stop; a running job stops after its current image. */
export async function cancelJob(id: string): Promise<Job> {
  return (await check(await fetch(`/api/jobs/${id}/cancel`, { method: 'POST' }))).json()
}

export type JobSummaryRow = Record<string, string | number | null>

export interface JobDistribution {
  columns: { name: string; unit: string }[]
  column: string | null
  unit: string
  include_border: boolean
  images: { image: string; image_id: string; analysis_id: string; labels: number[]; values: (number | null)[] }[]
}

export async function getJobDistribution(id: string, column: string | null, includeBorder: boolean): Promise<JobDistribution> {
  const q = new URLSearchParams({ include_border: String(includeBorder) })
  if (column) q.set('column', column)
  return (await check(await fetch(`/api/jobs/${id}/distribution?${q}`))).json()
}

export async function getJobSummary(id: string): Promise<JobSummaryRow[]> {
  return (await (await check(await fetch(`/api/jobs/${id}/summary`))).json()).rows
}

export const jobExportUrl = (id: string, kind: 'csv' | 'zip') => `/api/jobs/${id}/export.${kind}`

export async function getAnalysis(id: string): Promise<SegmentationResult> {
  return (await check(await fetch(`/api/analyses/${id}`))).json()
}

export interface PastAnalysis {
  id: string
  created_at: string
  method: string
  plane: { channel: number; z: number; t: number }
  n_objects: number
}

export async function listAnalyses(imageId: string): Promise<PastAnalysis[]> {
  return (await check(await fetch(`/api/images/${imageId}/analyses`))).json()
}

export async function setCalibration(imageId: string, pixelSizeUm: number | null): Promise<ImageRecord> {
  const res = await fetch(`/api/images/${imageId}/calibration`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ pixel_size_um: pixelSizeUm }),
  })
  return (await check(res)).json()
}

// ------------------------------------------------------------------ cell cycle (Phase 8)
export const PHASES = ['sub-G1', 'G1', 'S', 'G2/M', '>4N'] as const
export type Phase = (typeof PHASES)[number]

export interface CellCycleReport {
  unit: string
  relative: boolean
  assumption: string
  dna_column?: string
  result: {
    n_used: number
    n_excluded: number
    g1_peak: number | null
    g2_peak: number | null
    g2_g1_ratio: number | null
    g1_cv: number | null
    fractions: Partial<Record<Phase, number>>
    counts: Partial<Record<Phase, number>>
    warnings: string[]
    ok: boolean
  } | null
  curves: { x?: number[]; G1?: number[]; S?: number[]; 'G2/M'?: number[] }
  nuclei: { label: number[]; dna: number[]; phase: string[]; image?: string[] }
  per_image?: ({ image: string; analysis_id: string; n_used: number } & Partial<Record<Phase, number | null>>)[]
  per_image_note?: string
}

export async function getCellCycle(analysisId: string): Promise<CellCycleReport> {
  return (await check(await fetch(`/api/analyses/${analysisId}/cell-cycle`))).json()
}

export async function getJobCellCycle(jobId: string): Promise<CellCycleReport> {
  return (await check(await fetch(`/api/jobs/${jobId}/cell-cycle`))).json()
}

