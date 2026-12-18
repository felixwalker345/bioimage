import { describe, expect, it } from 'vitest'
import { MAX_SCALE, fitViewport, screenToImage, zoomAt } from './viewport'

describe('viewport maths', () => {
  it('fits a wide image and centres it', () => {
    const v = fitViewport(1000, 500, 500, 500)
    expect(v.scale).toBeCloseTo(0.475)
    expect(v.x).toBeCloseTo((500 - 1000 * 0.475) / 2)
    expect(v.y).toBeCloseTo((500 - 500 * 0.475) / 2)
  })

  it('keeps the pixel under the cursor fixed when zooming', () => {
    const v0 = { x: 10, y: 20, scale: 2 }
    const before = screenToImage(v0, 150, 90)
    const v1 = zoomAt(v0, 1.5, 150, 90)
    const after = screenToImage(v1, 150, 90)
    expect(after.u).toBeCloseTo(before.u)
    expect(after.v).toBeCloseTo(before.v)
    expect(v1.scale).toBeCloseTo(3)
  })

  it('clamps the zoom level', () => {
    expect(zoomAt({ x: 0, y: 0, scale: 60 }, 10, 0, 0).scale).toBe(MAX_SCALE)
  })
})
