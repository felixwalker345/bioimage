import { Alert, Group, Stack, Table, Text } from '@mantine/core'
import { useMemo } from 'react'
import { type CellCycleReport, PHASES } from '../api'
import { Plot } from './Plot'

// One colour per phase, used for bars, curves and the table (colour-blind-safe set).
const PHASE_COLOURS: Record<string, string> = {
  'sub-G1': '#8c8c8c',
  G1: '#1f77b4',
  S: '#2ca02c',
  'G2/M': '#d95f02',
  '>4N': '#9467bd',
}

const pct = (v: number | null | undefined) => (v == null ? '–' : `${(100 * v).toFixed(1)} %`)

/**
 * DNA-content histogram with the fitted G1 / S / G2-M model and the phase fractions.
 * Interpretation stage: the panel always shows the assumption and any warnings, and
 * never shows fractions without the histogram they came from.
 */
export function CellCyclePanel({ report }: { report: CellCycleReport }) {
  const r = report.result
  const plot = useMemo(() => {
    const dna = report.nuclei.dna
    if (!r || dna.length === 0) return null
    const top = r.g2_peak ? r.g2_peak * 1.6 : Math.max(...dna)
    const nBins = 60
    const width = top / nBins
    // stacked histogram by assigned phase, so the reader sees how nuclei were called
    const traces: Partial<Plotly.Data>[] = PHASES.map((ph) => {
      const counts = new Array(nBins).fill(0)
      dna.forEach((v, i) => {
        if (report.nuclei.phase[i] === ph && v >= 0 && v < top) counts[Math.floor(v / width)]++
      })
      return {
        type: 'bar',
        name: ph,
        x: counts.map((_, i) => (i + 0.5) * width),
        y: counts,
        width: width,
        marker: { color: PHASE_COLOURS[ph], opacity: 0.55 },
        hovertemplate: `${ph}: %{y} nuclei<extra></extra>`,
      }
    })
    const c = report.curves
    if (c.x) {
      const scaleBy = dna.length * width // density -> expected count per bin
      for (const ph of ['G1', 'S', 'G2/M'] as const) {
        traces.push({
          type: 'scatter',
          mode: 'lines',
          name: `${ph} (model)`,
          x: c.x,
          y: c[ph]!.map((v) => v * scaleBy),
          line: { color: PHASE_COLOURS[ph], width: 2 },
          hoverinfo: 'skip',
        })
      }
      const total = c.x.map((_, i) => (c.G1![i] + c.S![i] + c['G2/M']![i]) * scaleBy)
      traces.push({ type: 'scatter', mode: 'lines', name: 'model total', x: c.x, y: total, line: { color: '#8e8e93', width: 1.5, dash: 'dot' }, hoverinfo: 'skip' })
    }
    return {
      data: traces,
      layout: {
        barmode: 'stack' as const,
        showlegend: true,
        legend: { orientation: 'h' as const, y: 1.15, font: { size: 10 } },
        xaxis: { title: { text: report.relative ? 'DNA content (G1 = 1)' : 'Integrated DNA-stain intensity (local background subtracted)' } },
        yaxis: { title: { text: 'Nuclei' } },
        margin: { l: 50, r: 10, t: 30, b: 45 },
      },
    }
  }, [report, r])

  if (!r) return <Text size="xs">No usable nuclei.</Text>
  return (
    <Stack gap={6} data-testid="cell-cycle">
      {r.warnings.length > 0 && (
        <Alert color="yellow" p="xs" data-testid="cell-cycle-warnings">
          {r.warnings.map((w) => (
            <Text size="xs" key={w}>
              {w}
            </Text>
          ))}
        </Alert>
      )}
      <Group align="flex-start" gap="md" wrap="nowrap">
        <div style={{ flex: 1, minWidth: 0 }}>
          {plot && (
            <Plot
              testId="dna-histogram"
              height={260}
              data={plot.data}
              layout={plot.layout}
            />
          )}
        </div>
        <Stack gap={4} w={260}>
          <Table fz="xs" verticalSpacing={2} data-testid="phase-table">
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Phase</Table.Th>
                <Table.Th ta="right" title="Fraction from the fitted model (sub-G1 and >4N: counted)">
                  Fraction
                </Table.Th>
                <Table.Th ta="right" title="Nuclei whose most likely phase this is">
                  Nuclei
                </Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {PHASES.map((ph) => (
                <Table.Tr key={ph}>
                  <Table.Td>
                    <span style={{ color: PHASE_COLOURS[ph] }}>■</span> {ph}
                  </Table.Td>
                  <Table.Td ta="right">{pct(r.fractions[ph])}</Table.Td>
                  <Table.Td ta="right">{r.counts[ph] ?? '–'}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
          <Text size="xs" c="dimmed">
            {r.n_used} nuclei used ({r.n_excluded} excluded: border, QC flags). G2/G1 ratio{' '}
            <b data-testid="g2-g1-ratio">{r.g2_g1_ratio?.toFixed(2) ?? '–'}</b> (expected ≈ 2), G1 peak CV{' '}
            {r.g1_cv != null ? `${(100 * r.g1_cv).toFixed(1)} %` : '–'}.
          </Text>
        </Stack>
      </Group>
      {report.per_image && report.per_image.length > 0 && (
        <Table fz="xs" verticalSpacing={2} data-testid="cell-cycle-per-image">
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Image</Table.Th>
              <Table.Th ta="right">Nuclei</Table.Th>
              {PHASES.map((ph) => (
                <Table.Th ta="right" key={ph}>
                  {ph}
                </Table.Th>
              ))}
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {report.per_image.map((row) => (
              <Table.Tr key={row.analysis_id}>
                <Table.Td maw={220} style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {row.image}
                </Table.Td>
                <Table.Td ta="right">{row.n_used}</Table.Td>
                {PHASES.map((ph) => (
                  <Table.Td ta="right" key={ph}>
                    {pct(row[ph])}
                  </Table.Td>
                ))}
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      )}
      {report.per_image_note && (
        <Text size="xs" c="dimmed">
          {report.per_image_note}
        </Text>
      )}
      <Text size="xs" c="dimmed" data-testid="cell-cycle-assumption">
        {report.assumption}
      </Text>
    </Stack>
  )
}
