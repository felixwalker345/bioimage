import { describe, expect, it } from 'vitest'
import { histogram } from './stats'

describe('histogram', () => {
  it('counts every finite value exactly once', () => {
    const values = Array.from({ length: 500 }, (_, i) => Math.sin(i) * 10 + i / 50)
    const h = histogram([...values, NaN, Infinity])
    expect(h.counts.reduce((a, b) => a + b, 0)).toBe(500)
    expect(h.edges.length).toBe(h.counts.length + 1)
    expect(h.edges[0]).toBe(Math.min(...values))
  })

  it('uses the Freedman–Diaconis bin count', () => {
    // 1000 evenly spaced values in [0, 1]: IQR = 0.5, width = 2·0.5/10 = 0.1 -> 10 bins
    const v = Array.from({ length: 1000 }, (_, i) => i / 999)
    expect(histogram(v).counts.length).toBe(10)
  })

  it('handles constant and empty data', () => {
    expect(histogram([3, 3, 3]).counts).toEqual([3])
    expect(histogram([]).counts).toEqual([])
  })

  it('puts the maximum in the last bin', () => {
    const h = histogram([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
    expect(h.counts[h.counts.length - 1]).toBeGreaterThan(0)
  })
})
