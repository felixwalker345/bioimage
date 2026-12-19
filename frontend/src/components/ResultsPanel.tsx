import {
  Alert,
  Badge,
  Button,
  Group,
  ScrollArea,
  Select,
  SimpleGrid,
  Stack,
  Switch,
  Table,
  Tabs,
  Text,
  Tooltip,
  UnstyledButton,
} from '@mantine/core'
import { useEffect, useMemo, useRef, useState } from 'react'
import type { CellCycleReport, MeasurementColumn, MeasurementRow, MeasurementTable, PopulationSummary } from '../api'
import { exportUrl, getCellCycle } from '../api'
import { CellCyclePanel } from './CellCyclePanel'
import { histogram } from '../stats'
import { Plot } from './Plot'

interface Props {
  analysisId: string
  table: MeasurementTable
  summary: PopulationSummary
  calibrated: boolean
  selectedLabel: number | null
  onSelect: (label: number) => void
}

// Shape features computed on nuclei cut by the image edge are wrong.
const SHAPE = new Set([
  'area', 'perimeter', 'equivalent_diameter', 'major_axis_length', 'minor_axis_length',
  'feret_diameter_max', 'aspect_ratio', 'eccentricity', 'circularity', 'solidity', 'convexity',
  'extent', 'orientation_deg',
])
const DEFAULT_COLUMNS = [
  'label', 'area', 'perimeter', 'circularity', 'eccentricity', 'aspect_ratio', 'solidity',
  'intensity_mean', 'intensity_integrated_bgsub', 'nearest_neighbour_distance', 'touches_border',
]
const PLOTTABLE_EXCLUDE = new Set(['label', 'touches_border', 'bbox_min_x', 'bbox_min_y', 'bbox_max_x', 'bbox_max_y'])

const base = (name: string) => name.replace(/_um2?$/, '')

function fmt(v: number | boolean | null | undefined): string {
  if (v === null || v === undefined) return '–'
  if (typeof v === 'boolean') return v ? 'yes' : ''
  if (Number.isInteger(v)) return String(v)
  const a = Math.abs(v)
  return a >= 1e5 || (a > 0 && a < 1e-3) ? v.toExponential(3) : v.toPrecision(4)
}

function label(col: MeasurementColumn | undefined): string {
  if (!col) return ''
  const unit = col.unit && col.unit !== '1' ? ` [${col.unit}]` : ''
  return `${col.name}${unit}`
}

