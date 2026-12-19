import {
  ActionIcon,
  Badge,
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
import type { CellCycleReport, MeasurementColumn, MeasurementRow, MeasurementTable } from '../api'
import { getCellCycle } from '../api'
import { CellCyclePanel } from './CellCyclePanel'
import { histogram } from '../stats'
import { Plot } from './Plot'

interface Props {
  analysisId: string
  table: MeasurementTable
  calibrated: boolean
  selectedLabel: number | null
  onSelect: (label: number) => void
  open: boolean
  onToggle: () => void
}

function Chevron({ up }: { up: boolean }) {
  return (
    <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden style={{ transform: up ? 'rotate(180deg)' : undefined }}>
      <path d="M3 5l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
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

// Readable names for the measurement columns; the CSV keeps the short machine names.
const NAMES: Record<string, string> = {
  label: 'Nucleus',
  area: 'Area',
  perimeter: 'Perimeter',
  equivalent_diameter: 'Equivalent diameter',
  major_axis_length: 'Major axis',
  minor_axis_length: 'Minor axis',
  feret_diameter_max: 'Max. Feret diameter',
  aspect_ratio: 'Aspect ratio',
  orientation_deg: 'Orientation',
  intensity_mean: 'Mean intensity',
  intensity_median: 'Median intensity',
  intensity_min: 'Min. intensity',
  intensity_max: 'Max. intensity',
  intensity_sd: 'Intensity SD',
  intensity_integrated: 'Integrated intensity',
  intensity_integrated_bgsub: 'Integrated intensity, background subtracted',
  intensity_integrated_localbg: 'Integrated intensity, local background',
  background_local: 'Local background',
  nearest_neighbour_distance: 'Nearest neighbour',
  touches_border: 'At edge',
  centroid_x: 'Centre x',
  centroid_y: 'Centre y',
  qc_flags: 'Review flags',
}

function nice(name: string): string {
  const b = base(name)
  const n = NAMES[b] ?? b.charAt(0).toUpperCase() + b.slice(1).replace(/_/g, ' ')
  return n
}

function label(col: MeasurementColumn | undefined): string {
  if (!col) return ''
  const unit = col.unit && col.unit !== '1' && !col.unit.includes('intensity') ? ` (${col.unit})` : ''
  return `${nice(col.name)}${unit}`
}

export function ResultsPanel({ analysisId, table, calibrated, selectedLabel, onSelect, open, onToggle }: Props) {
  const [tab, setTab] = useState<string | null>('table')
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
  return (
    <Tabs
      value={tab}
      onChange={(v) => {
        setTab(v)
        if (!open) onToggle()
      }}
      h="100%"
      variant="pills"
      color="gray"
      radius="md"
      style={{ display: 'flex', flexDirection: 'column' }}
      data-testid="results-panel"
    >
      <Group justify="space-between" px="sm" py={6} wrap="nowrap" style={{ borderBottom: open ? '1px solid var(--bi-sep)' : undefined }}>
        <Tabs.List style={{ flexWrap: 'nowrap' }}>
          <Tabs.Tab value="table" size="xs">
            Measurements ({table.rows.length})
          </Tabs.Tab>
          <Tabs.Tab value="charts">Charts</Tabs.Tab>
          <Tabs.Tab value="cellcycle" data-testid="tab-cellcycle">
            Cell cycle
          </Tabs.Tab>
        </Tabs.List>
        <Tooltip label={open ? 'Hide data' : 'Show data'}>
          <ActionIcon variant="subtle" color="gray" onClick={onToggle} aria-label={open ? 'Hide data' : 'Show data'} className="bi-hide-phone" data-testid="drawer-toggle">
            <Chevron up={!open} />
          </ActionIcon>
        </Tooltip>
      </Group>

      <Tabs.Panel value="table" style={{ flex: 1, minHeight: 0 }}>
        <Stack gap={4} h="100%">
          <Group px="sm" pt={4} gap="md">
            <Switch size="xs" label="All columns" checked={allColumns} onChange={(e) => setAllColumns(e.currentTarget.checked)} />
            <Text size="xs" c="dimmed">
              Click a row to find the nucleus, or a column name to sort. Greyed values belong to nuclei at the edge.
            </Text>
          </Group>
          <ScrollArea flex={1} type="auto">
            <Table stickyHeader highlightOnHover fz="xs" verticalSpacing={5} data-testid="measurement-table">
              <Table.Thead>
                <Table.Tr>
                  {shown.map((c) => (
                    <Table.Th key={c} style={{ whiteSpace: 'nowrap', textAlign: c === 'label' || c === 'touches_border' ? 'left' : 'right', background: 'var(--bi-window)' }}>
                      <Tooltip label={`${cols[c]?.description ?? ''} CSV column: ${c}.`} multiline w={280}>
                        <UnstyledButton
                          fz="xs"
                          fw={600}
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
                      bg={isSel ? 'var(--bi-selected)' : undefined}
                      style={{ cursor: 'pointer' }}
                    >
                      {shown.map((c) => (
                        <Table.Td
                          key={c}
                          c={SHAPE.has(base(c)) && r.touches_border ? 'dimmed' : undefined}
                          style={{ textAlign: c === 'label' || c === 'touches_border' ? 'left' : 'right' }}
                        >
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
                    marker: { color: '#5b8cff', line: { color: 'rgba(0,0,0,0)', width: 1 } },
                    hovertemplate: '%{y} nuclei<extra></extra>',
                  },
                  ...(sel && Number.isFinite(sel[pref(histFeature)] as number)
                    ? [
                        {
                          type: 'scatter' as const,
                          mode: 'lines' as const,
                          x: [sel[pref(histFeature)] as number, sel[pref(histFeature)] as number],
                          y: [0, Math.max(...h.counts, 1)],
                          line: { color: '#8e8e93', width: 2, dash: 'dot' as const },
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
                      color: scatterRows.map((r) => (r.label === selectedLabel ? '#ff9f0a' : '#5b8cff')),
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
                      line: { color: table.rows.map((r) => (r.label === selectedLabel ? '#ff9f0a' : 'rgba(0,0,0,0)')), width: 2 },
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
