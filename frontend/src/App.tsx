import {
  ActionIcon,
  Alert,
  AppShell,
  Badge,
  Button,
  Center,
  FileButton,
  Group,
  NavLink,
  ScrollArea,
  SegmentedControl,
  Select,
  Slider,
  Stack,
  Switch,
  Tabs,
  Text,
  Title,
} from '@mantine/core'
import { useCallback, useEffect, useState } from 'react'
import {
  type ClassicalParams,
  type ContrastMode,
  type ImageRecord,
  type MeasurementTable,
  DEFAULT_METHODS,
  type MethodInfo,
  type MethodParams,
  type NucleusInfo,
  type PlaneSelection,
  type SegmentationResult,
  type Job,
  type PastAnalysis,
  cancelJob,
  createJob,
  deleteImage,
  displayUrl,
  getAnalysis,
  listAnalyses,
  setCalibration,
  waitForJob,
  getMeasurements,
  getMethods,
  layerUrl,
  listImages,
  nucleusAt,
  nucleusByLabel,
  uploadImage,
} from './api'
import { AnalysisPanel } from './components/AnalysisPanel'
import { BatchPanel } from './components/BatchPanel'
import { ImageViewer } from './components/ImageViewer'
import { MetadataPanel } from './components/MetadataPanel'
import { ResultsPanel } from './components/ResultsPanel'

const ACCEPT = '.tif,.tiff,.png,.jpg,.jpeg,image/tiff,image/png,image/jpeg'

