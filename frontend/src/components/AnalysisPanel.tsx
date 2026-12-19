import {
  Button,
  Group,
  NumberInput,
  SegmentedControl,
  Select,
  Stack,
  Switch,
  Text,
  UnstyledButton,
} from '@mantine/core'
import { useEffect, useState } from 'react'
import type {
  ClassicalParams,
  DetectionParams,
  GenericParams,
  Job,
  MethodInfo,
  MethodParams,
  PreprocessParams,
  SegmentationParams,
} from '../api'
import { DEFAULT_METHODS, isClassical } from '../api'
import { methodTitle } from '../methods'

const order = (name: string) => {
  const i = DEFAULT_METHODS.indexOf(name)
  return i < 0 ? 99 : i
}

interface Props {
  methods: MethodInfo[]
  onMethodChange: (name: string) => void
  method: MethodInfo
  params: MethodParams
  onChange: (p: MethodParams) => void
  onReset: () => void
}

function RunStatus({ job, method, onCancel }: { job: Job | null; method: MethodInfo; onCancel: () => void }) {
  const [secs, setSecs] = useState(0)
  useEffect(() => {
    const t = setInterval(() => setSecs((x) => x + 1), 1000)
    return () => clearInterval(t)
  }, [])
  return (
    <Group gap="xs" wrap="nowrap" align="flex-start">
      <Text size="xs" c="dimmed" data-testid="run-status" flex={1}>
        {job?.cancel_requested
          ? 'Stopping after the current step…'
          : job?.status === 'queued'
            ? 'Waiting for the previous job…'
            : `Running ${method.title}…`}{' '}
        {secs} s
        {method.name === 'cellpose' && secs > 3 && ' (the first run loads the model, about a minute; after that about 10–15 s per image on a CPU)'}
        {method.name === 'stardist' && secs > 5 && ' (the first run loads the model)'}
      </Text>
      <Button size="compact-xs" variant="default" onClick={onCancel} disabled={!job || job.cancel_requested} data-testid="cancel-run">
        Cancel
      </Button>
    </Group>
  )
}

function Section({ n, title }: { n: number; title: string }) {
  return (
    <Group gap={8} mt="sm" wrap="nowrap">
      <Text size="xs" fw={600} c="dimmed" w={14} ta="center" style={{ border: '1px solid var(--bi-sep)', borderRadius: 4 }}>
        {n}
      </Text>
      <Text size="sm" fw={600}>
        {title}
      </Text>
    </Group>
  )
}

function ClassicalControls({
  method,
  params,
  onChange,
}: {
  method: MethodInfo
  params: ClassicalParams
  onChange: (p: ClassicalParams) => void
}) {
  const { preprocess: pp, detection: dp, segmentation: sp } = params
  const help = (k: string) => method.descriptions[k]
  const setPP = (patch: Partial<PreprocessParams>) =>
    onChange({ ...params, preprocess: { ...pp, ...patch } })
  const setDP = (patch: Partial<DetectionParams>) =>
    onChange({ ...params, detection: { ...dp, ...patch } })
  const setSP = (patch: Partial<SegmentationParams>) =>
    onChange({ ...params, segmentation: { ...sp, ...patch } })
  const num = (v: string | number, fallback: number) => (typeof v === 'number' ? v : fallback)
  const auto = ['otsu', 'li', 'triangle'].includes(dp.threshold_method)

  return (
    <>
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

      <Section n={4} title="Segmentation (watershed)" />
      <SegmentedControl
        size="xs"
        value={sp.landscape}
        onChange={(v) => setSP({ landscape: v as SegmentationParams['landscape'] })}
        data={[
          { value: 'distance', label: 'Split by shape' },
          { value: 'intensity', label: 'Split by intensity' },
        ]}
        title={help('landscape')}
      />
      <Group grow>
        <NumberInput
          size="xs"
          label="Compactness"
          title={help('compactness')}
          min={0}
          max={100}
          step={0.01}
          decimalScale={3}
          value={sp.compactness}
          onChange={(v) => setSP({ compactness: num(v, sp.compactness) })}
        />
        <NumberInput
          size="xs"
          label="Intensity smoothing σ"
          title={help('intensity_smoothing')}
          min={0}
          max={10}
          step={0.5}
          disabled={sp.landscape !== 'intensity'}
          value={sp.intensity_smoothing}
          onChange={(v) => setSP({ intensity_smoothing: num(v, sp.intensity_smoothing) })}
        />
      </Group>

    </>
  )
}

