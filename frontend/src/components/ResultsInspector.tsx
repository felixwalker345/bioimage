import { Button, Group, SimpleGrid, Stack, Text, Tooltip } from '@mantine/core'
import type { Calibration, NucleusInfo, PastAnalysis, SegmentationResult } from '../api'
import { isClassical } from '../api'

interface Props {
  result: SegmentationResult
  calibration: Calibration
  nucleus: NucleusInfo | null
  history: PastAnalysis[]
  stale: boolean
  methodTitle: string
  /** Nuclei with a review flag other than touching the edge (edge nuclei are counted separately). */
  reviewCount: number | null
  onOpenAnalysis: (id: string) => void
}

function fmt(v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '–'
  if (Number.isInteger(v)) return v.toLocaleString()
  const a = Math.abs(v)
  return a >= 1e5 || (a > 0 && a < 1e-3) ? v.toExponential(2) : Number(v.toPrecision(3)).toLocaleString()
}

// Which population statistics to show, in reading order.
const STATS: [string, string][] = [
  ['area', 'Area'],
  ['equivalent_diameter', 'Equivalent diameter'],
  ['perimeter', 'Perimeter'],
  ['circularity', 'Circularity'],
  ['eccentricity', 'Eccentricity'],
  ['solidity', 'Solidity'],
  ['aspect_ratio', 'Aspect ratio'],
  ['intensity_mean', 'Mean intensity'],
  ['intensity_integrated_bgsub', 'Integrated intensity'],
  ['nearest_neighbour_distance', 'Nearest-neighbour distance'],
]

