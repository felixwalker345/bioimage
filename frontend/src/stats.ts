// Small statistics helpers for charts, unit-tested in stats.test.ts.

export interface Histogram {
  edges: number[] // length bins + 1
  counts: number[]
}

function quantile(sorted: number[], q: number): number {
  const pos = (sorted.length - 1) * q
  const lo = Math.floor(pos)
  const hi = Math.ceil(pos)
  return sorted[lo] + (sorted[hi] - sorted[lo]) * (pos - lo)
}

/**
 * Histogram with the Freedman–Diaconis bin width, 2·IQR·n^(−1/3), which adapts to the
 * spread of the data and is robust to outliers. Falls back to Sturges' rule
 * (⌈log2 n⌉ + 1 bins) when the IQR is zero. Bins are capped at 60.
 */
export function histogram(values: number[]): Histogram {
  const v = values.filter((x) => Number.isFinite(x)).sort((a, b) => a - b)
  if (v.length === 0) return { edges: [], counts: [] }
  const min = v[0]
  const max = v[v.length - 1]
  if (min === max) return { edges: [min - 0.5, max + 0.5], counts: [v.length] }
  const iqr = quantile(v, 0.75) - quantile(v, 0.25)
  // bins = range / width, with width = 2·IQR / ∛n
  let bins = iqr > 0 ? Math.ceil(((max - min) * Math.cbrt(v.length)) / (2 * iqr)) : Math.ceil(Math.log2(v.length)) + 1
  bins = Math.max(1, Math.min(60, bins))
  const width = (max - min) / bins
  const edges = Array.from({ length: bins + 1 }, (_, i) => min + i * width)
  const counts = new Array(bins).fill(0)
  for (const x of v) counts[Math.min(bins - 1, Math.floor((x - min) / width))]++
  return { edges, counts }
}
