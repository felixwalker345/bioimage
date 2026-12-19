import { Checkbox, Group, Modal, Select, Stack, Text } from '@mantine/core'
import { useEffect, useMemo, useState } from 'react'
import { type JobDistribution, getJobDistribution } from '../api'
import { Plot } from './Plot'

interface Props {
  jobId: string
  opened: boolean
  onClose: () => void
  onOpen: (imageId: string, analysisId: string) => void
}

const median = (xs: number[]) => {
  if (xs.length === 0) return NaN
  const s = [...xs].sort((a, b) => a - b)
  const m = Math.floor(s.length / 2)
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2
}

// Deterministic jitter, so the plot does not reshuffle on every render.
const jitter = (k: number) => (((Math.sin(k * 12.9898) * 43758.5453) % 1) + 1) % 1 - 0.5

/**
 * Compare one measurement across the images of a batch. Every nucleus is drawn as a
 * point (a strip plot) rather than only a bar of the mean, so differences in spread,
 * skew and outliers stay visible. The black bar marks each image's median.
 */
export function BatchCompare({ jobId, opened, onClose, onOpen }: Props) {
  const [column, setColumn] = useState<string | null>(null)
  const [includeBorder, setIncludeBorder] = useState(false)
  const [dist, setDist] = useState<JobDistribution | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!opened) return
    let alive = true
    getJobDistribution(jobId, column, includeBorder)
      .then((d) => alive && (setDist(d), setError(null)))
      .catch((e: Error) => alive && setError(e.message))
    return () => {
      alive = false
    }
  }, [jobId, column, includeBorder, opened])

  const plot = useMemo(() => {
    if (!dist) return null
    const names = dist.images.map((im) => im.image)
    const points: Partial<Plotly.Data>[] = dist.images.map((im, i) => {
      const kept = im.values.map((v, k) => [v, im.labels[k]] as const).filter(([v]) => v !== null)
      return {
        type: 'scatter',
        mode: 'markers',
        x: kept.map((_, k) => i + 0.35 * jitter(k + 1)),
        y: kept.map(([v]) => v),
        customdata: kept.map(() => [im.image_id, im.analysis_id]),
        text: kept.map(([, label]) => `${im.image} · nucleus ${label}`),
        hovertemplate: '%{text}<br>%{y:.4g}<extra></extra>',
        marker: { size: 5, opacity: 0.55 },
      }
    })
    const medians = dist.images.map((im) => median(im.values.filter((v): v is number => v !== null)))
    points.push({
      type: 'scatter',
      mode: 'markers',
      x: medians.map((_, i) => i),
      y: medians,
      hovertemplate: 'median %{y:.4g}<extra></extra>',
      marker: { symbol: 'line-ew', size: 34, line: { width: 3, color: '#8e8e93' } },
    })
    const unit = dist.unit && dist.unit !== '1' ? ` [${dist.unit}]` : ''
    const layout: Partial<Plotly.Layout> = {
      xaxis: { tickvals: names.map((_, i) => i), ticktext: names.map((n) => (n.length > 22 ? n.slice(0, 20) + '…' : n)) },
      yaxis: { title: { text: `${dist.column}${unit}` } },
      margin: { l: 65, r: 15, t: 10, b: 80 },
    }
    return { data: points, layout }
  }, [dist])

  return (
    <Modal opened={opened} onClose={onClose} title="Compare images" size="xl" data-testid="batch-compare">
      <Stack gap="xs">
        <Group align="flex-end">
          <Select
            label="Measurement"
            size="xs"
            w={240}
            data={dist?.columns.map((c) => ({ value: c.name, label: c.unit && c.unit !== '1' ? `${c.name} (${c.unit})` : c.name })) ?? []}
            value={dist?.column ?? null}
            onChange={setColumn}
            allowDeselect={false}
            searchable
            data-testid="compare-column"
          />
          <Checkbox
            size="xs"
            label="Include nuclei touching the image border"
            checked={includeBorder}
            onChange={(e) => setIncludeBorder(e.currentTarget.checked)}
          />
        </Group>
        {error && (
          <Text size="xs" c="red">
            {error}
          </Text>
        )}
        {plot && (
          <Plot
            data={plot.data}
            layout={plot.layout}
            height={380}
            testId="compare-plot"
            onPointClick={(cd) => {
              const [imageId, analysisId] = cd as [string, string]
              onClose()
              onOpen(imageId, analysisId)
            }}
          />
        )}
        <Text size="xs" c="dimmed">
          One point per nucleus; the white bar is each image&apos;s median. Click a point to open that image.
          {!includeBorder && ' Border-touching nuclei are left out because the edge cuts their shapes.'} Same
          method and settings for every image, but differences between images can still come from staining,
          focus or illumination, not only biology.
        </Text>
      </Stack>
    </Modal>
  )
}
