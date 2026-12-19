import { Alert, Anchor, Button, Group, Modal, Progress, Stack, Table, Text } from '@mantine/core'
import { useState } from 'react'
import { BatchCompare } from './BatchCompare'
import { CellCyclePanel } from './CellCyclePanel'
import {
  type CellCycleReport,
  type ImageRecord,
  type Job,
  type JobSummaryRow,
  type MethodInfo,
  type MethodParams,
  cancelJob,
  createJob,
  getJobCellCycle,
  getJobSummary,
  jobExportUrl,
  waitForJob,
} from '../api'

interface Props {
  images: ImageRecord[]
  method: MethodInfo | null
  params: MethodParams | null
  channel: number
  onOpen: (imageId: string, analysisId: string) => void
}

const fmt = (v: string | number | null | undefined, digits = 3) =>
  v === null || v === undefined || v === '' ? '–' : typeof v === 'number' ? Number(v.toPrecision(digits)).toString() : v

/**
 * Batch processing: run the current method and parameters on every loaded image, one
 * after another in the background, then show one row per image and offer a combined
 * export. Same settings for every image, so the results are comparable.
 */
export function BatchPanel({ images, method, params, channel, onOpen }: Props) {
  const [job, setJob] = useState<Job | null>(null)
  const [rows, setRows] = useState<JobSummaryRow[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [comparing, setComparing] = useState(false)
  const [cellCycle, setCellCycle] = useState<CellCycleReport | 'loading' | null>(null)
  const openCellCycle = async () => {
    if (!job) return
    setCellCycle('loading')
    try {
      setCellCycle(await getJobCellCycle(job.id))
    } catch (e) {
      setCellCycle(null)
      setError((e as Error).message)
    }
  }
  const running = job !== null && (job.status === 'queued' || job.status === 'running')

  const run = async () => {
    if (!method || !params) return
    setError(null)
    setRows(null)
    try {
      const created = await createJob(
        images.map((i) => i.id),
        { channel, z: 0, t: 0 },
        method.name,
        params,
      )
      setJob(created)
      const done = await waitForJob(created.id, setJob, 600)
      setRows(await getJobSummary(done.id))
    } catch (e) {
      setError((e as Error).message)
    }
  }

  if (images.length < 2 && !job) return null
  // µm² only if every analysed image is calibrated; never mix units in one column
  const done = rows?.filter((r) => r.status === 'done') ?? []
  const areaKey = done.length > 0 && done.every((r) => r.median_area_um2 != null) ? 'median_area_um2' : 'median_area'

  return (
    <Stack gap={6} data-testid="batch-panel">
      <Text size="sm" fw={600}>
        Batch
      </Text>
      <Text size="xs" c="dimmed">
        Analyse all {images.length} images with the current method ({method?.title ?? '…'}) and settings,
        channel {channel + 1}.
      </Text>
      <Button size="xs" variant="light" onClick={run} loading={running} disabled={!method} data-testid="run-batch">
        Analyse all images
      </Button>
      {running && job && (
        <Button
          size="compact-xs"
          variant="default"
          disabled={job.cancel_requested}
          onClick={() => void cancelJob(job.id)}
          data-testid="cancel-batch"
        >
          {job.cancel_requested ? 'Stopping after the current image…' : 'Cancel batch'}
        </Button>
      )}
      {job && (
        <>
          <Progress value={(100 * job.done) / job.total} size="sm" animated={running} />
          <Text size="xs" c="dimmed" data-testid="batch-progress">
            {job.done} / {job.total} done{job.current ? ` · ${job.current}` : ''}
            {job.status === 'cancelled' ? ' · cancelled' : ''}
            {job.status === 'done' && job.items.some((i) => i.status === 'failed')
              ? ` · ${job.items.filter((i) => i.status === 'failed').length} failed`
              : ''}
          </Text>
        </>
      )}
      {error && (
        <Alert color="red" p="xs">
          <Text size="xs">{error}</Text>
        </Alert>
      )}
      {job && rows && (
        <>
          <Table fz="xs" verticalSpacing={2} horizontalSpacing={4} data-testid="batch-table">
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Image</Table.Th>
                <Table.Th ta="right">Nuclei</Table.Th>
                <Table.Th ta="right">Median area</Table.Th>
                <Table.Th ta="right" title="Nuclei with a QC flag (small, large, irregular, border, saturated)">
                  Flagged
                </Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {rows.map((r, k) => {
                const item = job.items[k]
                return (
                  <Table.Tr key={item.image_id}>
                    <Table.Td maw={90} style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {item.analysis_id ? (
                        <Anchor component="button" size="xs" onClick={() => onOpen(item.image_id, item.analysis_id!)} title={item.filename}>
                          {item.filename}
                        </Anchor>
                      ) : (
                        <Text size="xs" c="red" title={item.error ?? ''}>
                          {item.filename}
                        </Text>
                      )}
                    </Table.Td>
                    <Table.Td ta="right">{fmt(r.n_nuclei)}</Table.Td>
                    <Table.Td ta="right">{fmt(r[areaKey])}</Table.Td>
                    <Table.Td ta="right">{fmt(r.n_flagged)}</Table.Td>
                  </Table.Tr>
                )
              })}
            </Table.Tbody>
          </Table>
          <Text size="xs" c="dimmed">
            Area in {areaKey.endsWith('um2') ? 'µm²' : 'px'}. Click an image to inspect it.
          </Text>
          <Group gap="xs">
            <Button size="compact-xs" variant="default" component="a" href={jobExportUrl(job.id, 'csv')} data-testid="batch-csv">
              All nuclei (CSV)
            </Button>
            <Button size="compact-xs" variant="default" component="a" href={jobExportUrl(job.id, 'zip')}>
              Batch export (.zip)
            </Button>
            <Button size="compact-xs" variant="light" onClick={() => setComparing(true)} disabled={done.length === 0} data-testid="open-compare">
              Compare images
            </Button>
          </Group>
          <Button size="compact-xs" variant="light" onClick={() => void openCellCycle()} disabled={done.length === 0} loading={cellCycle === 'loading'} data-testid="open-cell-cycle">
            Cell cycle (all images)
          </Button>
          <BatchCompare jobId={job.id} opened={comparing} onClose={() => setComparing(false)} onOpen={onOpen} />
          <Modal opened={cellCycle !== null && cellCycle !== 'loading'} onClose={() => setCellCycle(null)} title="Cell cycle, all images pooled" size="xl">
            {cellCycle && cellCycle !== 'loading' && <CellCyclePanel report={cellCycle} />}
          </Modal>
        </>
      )}
    </Stack>
  )
}