/** The inspector's Results pane: what was found, what needs a second look, and the population numbers. */
export function ResultsInspector({ result, calibration: cal, nucleus, history, stale, methodTitle, reviewCount, onOpenAnalysis }: Props) {
  const r = result.results
  const summary = r.summary
  // Only isotropic calibrations are converted (same rule as the measurement table).
  const px = summary.pixel_size_um ?? null

  const stat = (name: string, title: string) => {
    const s = summary.features[name]
    if (!s) return null
    // Report physical units when the image is calibrated.
    const area = s.unit === 'px²' || s.unit === 'px^2'
    const length = s.unit === 'px'
    const k = px && area ? px * px : px && length ? px : 1
    // Raw intensities have no physical unit, so none is shown.
    const unit = px && area ? 'µm²' : px && length ? 'µm' : s.unit === '1' || s.unit.includes('intensity') ? '' : s.unit
    return (
      <div className="bi-stat-row" key={name}>
        <div>
          {title}
          <small>
            median {fmt(s.median * k)}, IQR {fmt(s.q25 * k)}–{fmt(s.q75 * k)}, n = {s.n}
          </small>
        </div>
        <em>
          {fmt(s.mean * k)} {unit}
          <small>± {s.sd === null ? '–' : fmt(s.sd * k)}</small>
        </em>
      </div>
    )
  }

  return (
    <Stack gap="md" data-testid="analysis-results">
      {stale && (
        <Text size="xs" className="bi-note" data-testid="results-stale">
          Settings have changed since this analysis. Analyse again to update the results.
        </Text>
      )}

      <SimpleGrid cols={3} spacing="xs">
        <div className="bi-metric">
          <b data-testid="n-objects">{r.n_objects}</b>
          <span>nuclei</span>
        </div>
        <Tooltip multiline w={240} label="Unusually small, large or irregular nuclei, or ones with saturated pixels. Choose Flagged in View to see them.">
          <div className="bi-metric">
            <b data-testid="n-flagged" style={{ color: reviewCount ? 'var(--bi-warn)' : undefined }}>
              {reviewCount ?? '–'}
            </b>
            <span>to review</span>
          </div>
        </Tooltip>
        <div className="bi-metric">
          <b>{r.border_labels.length}</b>
          <span>at the edge</span>
        </div>
      </SimpleGrid>
      <Text size="xs" c="dimmed" data-testid="result-method">
        Found with {methodTitle}
        {isClassical(result.params.method) &&
          `, threshold ${r.threshold === null ? 'local' : r.threshold.toFixed(1)}`}
        . Nuclei at the edge are cut off, so they are left out of shape statistics.
      </Text>

      {r.warnings
        .filter((w) => !/touch the image border/.test(w))
        .map((w) => (
          <Text key={w} size="xs" className="bi-note">
            {w}
          </Text>
        ))}

      <div className="bi-card" data-testid={nucleus && nucleus.label > 0 ? 'nucleus-info' : undefined}>
        {nucleus && nucleus.label > 0 ? (
          <>
            <Text size="sm" fw={600}>
              Nucleus {nucleus.label}
            </Text>
            <Text size="xs" mt={4}>
              Area {fmt(nucleus.area_px)} px²
              {cal.is_calibrated && ` (${fmt(nucleus.area_px! * cal.pixel_size_x! * cal.pixel_size_y!)} µm²)`}
            </Text>
            <Text size="xs" c="dimmed">
              Centre at x {nucleus.centroid![1].toFixed(0)}, y {nucleus.centroid![0].toFixed(0)} px
            </Text>
            {nucleus.touches_border && (
              <Text size="xs" c="var(--bi-warn)" mt={4}>
                Touches the image edge, so its shape is incomplete.
              </Text>
            )}
          </>
        ) : (
          <Text size="xs" c="dimmed">
            Click a nucleus in the image, the table or a chart to see it here.
          </Text>
        )}
      </div>

      <div>
        <Group justify="space-between" mb={2}>
          <Text size="sm" fw={600}>
            Population
          </Text>
          <Text size="xs" c="dimmed">
            mean ± SD
          </Text>
        </Group>
        {STATS.map(([k, t]) => stat(k, t))}
        <div className="bi-stat-row">
          <div>
            Density
            <small>
              {summary.clark_evans_R !== undefined && (
                <Tooltip
                  multiline
                  w={280}
                  label="Clark–Evans R compares the mean nearest-neighbour distance with random positions: below 1 clustered, about 1 random, above 1 evenly spaced. Not corrected for edge effects."
                >
                  <span style={{ cursor: 'help', textDecoration: 'underline dotted' }}>
                    Clark–Evans R {summary.clark_evans_R.toFixed(2)}
                  </span>
                </Tooltip>
              )}
            </small>
          </div>
          <em>
            {summary.density_per_mm2 !== undefined ? (
              `${fmt(summary.density_per_mm2)} per mm²`
            ) : (
              <span style={{ color: 'var(--bi-warn)', fontSize: 12 }}>needs pixel size</span>
            )}
          </em>
        </div>
      </div>
      {summary.count_saturated > 0 && (
        <Text size="xs" className="bi-note">
          {summary.count_saturated} nuclei contain saturated pixels, so their intensities are underestimates.
        </Text>
      )}
      <Text size="xs" c="dimmed">
        These numbers describe this segmentation of this image. They have not been checked against ground truth
        here, so look at the outlines before relying on them.
      </Text>

      {history.length > 1 && (
        <div data-testid="history">
          <Text size="sm" fw={600} mb={4}>
            Previous analyses of this image
          </Text>
          {history.slice(0, 8).map((h) => {
            const current = result.id === h.id
            return (
              <Group key={h.id} gap="xs" justify="space-between" wrap="nowrap" py={3}>
                <Text size="xs" c={current ? 'var(--bi-accent)' : undefined} truncate>
                  {new Date(h.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}, {h.method},{' '}
                  {h.n_objects} nuclei
                </Text>
                <Button size="compact-xs" variant="subtle" disabled={current} onClick={() => onOpenAnalysis(h.id)}>
                  {current ? 'Showing' : 'Show'}
                </Button>
              </Group>
            )
          })}
        </div>
      )}
    </Stack>
  )
}
