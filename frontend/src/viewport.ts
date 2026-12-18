// Pure maths for the zoom/pan viewer, kept separate so it can be unit-tested.
//
// The image is drawn with the CSS transform  translate(x, y) scale(scale),
// so an image pixel (u, v) appears on screen at (x + u*scale, y + v*scale).

export interface Viewport {
  x: number
  y: number
  scale: number
}

export const MIN_SCALE = 0.05
export const MAX_SCALE = 64

export function clampScale(s: number): number {
  return Math.min(MAX_SCALE, Math.max(MIN_SCALE, s))
}

/** Scale and centre the image so it fits entirely inside the container. */
export function fitViewport(imgW: number, imgH: number, boxW: number, boxH: number): Viewport {
  const scale = clampScale(Math.min(boxW / imgW, boxH / imgH) * 0.95)
  return { scale, x: (boxW - imgW * scale) / 2, y: (boxH - imgH * scale) / 2 }
}

/** Zoom by `factor` keeping the screen point (px, py) fixed over the same image pixel. */
export function zoomAt(v: Viewport, factor: number, px: number, py: number): Viewport {
  const scale = clampScale(v.scale * factor)
  const k = scale / v.scale
  return { scale, x: px - (px - v.x) * k, y: py - (py - v.y) * k }
}

/** Convert a screen point (relative to the container) to image pixel coordinates. */
export function screenToImage(v: Viewport, px: number, py: number): { u: number; v: number } {
  return { u: (px - v.x) / v.scale, v: (py - v.y) / v.scale }
}