export function ResultsPanel({ analysisId, table, summary, calibrated, selectedLabel, onSelect }: Props) {
  const [tab, setTab] = useState<string | null>('summary')
  const [cellCycle, setCellCycle] = useState<{ id: string; report: CellCycleReport | null; error: string | null } | null>(null)
  useEffect(() => {
    if (tab !== 'cellcycle' || cellCycle?.id === analysisId) return
    let alive = true
    getCellCycle(analysisId)
      .then((report) => alive && setCellCycle({ id: analysisId, report, error: null }))
      .catch((e: Error) => alive && setCellCycle({ id: analysisId, report: null, error: e.message }))
    return () => {
      alive = false
    }
  }, [tab, analysisId, cellCycle?.id])
  const [allColumns, setAllColumns] = useState(false)
  const [sort, setSort] = useState<{ key: string; asc: boolean }>({ key: 'label', asc: true })
  const [histFeature, setHistFeature] = useState('area')
  const [xFeature, setXFeature] = useState('area')
  const [yFeature, setYFeature] = useState('intensity_integrated_bgsub')
  const [colourFeature, setColourFeature] = useState('area')
  const [excludeBorder, setExcludeBorder] = useState(true)
  const selectedRowRef = useRef<HTMLTableRowElement>(null)

  const cols = useMemo(() => Object.fromEntries(table.columns.map((c) => [c.name, c])), [table])
  // Prefer micrometre columns when the image is calibrated.
  const pref = (name: string) => (calibrated && cols[`${name}_um2`] ? `${name}_um2` : calibrated && cols[`${name}_um`] ? `${name}_um` : name)

  const shown = (allColumns ? table.columns.map((c) => c.name) : DEFAULT_COLUMNS.map(pref)).filter((c) => cols[c])
  // Options use base feature names; pref() maps them to µm columns when calibrated.
  const plottable = table.columns
    .map((c) => c.name)
    .filter((n) => !PLOTTABLE_EXCLUDE.has(n) && !/_um2?$/.test(n))
    .map((n) => ({ value: n, label: label(cols[pref(n)]) }))

  const rows = useMemo(() => {
    const r = [...table.rows]
    r.sort((a, b) => {
      const va = a[sort.key] as number
      const vb = b[sort.key] as number
      return (va === vb ? 0 : va === null ? 1 : vb === null ? -1 : va < vb ? -1 : 1) * (sort.asc ? 1 : -1)
    })
    return r
  }, [table, sort])

  useEffect(() => {
    selectedRowRef.current?.scrollIntoView({ block: 'nearest' })
  }, [selectedLabel, tab])

  const usable = (feature: string) =>
    table.rows.filter((r) => !(excludeBorder && SHAPE.has(base(feature)) && r.touches_border))
  const values = (rs: MeasurementRow[], f: string) => rs.map((r) => r[f] as number)

  const h = histogram(values(usable(pref(histFeature)), pref(histFeature)))
  const scatterRows = table.rows.filter(
    (r) => !(excludeBorder && (SHAPE.has(base(xFeature)) || SHAPE.has(base(yFeature))) && r.touches_border),
  )
  const sel = table.rows.find((r) => r.label === selectedLabel)
  const f = summary.features

  const stat = (name: string, title: string) => {
    const s = f[name]
    if (!s) return null
    const k = pref(name)
    const scale = k === name ? 1 : k.endsWith('_um2') ? summary.pixel_size_um! ** 2 : summary.pixel_size_um!
    const unit = k === name ? (s.unit === '1' ? '' : ` ${s.unit}`) : k.endsWith('_um2') ? ' µm²' : ' µm'
    return (
      <Stack gap={0} key={name}>
        <Text size="xs" c="dimmed">
          {title} (n = {s.n})
        </Text>
        <Text size="sm" ff="monospace">
          {fmt(s.mean * scale)} ± {s.sd === null ? '–' : fmt(s.sd * scale)}
          {unit}
        </Text>
        <Text size="xs" c="dimmed" ff="monospace">
          median {fmt(s.median * scale)} (IQR {fmt(s.q25 * scale)}–{fmt(s.q75 * scale)})
        </Text>
      </Stack>
    )
  }

  return (
    <Tabs value={tab} onChange={setTab} h="100%" style={{ display: 'flex', flexDirection: 'column' }} data-testid="results-panel">
      <Group justify="space-between" pr="sm" wrap="nowrap">
        <Tabs.List style={{ flexWrap: 'nowrap' }}>
          <Tabs.Tab value="summary">Summary</Tabs.Tab>
          <Tabs.Tab value="table">Measurements ({table.rows.length})</Tabs.Tab>
          <Tabs.Tab value="charts">Charts</Tabs.Tab>
          <Tabs.Tab value="cellcycle" data-testid="tab-cellcycle">
            Cell cycle
          </Tabs.Tab>
        </Tabs.List>
        <Group gap="xs" wrap="nowrap" data-tour="export">
          <Button size="compact-xs" variant="default" component="a" href={exportUrl(analysisId, 'csv')} data-testid="export-csv">
            Export CSV
          </Button>
          <Tooltip label="Measurements, summary, provenance manifest, label image and annotated PNG">
            <Button size="compact-xs" variant="default" component="a" href={exportUrl(analysisId, 'zip')} data-testid="export-zip">
              Export all (.zip)
            </Button>
          </Tooltip>
        </Group>
      </Group>

      <Tabs.Panel value="summary" style={{ flex: 1, minHeight: 0 }}>
        <ScrollArea h="100%" p="sm">
          <SimpleGrid cols={{ base: 2, lg: 4 }} spacing="md" verticalSpacing="sm">
            <Stack gap={0}>
              <Text size="xs" c="dimmed">
                Nuclei
              </Text>
              <Text size="xl" fw={700} data-testid="summary-count">
                {summary.count}
              </Text>
              <Text size="xs" c="dimmed">
                {summary.count_interior} interior · {summary.count_touching_border} at border
              </Text>
            </Stack>
            <Stack gap={0}>
              <Text size="xs" c="dimmed">
                Density
              </Text>
              {summary.density_per_mm2 !== undefined ? (
                <Text size="sm" ff="monospace">
                  {fmt(summary.density_per_mm2)} nuclei/mm²
                </Text>
              ) : (
                <Text size="xs" c="yellow.4">
                  Needs a calibrated image
                </Text>
              )}
              {summary.clark_evans_R !== undefined && (
                <Tooltip
                  multiline
                  w={300}
                  label="Clark–Evans R = mean nearest-neighbour distance ÷ value expected for random positions. <1 clustered, ≈1 random, >1 evenly spaced. Not corrected for edge effects; no significance test."
                >
                  <Text size="xs" c="dimmed" style={{ cursor: 'help' }}>
                    Clark–Evans R = {summary.clark_evans_R.toFixed(2)} ⓘ
                  </Text>
                </Tooltip>
              )}
            </Stack>
            {stat('area', 'Area')}
            {stat('perimeter', 'Perimeter')}
            {stat('equivalent_diameter', 'Equivalent diameter')}
            {stat('circularity', 'Circularity')}
            {stat('eccentricity', 'Eccentricity')}
            {stat('solidity', 'Solidity')}
            {stat('aspect_ratio', 'Aspect ratio')}
            {stat('intensity_mean', 'Mean intensity')}
            {stat('intensity_integrated_bgsub', 'Integrated intensity (bg-subtracted)')}
            {stat('nearest_neighbour_distance', 'Nearest-neighbour distance')}
          </SimpleGrid>
          <Stack gap={4} mt="sm">
            {summary.count_saturated > 0 && (
              <Alert color="orange" variant="light" p="xs">
                <Text size="xs">
                  {summary.count_saturated} nuclei contain saturated pixels; their intensities are underestimates.
                </Text>
              </Alert>
            )}
            <Text size="xs" c="dimmed">
              Values are mean ± SD (sample). Shape statistics exclude nuclei touching the image border; intensity
              statistics include them. Intensities are raw values; background level used for subtraction:{' '}
              {fmt(summary.intensity_background)}. These describe this segmentation of this image, not a
              validated biological measurement.
            </Text>
          </Stack>
        </ScrollArea>
      </Tabs.Panel>

      <Tabs.Panel value="table" style={{ flex: 1, minHeight: 0 }}>
        <Stack gap={4} h="100%">
          <Group px="sm" pt={4} gap="md">
            <Switch size="xs" label="All columns" checked={allColumns} onChange={(e) => setAllColumns(e.currentTarget.checked)} />
            <Text size="xs" c="dimmed">
              Click a row to show the nucleus. Click a header to sort. Hover a header for its definition.
            </Text>
          </Group>
          <ScrollArea flex={1} type="auto">
            <Table stickyHeader striped highlightOnHover fz="xs" ff="monospace" data-testid="measurement-table">
              <Table.Thead>
                <Table.Tr>
                  {shown.map((c) => (
                    <Table.Th key={c} style={{ whiteSpace: 'nowrap' }}>
                      <Tooltip label={cols[c]?.description} multiline w={280} disabled={!cols[c]?.description}>
                        <UnstyledButton
                          fz="xs"
                          fw={700}
                          onClick={() => setSort((s) => ({ key: c, asc: s.key === c ? !s.asc : true }))}
                        >
                          {label(cols[c])}
                          {sort.key === c ? (sort.asc ? ' ▲' : ' ▼') : ''}
                        </UnstyledButton>
                      </Tooltip>
                    </Table.Th>
                  ))}
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {rows.map((r) => {
                  const isSel = r.label === selectedLabel
                  return (
                    <Table.Tr
                      key={r.label as number}
                      ref={isSel ? selectedRowRef : undefined}
                      onClick={() => onSelect(r.label as number)}
                      bg={isSel ? 'var(--mantine-color-cyan-9)' : undefined}
                      style={{ cursor: 'pointer' }}
                    >
                      {shown.map((c) => (
                        <Table.Td key={c} c={SHAPE.has(base(c)) && r.touches_border ? 'dimmed' : undefined}>
                          {c === 'touches_border' && r.touches_border ? (
                            <Badge size="xs" color="yellow" variant="light">
                              border
                            </Badge>
                          ) : (
                            fmt(r[c])
                          )}
                        </Table.Td>
                      ))}
                    </Table.Tr>
                  )
                })}
              </Table.Tbody>
            </Table>
          </ScrollArea>
        </Stack>
      </Tabs.Panel>

      <Tabs.Panel value="charts" style={{ flex: 1, minHeight: 0 }}>
        <ScrollArea h="100%" px="sm">
          <Group gap="md" py={4}>
            <Switch
              size="xs"
              label="Exclude border nuclei from shape features"
              checked={excludeBorder}
              onChange={(e) => setExcludeBorder(e.currentTarget.checked)}
            />
            <Text size="xs" c="dimmed">
              Click a point to select its nucleus.
            </Text>
          </Group>
          <SimpleGrid cols={{ base: 1, lg: 3 }} spacing="sm">
            <Stack gap={2}>
              <Select size="xs" label="Histogram" data={plottable} value={histFeature} onChange={(v) => v && setHistFeature(v)} allowDeselect={false} />
              <Plot
                testId="histogram"
                height={200}
                data={[
                  {
                    type: 'bar',
                    x: h.counts.map((_, i) => (h.edges[i] + h.edges[i + 1]) / 2),
                    y: h.counts,
                    width: h.counts.map((_, i) => h.edges[i + 1] - h.edges[i]),
                    marker: { color: '#22b8cf', line: { color: '#1a1b1e', width: 1 } },
                    hovertemplate: '%{y} nuclei<extra></extra>',
                  },
                  ...(sel && Number.isFinite(sel[pref(histFeature)] as number)
                    ? [
                        {
                          type: 'scatter' as const,
                          mode: 'lines' as const,
                          x: [sel[pref(histFeature)] as number, sel[pref(histFeature)] as number],
                          y: [0, Math.max(...h.counts, 1)],
                          line: { color: '#ffffff', width: 2, dash: 'dot' as const },
                          hoverinfo: 'skip' as const,
                        },
                      ]
                    : []),
                ]}
                layout={{ xaxis: { title: { text: label(cols[pref(histFeature)]) } }, yaxis: { title: { text: 'nuclei' } }, bargap: 0 }}
              />
            </Stack>
            <Stack gap={2}>
              <Group grow gap="xs">
                <Select size="xs" label="Scatter: x" data={plottable} value={xFeature} onChange={(v) => v && setXFeature(v)} allowDeselect={false} />
                <Select size="xs" label="y" data={plottable} value={yFeature} onChange={(v) => v && setYFeature(v)} allowDeselect={false} />
              </Group>
              <Plot
                testId="scatter"
                height={200}
                onPointClick={(cd) => onSelect(cd as number)}
                data={[
                  {
                    type: 'scatter',
                    mode: 'markers',
                    x: values(scatterRows, pref(xFeature)),
                    y: values(scatterRows, pref(yFeature)),
                    customdata: scatterRows.map((r) => r.label) as number[],
                    marker: {
                      size: scatterRows.map((r) => (r.label === selectedLabel ? 12 : 6)),
                      color: scatterRows.map((r) => (r.label === selectedLabel ? '#ffffff' : '#22b8cf')),
                      opacity: 0.85,
                    },
                    hovertemplate: 'nucleus %{customdata}<br>x %{x:.4g}<br>y %{y:.4g}<extra></extra>',
                  },
                ]}
                layout={{
                  xaxis: { title: { text: label(cols[pref(xFeature)]) } },
                  yaxis: { title: { text: label(cols[pref(yFeature)]) } },
                }}
              />
            </Stack>
            <Stack gap={2}>
              <Select size="xs" label="Spatial map, coloured by" data={plottable} value={colourFeature} onChange={(v) => v && setColourFeature(v)} allowDeselect={false} />
              <Plot
                testId="spatial"
                height={200}
                onPointClick={(cd) => onSelect(cd as number)}
                data={[
                  {
                    type: 'scatter',
                    mode: 'markers',
                    x: values(table.rows, 'centroid_x'),
                    y: values(table.rows, 'centroid_y'),
                    customdata: table.rows.map((r) => r.label) as number[],
                    marker: {
                      size: table.rows.map((r) => (r.label === selectedLabel ? 12 : 7)),
                      color: values(table.rows, pref(colourFeature)),
                      colorscale: 'Viridis',
                      showscale: true,
                      colorbar: { thickness: 10, len: 0.9 },
                      line: { color: table.rows.map((r) => (r.label === selectedLabel ? '#fff' : 'rgba(0,0,0,0)')), width: 2 },
                    },
                    hovertemplate: 'nucleus %{customdata}<br>%{marker.color:.4g}<extra></extra>',
                  },
                ]}
                layout={{
                  xaxis: { title: { text: 'x [px]' }, scaleanchor: 'y' },
                  yaxis: { title: { text: 'y [px]' }, autorange: 'reversed' },
                }}
              />
            </Stack>
          </SimpleGrid>
        </ScrollArea>
      </Tabs.Panel>

      <Tabs.Panel value="cellcycle" style={{ flex: 1, minHeight: 0 }}>
        <ScrollArea h="100%" px="sm" py={4}>
          {cellCycle?.id === analysisId && cellCycle.report && <CellCyclePanel report={cellCycle.report} />}
          {cellCycle?.id === analysisId && cellCycle.error && (
            <Text size="xs" c="red">
              {cellCycle.error}
            </Text>
          )}
          {cellCycle?.id !== analysisId && <Text size="xs">Fitting the DNA-content model…</Text>}
        </ScrollArea>
      </Tabs.Panel>
    </Tabs>
  )
}