export default function App() {
  const [images, setImages] = useState<ImageRecord[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [plane, setPlane] = useState<PlaneSelection>({ channel: 0, z: 0, t: 0, mode: 'percentile' })
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [dragOver, setDragOver] = useState(false)

  const selected = images.find((i) => i.id === selectedId) ?? null

  const refresh = useCallback(async () => {
    try {
      setImages(await listImages())
    } catch (e) {
      setError(`Cannot reach the BioImage backend: ${(e as Error).message}`)
    }
  }, [])

  useEffect(() => {
    void refresh()
  }, [refresh])

  // Analysis state (Phases 2-3)
  const [methods, setMethods] = useState<MethodInfo[]>([])
  const [method, setMethod] = useState<MethodInfo | null>(null)
  // parameters are remembered per method, so switching methods does not lose edits
  const [paramsBy, setParamsBy] = useState<Record<string, MethodParams>>({})
  const params = method ? paramsBy[method.name] ?? null : null
  const setParams = (p: MethodParams) => method && setParamsBy((all) => ({ ...all, [method.name]: p }))
  const [analysis, setAnalysis] = useState<SegmentationResult | null>(null)
  const [running, setRunning] = useState(false)
  const [analysisError, setAnalysisError] = useState<string | null>(null)
  const [nucleus, setNucleus] = useState<NucleusInfo | null>(null)
  const [measurements, setMeasurements] = useState<MeasurementTable | null>(null)
  const [baseLayer, setBaseLayer] = useState<'original' | 'processed' | 'seed_map' | 'background'>('original')
  const [overlay, setOverlay] = useState<'labels' | 'outlines' | 'mask' | 'flagged' | 'none'>('labels')
  const [overlayOpacity, setOverlayOpacity] = useState(0.9)
  const [showSeeds, setShowSeeds] = useState(false)
  const [asideTab, setAsideTab] = useState<string | null>('analysis')

  useEffect(() => {
    getMethods()
      .then((list) => {
        setMethods(list)
        setParamsBy(Object.fromEntries(list.map((m) => [m.name, m.defaults])))
        const usable = list.filter((m) => m.available)
        setMethod(
          DEFAULT_METHODS.map((n) => usable.find((m) => m.name === n)).find((m) => m !== undefined) ??
            usable[0] ??
            list[0],
        )
      })
      .catch(() => {
        /* backend unreachable: reported by refresh() */
      })
  }, [])

  const clearAnalysis = () => {
    setAnalysis(null)
    setMeasurements(null)
    setAnalysisError(null)
    setNucleus(null)
    setBaseLayer('original')
  }

  const changePlane = (patch: Partial<PlaneSelection>) => {
    // An analysis belongs to one plane; changing channel/z/t invalidates it.
    if (patch.channel !== undefined || patch.z !== undefined || patch.t !== undefined) clearAnalysis()
    setPlane((p) => ({ ...p, ...patch }))
  }

  const [job, setJob] = useState<Job | null>(null)
  const [history, setHistory] = useState<PastAnalysis[]>([])
  const refreshHistory = useCallback(async (imageId: string) => {
    try {
      setHistory(await listAnalyses(imageId))
    } catch {
      setHistory([])
    }
  }, [])
  useEffect(() => {
    if (selectedId) void refreshHistory(selectedId)
  }, [selectedId, refreshHistory])

  const openAnalysis = async (analysisId: string) => {
    setAnalysisError(null)
    setNucleus(null)
    try {
      const result = await getAnalysis(analysisId)
      setPlane((p) => ({ ...p, ...result.inputs.plane as { channel: number; z: number; t: number } }))
      setAnalysis(result)
      setMeasurements(await getMeasurements(result.id))
      setBaseLayer('original')
    } catch (e) {
      setAnalysisError((e as Error).message)
    }
  }

  // Analyses run as background jobs (Phase 7): the request returns at once and the
  // browser polls for progress, so slow models never block the app.
  const analyse = async () => {
    if (!selected || !method || !params) return
    setRunning(true)
    setAnalysisError(null)
    setNucleus(null)
    try {
      const created = await createJob(
        [selected.id],
        { channel: plane.channel, z: plane.z, t: plane.t },
        method.name,
        params,
      )
      const done = await waitForJob(created.id, setJob)
      const item = done.items[0]
      if (done.status === 'cancelled' && item.status !== 'done') return
      if (item.status !== 'done' || !item.analysis_id) throw new Error(item.error ?? 'Analysis failed')
      const result = await getAnalysis(item.analysis_id)
      setAnalysis(result)
      setMeasurements(await getMeasurements(result.id))
      void refreshHistory(selected.id)
    } catch (e) {
      setAnalysisError((e as Error).message)
    } finally {
      setRunning(false)
      setJob(null)
    }
  }

  const openFromBatch = async (imageId: string, analysisId: string) => {
    if (imageId !== selectedId) select(imageId)
    await openAnalysis(analysisId)
  }

  const changeCalibration = async (pixelSizeUm: number | null) => {
    if (!selected) return
    try {
      await setCalibration(selected.id, pixelSizeUm)
      await refresh()
    } catch (e) {
      setError((e as Error).message)
    }
  }

  const selectLabel = async (label: number) => {
    if (!analysis) return
    try {
      setNucleus(await nucleusByLabel(analysis.id, label))
    } catch {
      setNucleus(null)
    }
  }

  const inspect = async (row: number, col: number) => {
    if (!analysis) return
    try {
      const n = await nucleusAt(analysis.id, row, col)
      setNucleus(n.label > 0 ? n : null)
    } catch {
      setNucleus(null)
    }
  }

  const select = (id: string) => {
    clearAnalysis()
    setSelectedId(id)
    setPlane((p) => ({ ...p, channel: 0, z: 0, t: 0 }))
  }

  const handleFiles = async (files: File[]) => {
    setError(null)
    setUploading(true)
    try {
      let last: ImageRecord | null = null
      for (const f of files) {
        try {
          last = await uploadImage(f)
        } catch (e) {
          setError(`${f.name}: ${(e as Error).message}`)
        }
      }
      await refresh()
      if (last) select(last.id)
    } finally {
      setUploading(false)
    }
  }

  const remove = async (id: string) => {
    await deleteImage(id)
    if (id === selectedId) setSelectedId(null)
    await refresh()
  }

  const m = selected?.metadata

  return (
    <AppShell
      header={{ height: 48 }}
      navbar={{ width: 260, breakpoint: 'sm' }}
      aside={{ width: 360, breakpoint: 'md' }}
      padding={0}
    >
      <AppShell.Header>
        <Group h="100%" px="md" justify="space-between">
          <Group gap="xs">
            <Title order={4}>BioImage</Title>
            <Badge variant="light" color="gray" size="sm">
              nuclei analysis · research use only
            </Badge>
          </Group>
          <Text size="xs" c="dimmed">
            Phase 8 · cell cycle from DNA content
          </Text>
        </Group>
      </AppShell.Header>

      <AppShell.Navbar p="sm">
        <Stack gap="sm" h="100%">
          <FileButton onChange={(f) => f.length && handleFiles(f)} accept={ACCEPT} multiple>
            {(props) => (
              <Button {...props} loading={uploading} fullWidth data-testid="upload-button">
                Open images…
              </Button>
            )}
          </FileButton>
          <Text size="xs" c="dimmed">
            TIFF, multipage TIFF, OME-TIFF, PNG or JPEG. Or drop files on the viewer.
          </Text>
          <Text size="sm" fw={600} mt="xs">
            Images ({images.length})
          </Text>
          <ScrollArea flex={1}>
            {images.map((img) => (
              <NavLink
                key={img.id}
                active={img.id === selectedId}
                onClick={() => select(img.id)}
                label={img.metadata.filename}
                description={`${img.metadata.width}×${img.metadata.height} · ${img.metadata.dtype}`}
                rightSection={
                  <ActionIcon
                    size="sm"
                    variant="subtle"
                    color="gray"
                    aria-label={`Remove ${img.metadata.filename}`}
                    onClick={(e) => {
                      e.stopPropagation()
                      void remove(img.id)
                    }}
                  >
                    ×
                  </ActionIcon>
                }
              />
            ))}
          </ScrollArea>
          <BatchPanel
            images={images}
            method={method}
            params={params}
            channel={plane.channel}
            onOpen={(imageId, analysisId) => void openFromBatch(imageId, analysisId)}
          />
        </Stack>
      </AppShell.Navbar>

      <AppShell.Main h="100dvh">
        <Stack
          gap={0}
          h="calc(100dvh - 48px)"
          onDragOver={(e) => {
            e.preventDefault()
            setDragOver(true)
          }}
          onDragLeave={() => setDragOver(false)}
          onDrop={(e) => {
            e.preventDefault()
            setDragOver(false)
            void handleFiles(Array.from(e.dataTransfer.files))
          }}
          style={{ outline: dragOver ? '2px dashed var(--mantine-color-cyan-5)' : undefined }}
        >
          {error && (
            <Alert color="red" withCloseButton onClose={() => setError(null)} m="sm" data-testid="error">
              {error}
            </Alert>
          )}
          {selected && m ? (
            <>
              <Group px="sm" py={6} gap="lg" bg="dark.7" wrap="wrap">
                {m.size_c > 1 && (
                  <Select
                    size="xs"
                    w={160}
                    label="Channel"
                    data={m.channel_names.map((n, i) => ({ value: String(i), label: n }))}
                    value={String(plane.channel)}
                    onChange={(v) => changePlane({ channel: Number(v ?? 0) })}
                    allowDeselect={false}
                  />
                )}
                {m.size_z > 1 && (
                  <Stack gap={2} w={180}>
                    <Text size="xs">
                      Z plane {plane.z + 1} / {m.size_z}
                    </Text>
                    <Slider
                      size="sm"
                      min={0}
                      max={m.size_z - 1}
                      value={plane.z}
                      onChange={(z) => changePlane({ z })}
                      label={null}
                    />
                  </Stack>
                )}
                {m.size_t > 1 && (
                  <Stack gap={2} w={180}>
                    <Text size="xs">
                      Time point {plane.t + 1} / {m.size_t}
                    </Text>
                    <Slider
                      size="sm"
                      min={0}
                      max={m.size_t - 1}
                      value={plane.t}
                      onChange={(t) => changePlane({ t })}
                      label={null}
                    />
                  </Stack>
                )}
                <Stack gap={2}>
                  <Text size="xs">Display contrast</Text>
                  <SegmentedControl
                    size="xs"
                    value={plane.mode}
                    onChange={(v) => setPlane((p) => ({ ...p, mode: v as ContrastMode }))}
                    data={[
                      { value: 'percentile', label: 'Auto (0.5–99.5%)' },
                      { value: 'full-range', label: 'Min–max' },
                      { value: 'dtype-range', label: `Full ${m.bit_depth}-bit` },
                    ]}
                  />
                </Stack>
                {analysis && (
                  <>
                    <Stack gap={2}>
                      <Text size="xs">Image layer</Text>
                      <SegmentedControl
                        size="xs"
                        value={baseLayer}
                        onChange={(v) => setBaseLayer(v as typeof baseLayer)}
                        data={[
                          { value: 'original', label: 'Original' },
                          ...(analysis.results.layers.includes('processed')
                            ? [{ value: 'processed', label: 'Processed' }]
                            : []),
                          ...(analysis.results.layers.includes('seed_map')
                            ? [
                                {
                                  value: 'seed_map',
                                  label:
                                    (analysis.params as ClassicalParams).detection?.seed_source === 'distance'
                                      ? 'Distance map'
                                      : 'Seed map',
                                },
                              ]
                            : []),
                          ...(analysis.results.layers.includes('background')
                            ? [{ value: 'background', label: 'Background' }]
                            : []),
                        ]}
                      />
                    </Stack>
                    <Stack gap={2}>
                      <Text size="xs">Overlay</Text>
                      <SegmentedControl
                        size="xs"
                        value={overlay}
                        onChange={(v) => setOverlay(v as typeof overlay)}
                        data={[
                          { value: 'labels', label: 'Nuclei' },
                          { value: 'outlines', label: 'Outlines' },
                          { value: 'mask', label: 'Mask' },
                          { value: 'flagged', label: 'Flagged' },
                          { value: 'none', label: 'None' },
                        ]}
                      />
                      {overlay === 'flagged' && (
                        <Text size="xs" data-testid="flag-legend">
                          {(
                            [
                              ['irregular', 'rgb(255,80,80)'],
                              ['large', 'rgb(255,150,40)'],
                              ['small', 'rgb(255,220,60)'],
                              ['saturated', 'rgb(220,90,255)'],
                            ] as const
                          ).map(([flag, colour]) => (
                            <span key={flag} style={{ color: colour, marginRight: 8 }}>
                              ■ {flag} ({analysis.results.summary.flag_counts?.[flag] ?? 0})
                            </span>
                          ))}
                          <span style={{ opacity: 0.7 }}>border-touching nuclei are not highlighted</span>
                        </Text>
                      )}
                    </Stack>
                    <Stack gap={4}>
                      <Text size="xs">Opacity</Text>
                      <Slider
                        size="xs"
                        w={90}
                        min={0.1}
                        max={1}
                        step={0.05}
                        value={overlayOpacity}
                        onChange={setOverlayOpacity}
                        label={null}
                        aria-label="Overlay opacity"
                      />
                    </Stack>
                    <Switch
                      size="xs"
                      label={`Seeds (${analysis.results.n_seeds})`}
                      checked={showSeeds}
                      onChange={(e) => setShowSeeds(e.currentTarget.checked)}
                    />
                  </>
                )}
              </Group>
              <div style={{ flex: 1, minHeight: 0 }}>
                <ImageViewer
                  key={selected.id}
                  src={
                    analysis && baseLayer !== 'original'
                      ? layerUrl(analysis.id, baseLayer)
                      : displayUrl(selected.id, plane)
                  }
                  overlaySrc={analysis && overlay !== 'none' ? layerUrl(analysis.id, overlay) : null}
                  overlayOpacity={overlayOpacity}
                  points={analysis && showSeeds ? analysis.seeds : null}
                  highlight={nucleus?.polygon ?? null}
                  onPixelClick={analysis ? inspect : undefined}
                  width={m.width}
                  height={m.height}
                  calibration={m.calibration}
                />
              </div>
              {analysis && measurements && (
                <div style={{ height: 310, borderTop: '1px solid var(--mantine-color-dark-4)' }}>
                  <ResultsPanel
                    analysisId={analysis.id}
                    table={measurements}
                    summary={analysis.results.summary}
                    calibrated={m.calibration.is_calibrated}
                    selectedLabel={nucleus?.label ?? null}
                    onSelect={selectLabel}
                  />
                </div>
              )}
            </>
          ) : (
            <Center flex={1}>
              <Stack align="center" gap="xs">
                <Text c="dimmed">No image selected.</Text>
                <Text c="dimmed" size="sm">
                  Open a microscopy image, or drop one here.
                </Text>
              </Stack>
            </Center>
          )}
        </Stack>
      </AppShell.Main>

      <AppShell.Aside p="sm">
        {selected ? (
          <Tabs value={asideTab} onChange={setAsideTab} h="100%" style={{ display: 'flex', flexDirection: 'column' }}>
            <Tabs.List>
              <Tabs.Tab value="analysis">Analysis</Tabs.Tab>
              <Tabs.Tab value="metadata">Metadata</Tabs.Tab>
            </Tabs.List>
            <ScrollArea flex={1} pt="sm">
              <Tabs.Panel value="analysis" pb="lg">
                {method && params ? (
                  <AnalysisPanel
                    methods={methods}
                    onMethodChange={(name) => {
                      const m = methods.find((x) => x.name === name)
                      if (m) setMethod(m)
                    }}
                    method={method}
                    params={params}
                    onChange={setParams}
                    onRun={analyse}
                    onReset={() => setParams(method.defaults)}
                    running={running}
                    result={analysis}
                    error={analysisError}
                    calibration={selected.metadata.calibration}
                    nucleus={nucleus}
                    job={job}
                    history={history}
                    onOpenAnalysis={(id) => void openAnalysis(id)}
                    onCancel={() => job && void cancelJob(job.id)}
                  />
                ) : (
                  <Text size="sm" c="dimmed">
                    Loading analysis settings…
                  </Text>
                )}
              </Tabs.Panel>
              <Tabs.Panel value="metadata" pb="lg">
                <MetadataPanel record={selected} onSetCalibration={(v) => void changeCalibration(v)} />
              </Tabs.Panel>
            </ScrollArea>
          </Tabs>
        ) : (
          <Text size="sm" c="dimmed">
            Open an image to see its metadata and analysis settings.
          </Text>
        )}
      </AppShell.Aside>
    </AppShell>
  )
}
