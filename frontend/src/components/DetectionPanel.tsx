import {
  Alert,
  Button,
  Divider,
  Group,
  NumberInput,
  SegmentedControl,
  Select,
  Stack,
  Switch,
  Table,
  Text,
  Title,
} from '@mantine/core'
import type { DetectionParamInfo, DetectionParams, DetectionResult, PreprocessParams } from '../api'

interface Props {
  info: DetectionParamInfo
  preprocess: PreprocessParams
  detection: DetectionParams
  onPreprocess: (p: PreprocessParams) => void
  onDetection: (p: DetectionParams) => void
  onRun: () => void
  onReset: () => void
  running: boolean
  result: DetectionResult | null
  error: string | null
  calibrated: boolean
}

function Section({ n, title }: { n: number; title: string }) {
  return (
    <Divider
      labelPosition="left"
      label={
        <Text size="xs" fw={700} tt="uppercase" c="dimmed">
          {n}. {title}
        </Text>
      }
    />
  )
}

export function DetectionPanel(props: Props) {
  const { info, preprocess: pp, detection: dp, result } = props
  const help = (k: string) => info.descriptions[k]
  const setPP = (patch: Partial<PreprocessParams>) => props.onPreprocess({ ...pp, ...patch })
  const setDP = (patch: Partial<DetectionParams>) => props.onDetection({ ...dp, ...patch })
  const num = (v: string | number, fallback: number) => (typeof v === 'number' ? v : fallback)
  const auto = ['otsu', 'li', 'triangle'].includes(dp.threshold_method)

  return (
    <Stack gap="sm" data-testid="detection-panel">
      <Title order={5}>Nucleus detection</Title>
      <Text size="xs" c="dimmed">
        Finds the foreground (nuclear pixels) and one seed per candidate nucleus. Hover a field
        label for an explanation.
      </Text>

      <Section n={1} title="Preprocessing" />
      <Select
        size="xs"
        label="Background correction"
        description={help('background')}
        data={[
          { value: 'none', label: 'None' },
          { value: 'opening', label: 'Subtract morphological opening' },
        ]}
        value={pp.background}
        onChange={(v) => setPP({ background: (v ?? 'none') as PreprocessParams['background'] })}
        allowDeselect={false}
        inputWrapperOrder={['label', 'input', 'description']}
      />
      {pp.background === 'opening' && (
        <NumberInput
          size="xs"
          label="Background radius (px)"
          title={help('background_radius')}
          min={2}
          max={500}
          value={pp.background_radius}
          onChange={(v) => setPP({ background_radius: num(v, pp.background_radius) })}
        />
      )}
      <Group grow align="flex-end">
        <Select
          size="xs"
          label="Noise reduction"
          title={help('denoise')}
          data={[
            { value: 'none', label: 'None' },
            { value: 'gaussian', label: 'Gaussian' },
            { value: 'median', label: 'Median' },
          ]}
          value={pp.denoise}
          onChange={(v) => setPP({ denoise: (v ?? 'none') as PreprocessParams['denoise'] })}
          allowDeselect={false}
        />
        <NumberInput
          size="xs"
          label={pp.denoise === 'median' ? 'Radius (px)' : 'Sigma (px)'}
          title={help('denoise_size')}
          min={0.3}
          max={20}
          step={0.5}
          decimalScale={2}
          disabled={pp.denoise === 'none'}
          value={pp.denoise_size}
          onChange={(v) => setPP({ denoise_size: num(v, pp.denoise_size) })}
        />
      </Group>

      <Section n={2} title="Foreground" />
      <Select
        size="xs"
        label="Threshold method"
        description={help('threshold_method')}
        inputWrapperOrder={['label', 'input', 'description']}
        data={[
          { value: 'otsu', label: 'Otsu (global)' },
          { value: 'li', label: 'Li (global)' },
          { value: 'triangle', label: 'Triangle (global)' },
          { value: 'local', label: 'Local (adaptive)' },
          { value: 'manual', label: 'Manual value' },
        ]}
        value={dp.threshold_method}
        onChange={(v) => setDP({ threshold_method: (v ?? 'otsu') as DetectionParams['threshold_method'] })}
        allowDeselect={false}
      />
      {auto && (
        <NumberInput
          size="xs"
          label="Threshold scale factor"
          title={help('threshold_scale')}
          min={0.1}
          max={5}
          step={0.05}
          decimalScale={2}
          value={dp.threshold_scale}
          onChange={(v) => setDP({ threshold_scale: num(v, dp.threshold_scale) })}
        />
      )}
      {dp.threshold_method === 'manual' && (
        <NumberInput
          size="xs"
          label="Threshold (processed intensity)"
          title={help('threshold_value')}
          value={dp.threshold_value ?? ''}
          onChange={(v) => setDP({ threshold_value: typeof v === 'number' ? v : null })}
        />
      )}
      {dp.threshold_method === 'local' && (
        <Group grow>
          <NumberInput
            size="xs"
            label="Block size (px)"
            title={help('local_block_size')}
            min={3}
            step={2}
            value={dp.local_block_size}
            onChange={(v) => setDP({ local_block_size: num(v, dp.local_block_size) })}
          />
          <NumberInput
            size="xs"
            label="Offset"
            title={help('local_offset')}
            value={dp.local_offset}
            onChange={(v) => setDP({ local_offset: num(v, dp.local_offset) })}
          />
        </Group>
      )}
      <Group grow>
        <NumberInput
          size="xs"
          label="Min. area (px)"
          title={help('min_area')}
          min={1}
          value={dp.min_area}
          onChange={(v) => setDP({ min_area: num(v, dp.min_area) })}
        />
        <NumberInput
          size="xs"
          label="Opening radius (px)"
          title={help('opening_radius')}
          min={0}
          max={20}
          value={dp.opening_radius}
          onChange={(v) => setDP({ opening_radius: num(v, dp.opening_radius) })}
        />
      </Group>
      <Switch
        size="xs"
        label="Fill holes"
        title={help('fill_holes')}
        checked={dp.fill_holes}
        onChange={(e) => setDP({ fill_holes: e.currentTarget.checked })}
      />

      <Section n={3} title="Seeds" />
      <SegmentedControl
        size="xs"
        value={dp.seed_source}
        onChange={(v) => setDP({ seed_source: v as DetectionParams['seed_source'] })}
        data={[
          { value: 'distance', label: 'Distance transform' },
          { value: 'intensity', label: 'Intensity' },
        ]}
      />
      <Group grow>
        <NumberInput
          size="xs"
          label="Min. seed distance (px)"
          title={help('min_seed_distance')}
          min={1}
          max={200}
          value={dp.min_seed_distance}
          onChange={(v) => setDP({ min_seed_distance: num(v, dp.min_seed_distance) })}
        />
        <NumberInput
          size="xs"
          label="Smoothing σ (px)"
          title={help('seed_smoothing')}
          min={0}
          max={10}
          step={0.5}
          decimalScale={2}
          value={dp.seed_smoothing}
          onChange={(v) => setDP({ seed_smoothing: num(v, dp.seed_smoothing) })}
        />
      </Group>

      <Group grow mt="xs">
        <Button onClick={props.onRun} loading={props.running} data-testid="run-detection">
          Run detection
        </Button>
        <Button variant="default" onClick={props.onReset}>
          Reset defaults
        </Button>
      </Group>

      {props.error && (
        <Alert color="red" p="xs" data-testid="detection-error">
          <Text size="xs">{props.error}</Text>
        </Alert>
      )}

      {result && (
        <Stack gap={6} data-testid="detection-results">
          <Divider />
          <Title order={6}>Result</Title>
          <Table withRowBorders={false} verticalSpacing={2} fz="sm">
            <Table.Tbody>
              <Table.Tr>
                <Table.Td c="dimmed">Candidate nuclei (seeds)</Table.Td>
                <Table.Td fw={700} data-testid="n-seeds">
                  {result.results.n_seeds}
                </Table.Td>
              </Table.Tr>
              <Table.Tr>
                <Table.Td c="dimmed">Foreground objects</Table.Td>
                <Table.Td>{result.results.n_components}</Table.Td>
              </Table.Tr>
              <Table.Tr>
                <Table.Td c="dimmed">Threshold</Table.Td>
                <Table.Td>
                  {result.results.threshold === null ? 'local (varies)' : result.results.threshold.toFixed(1)}
                </Table.Td>
              </Table.Tr>
              <Table.Tr>
                <Table.Td c="dimmed">Foreground area</Table.Td>
                <Table.Td>{(result.results.foreground_fraction * 100).toFixed(1)}%</Table.Td>
              </Table.Tr>
            </Table.Tbody>
          </Table>
          {result.results.warnings.map((w) => (
            <Alert key={w} color="yellow" variant="light" p="xs">
              <Text size="xs">{w}</Text>
            </Alert>
          ))}
          <Text size="xs" c="dimmed">
            This is detection only: seeds mark candidate nuclei, but touching nuclei are not yet
            divided into separate regions (segmentation, Phase 3). Counts are candidates, not
            validated nucleus numbers.
            {!props.calibrated && ' Distances and areas are in pixels.'}
          </Text>
        </Stack>
      )}
    </Stack>
  )
}
