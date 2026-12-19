import { Loader, useComputedColorScheme } from '@mantine/core'
import { useEffect, useRef, useState } from 'react'

type PlotlyModule = typeof import('plotly.js-basic-dist-min').default

interface Props {
  data: Partial<Plotly.Data>[]
  layout?: Partial<Plotly.Layout>
  height: number
  onPointClick?: (customdata: unknown) => void
  testId?: string
}

const FONT = '-apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif'
const baseLayout = (dark: boolean): Partial<Plotly.Layout> => ({
  paper_bgcolor: 'rgba(0,0,0,0)',
  plot_bgcolor: 'rgba(0,0,0,0)',
  font: { color: dark ? '#98989d' : '#6e6e73', size: 11, family: FONT },
  margin: { l: 55, r: 15, t: 10, b: 45 },
  xaxis: { gridcolor: dark ? '#2c2c2e' : '#e5e5ea', zerolinecolor: dark ? '#48484a' : '#c7c7cc' },
  yaxis: { gridcolor: dark ? '#2c2c2e' : '#e5e5ea', zerolinecolor: dark ? '#48484a' : '#c7c7cc' },
  showlegend: false,
})

/** Thin wrapper around Plotly, loaded lazily so the first page load stays small. */
export function Plot({ data, layout, height, onPointClick, testId }: Props) {
  const ref = useRef<HTMLDivElement>(null)
  const [plotly, setPlotly] = useState<PlotlyModule | null>(null)
  const clickRef = useRef(onPointClick)
  const dark = useComputedColorScheme('dark') === 'dark'

  useEffect(() => {
    clickRef.current = onPointClick
  }, [onPointClick])

  useEffect(() => {
    let alive = true
    void import('plotly.js-basic-dist-min').then((m) => alive && setPlotly(() => m.default))
    return () => {
      alive = false
    }
  }, [])

  useEffect(() => {
    const el = ref.current
    if (!plotly || !el) return
    const BASE_LAYOUT = baseLayout(dark)
    const merged = {
      ...BASE_LAYOUT,
      ...layout,
      height,
      xaxis: { ...BASE_LAYOUT.xaxis, ...layout?.xaxis },
      yaxis: { ...BASE_LAYOUT.yaxis, ...layout?.yaxis },
    }
    void plotly.react(el, data as Plotly.Data[], merged, { displaylogo: false, responsive: true }).then(() => {
      const plotEl = el as unknown as Plotly.PlotlyHTMLElement
      plotEl.removeAllListeners?.('plotly_click')
      plotEl.on('plotly_click', (ev: Plotly.PlotMouseEvent) => {
        const cd = ev.points[0]?.customdata
        if (cd !== undefined) clickRef.current?.(cd)
      })
    })
  }, [plotly, data, layout, height, dark])

  useEffect(() => {
    const el = ref.current
    return () => {
      if (plotly && el) plotly.purge(el)
    }
  }, [plotly])

  return (
    <div ref={ref} data-testid={testId} style={{ width: '100%', minHeight: height }}>
      {!plotly && <Loader size="sm" />}
    </div>
  )
}
