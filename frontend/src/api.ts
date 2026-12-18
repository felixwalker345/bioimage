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