/** Controls for a deep-learning method: one input per parameter in its schema. */
function GenericControls({
  method,
  params,
  onChange,
}: {
  method: MethodInfo
  params: GenericParams
  onChange: (p: GenericParams) => void
}) {
  const nullable = (k: string) => method.defaults[k as keyof typeof method.defaults] === null
  return (
    <>
      {Object.entries(params).map(([k, v]) =>
        typeof v === 'string' ? (
          <Text key={k} size="xs" title={method.descriptions[k]}>
            Model: <b>{v}</b> (pretrained, used as published)
          </Text>
        ) : (
          <NumberInput
            key={k}
            size="xs"
            label={k.charAt(0).toUpperCase() + k.slice(1).replace(/_/g, ' ')}
            description={method.descriptions[k]}
            placeholder={nullable(k) ? "model's own value" : undefined}
            step={0.05}
            decimalScale={3}
            value={v ?? ''}
            onChange={(x) => onChange({ ...params, [k]: typeof x === 'number' ? x : nullable(k) ? null : v })}
          />
        ),
      )}
      <Text size="xs" c="dimmed">
        This network was not trained or tuned on your images. On BBBC039 (U2OS, Hoechst) it was
        validated against expert annotations (see VALIDATION.md); check its outlines on your data.
      </Text>
    </>
  )
}

// One line each, so the choice can be made without reading the full descriptions.
const TAGLINES: Record<string, string> = {
  cellpose: 'Most accurate in our tests. About 10–15 s per image without a GPU.',
  stardist: 'Nearly as accurate on typical nuclei, and much faster.',
  'classical-watershed': 'Fully explainable, step by step. Best on well-separated nuclei.',
}

export function AnalysisPanel(props: Props) {
  const { method, params } = props
  return (
    <Stack gap="sm" data-testid="detection-panel">
      <Stack gap={6} role="radiogroup" aria-label="Method" data-testid="method-select">
        <Text size="xs" fw={600} c="dimmed">
          Method
        </Text>
        {[...props.methods]
          .sort((a, b) => order(a.name) - order(b.name))
          .map((m) => {
          const on = m.name === method.name
          return (
            <UnstyledButton
              key={m.name}
              role="radio"
              aria-checked={on}
              disabled={!m.available}
              onClick={() => props.onMethodChange(m.name)}
              data-testid={`method-${m.name}`}
              className="bi-card"
              style={{
                borderColor: on ? 'var(--bi-accent)' : undefined,
                background: on ? 'var(--bi-selected)' : undefined,
                opacity: m.available ? 1 : 0.5,
                padding: '9px 11px',
              }}
            >
              <Text size="sm" fw={600}>
                {methodTitle(m)}
                {!m.available && (
                  <Text span size="xs" c="dimmed" fw={400}>
                    {' '}
                    not installed
                  </Text>
                )}
              </Text>
              <Text size="xs" c="dimmed" mt={2}>
                {TAGLINES[m.name] ?? m.description}
              </Text>
            </UnstyledButton>
          )
        })}
      </Stack>
      <details>
        <summary style={{ fontSize: 12, color: 'var(--bi-text-2)', cursor: 'pointer' }}>About {methodTitle(method)}</summary>
        <Text size="xs" c="dimmed" mt={4}>
          {method.description}
        </Text>
      </details>
      {isClassical(method.name) ? (
        <ClassicalControls method={method} params={params as ClassicalParams} onChange={props.onChange} />
      ) : (
        <GenericControls method={method} params={params as GenericParams} onChange={props.onChange} />
      )}
      <Group justify="flex-end">
        <Button size="compact-xs" variant="subtle" color="gray" onClick={props.onReset} data-testid="reset-defaults">
          Reset to defaults
        </Button>
      </Group>
    </Stack>
  )
}

/** Progress line shown while an analysis runs, with a way to stop it. */
export { RunStatus }
