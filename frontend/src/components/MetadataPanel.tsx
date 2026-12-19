import { Alert, Button, Group, NumberInput, Stack, Table, Text, Title } from '@mantine/core'
import { useState } from 'react'
import type { ImageRecord } from '../api'

const SOURCE_LABEL: Record<string, string> = {
  ome: 'OME-XML metadata',
  imagej: 'ImageJ metadata',
  user: 'entered by user',
  none: 'none',
}

function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`
  if (n < 1024 ** 2) return `${(n / 1024).toFixed(1)} KB`
  return `${(n / 1024 ** 2).toFixed(1)} MB`
}

/**
 * Lets the user enter an isotropic pixel size when the file has none (or a wrong one).
 * The file's own value is kept; every analysis records which calibration it used.
 */
function CalibrationEditor({
  record,
  onSet,
}: {
  record: ImageRecord
  onSet: (pixelSizeUm: number | null) => void
}) {
  const cal = record.metadata.calibration
  const [value, setValue] = useState<number | string>(cal.source === 'user' ? cal.pixel_size_x! : '')
  return (
    <Stack gap={4}>
      <Title order={6}>Set pixel size</Title>
      <Text size="xs" c="dimmed">
        Enter the size of one pixel in µm (from the microscope: camera pixel size ÷ total magnification,
        or a stage-micrometer measurement). Areas then appear in µm² and density in nuclei/mm². Only use a
        value you know; a wrong calibration makes every physical measurement wrong.
      </Text>
      <Group gap="xs" align="end">
        <NumberInput
          size="xs"
          w={130}
          label="Pixel size (µm)"
          min={0.001}
          max={100}
          step={0.01}
          decimalScale={4}
          value={value}
          onChange={setValue}
          data-testid="calibration-input"
        />
        <Button
          size="xs"
          disabled={typeof value !== 'number'}
          onClick={() => typeof value === 'number' && onSet(value)}
          data-testid="calibration-set"
        >
          Set
        </Button>
        {cal.source === 'user' && (
          <Button size="xs" variant="default" onClick={() => onSet(null)}>
            Use file value
          </Button>
        )}
      </Group>
      {cal.source === 'user' && record.metadata.calibration_from_file?.is_calibrated && (
        <Text size="xs" c="yellow.4">
          The file itself says {record.metadata.calibration_from_file.pixel_size_x!.toPrecision(4)} µm.
        </Text>
      )}
    </Stack>
  )
}

export function MetadataPanel({
  record,
  onSetCalibration,
}: {
  record: ImageRecord
  onSetCalibration: (pixelSizeUm: number | null) => void
}) {
  const m = record.metadata
  const cal = m.calibration
  const rows: [string, React.ReactNode][] = [
    ['File', m.filename],
    ['Format', m.format],
    ['Dimensions', `${m.width} × ${m.height} px`],
    ['Channels', m.size_c],
    ['Z planes', m.size_z],
    ['Time points', m.size_t],
    ['Pixel type', `${m.dtype} (${m.bit_depth}-bit)`],
    ['Value range', `${m.value_min} – ${m.value_max}`],
    [
      'Pixel size',
      cal.is_calibrated ? (
        `${cal.pixel_size_x!.toPrecision(4)} × ${cal.pixel_size_y!.toPrecision(4)} µm`
      ) : (
        <Text key="uncal" span size="sm" c="yellow.4">
          not calibrated (pixel units)
        </Text>
      ),
    ],
    ['Calibration source', SOURCE_LABEL[cal.source]],
    ['File size', formatBytes(record.size_bytes)],
    ['SHA-256', <Text key="sha" span ff="monospace" size="xs">{record.sha256.slice(0, 16)}…</Text>],
  ]

  return (
    <Stack gap="sm" data-testid="metadata-panel">
      <Title order={5}>Image metadata</Title>
      <Table withRowBorders={false} verticalSpacing={3} fz="sm">
        <Table.Tbody>
          {rows.map(([k, v]) => (
            <Table.Tr key={k}>
              <Table.Td c="dimmed" w={150} style={{ whiteSpace: "nowrap" }}>
                {k}
              </Table.Td>
              <Table.Td>{v}</Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
      {m.warnings.length > 0 && (
        <Stack gap={6}>
          <Title order={6}>Notes on this file</Title>
          {m.warnings.map((w) => (
            <Alert key={w} color="yellow" variant="light" p="xs">
              <Text size="xs">{w}</Text>
            </Alert>
          ))}
        </Stack>
      )}
      <CalibrationEditor key={`${record.id}-${cal.source}`} record={record} onSet={onSetCalibration} />
      <Text size="xs" c="dimmed">
        The viewer shows a contrast-stretched 8-bit rendering. Measurements will always use the
        original {m.bit_depth}-bit values.
      </Text>
    </Stack>
  )
}
