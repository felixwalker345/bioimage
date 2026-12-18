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

export function layerUrl(analysisId: string, layer: DetectionLayer): string {
  return `/api/detections/${analysisId}/layers/${layer}.png`
}
