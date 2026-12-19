import {
  ActionIcon,
  Alert,
  Button,
  FileButton,
  Group,
  Menu,
  Popover,
  SegmentedControl,
  Select,
  Slider,
  Stack,
  Switch,
  Text,
  Title,
  Tooltip,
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
  exportUrl,
  listImages,
  nucleusAt,
  nucleusByLabel,
  uploadImage,
  loadSample,
} from './api'
import { AnalysisPanel, RunStatus } from './components/AnalysisPanel'
import { methodTitle } from './methods'
import { ResultsInspector } from './components/ResultsInspector'
import { BatchPanel } from './components/BatchPanel'
import { ImageViewer } from './components/ImageViewer'
import { MetadataPanel } from './components/MetadataPanel'
import { ResultsPanel } from './components/ResultsPanel'
import { Tour, type TourStep } from './components/Tour'
import { tourWasDone } from './tour'

type Pane = 'images' | 'image' | 'inspect' | 'data'
type InspectorTab = 'analyse' | 'results' | 'info'
const APP_VERSION = '1.2'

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
  const [inspectorTab, setInspectorTab] = useState<InspectorTab>('analyse')
  // Phone: which single pane is showing. Tablet: whether the sidebar overlay is open.
  const [pane, setPane] = useState<Pane>('images')
  const [sidebarOpen, setSidebarOpen] = useState(() => window.innerWidth > 1100)
  const [drawerOpen, setDrawerOpen] = useState(true)
  const showPane = (p: Pane) => {
    setPane(p)
    if (p === 'images') setSidebarOpen(true)
    else if (window.innerWidth <= 1100) setSidebarOpen(false)
    if (p === 'data') setDrawerOpen(true)
  }
  const showInspector = (t: InspectorTab) => {
    setInspectorTab(t)
    setPane('inspect')
  }
  // Results go out of date when the method, its settings or the channel change after a run.
  const settingsKey = JSON.stringify([method?.name, params, plane.channel])
  const [ranKey, setRanKey] = useState<string | null>(null)
  const stale = analysis !== null && ranKey !== null && ranKey !== settingsKey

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
      setRanKey(null)
      setBaseLayer('original')
    } catch (e) {
      setAnalysisError((e as Error).message)
    }
  }

  // Analyses run as background jobs (Phase 7): the request returns at once and the
  // browser polls for progress, so slow models never block the app.
  const analyse = async () => {
    if (!selected || !method || !params || running) return
    const key = settingsKey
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
      setRanKey(key)
      setInspectorTab('results')
      if (window.innerWidth <= 760) setPane('image')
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
      if (last) {
        select(last.id)
        showPane('image')
      }
    } finally {
      setUploading(false)
    }
  }

  const openSample = async (name: string) => {
    setError(null)
    setUploading(true)
    try {
      const rec = await loadSample(name)
      await refresh()
      select(rec.id)
      showPane('image')
    } catch (e) {
      setError(`Sample image: ${(e as Error).message}`)
    } finally {
      setUploading(false)
    }
  }

  // Ctrl/⌘ + Enter analyses the current image from anywhere in the app.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
        e.preventDefault()
        document.querySelector<HTMLButtonElement>('[data-testid="run-analysis"]')?.click()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const [tourOpen, setTourOpen] = useState(() => !tourWasDone())
  const tourSteps: TourStep[] = [
    {
      title: 'Welcome to BioImage',
      body: (
        <>
          BioImage finds cell nuclei in fluorescence microscope images, outlines each one and measures it. This
          short tour runs one real analysis with you, from opening an image to exporting the results. It takes
          about three minutes.
          <br />
          <br />
          It uses a sample image of human U2OS cell nuclei stained with Hoechst, from the public BBBC039
          dataset.
        </>
      ),
      ready: selected !== null,
      waitHint: 'Load the sample image to start, or open one of your own.',
      action: { label: 'Load sample image', run: () => void openSample('bbbc039'), busy: uploading },
    },
    {
      target: 'upload-button',
      onEnter: () => showPane('images'),
      title: 'Your images',
      body: (
        <>
          Open your own files here: TIFF (including multi-page and OME-TIFF), PNG or JPEG. You can also drag them
          onto the window. Images stay on your computer and are never uploaded to the internet.
        </>
      ),
    },
    {
      target: 'viewer',
      onEnter: () => showPane('image'),
      title: 'The image',
      body: (
        <>
          Scroll or pinch to zoom, and drag to move around. Double-click to fit the whole image. <b>Display</b> in
          the toolbar changes only how the image looks on screen; measurements always use the original pixel values.
        </>
      ),
    },
    {
      target: 'inspector',
      onEnter: () => showInspector('info'),
      title: 'Check the pixel size first',
      body: (
        <>
          <b>Info</b> shows the image size, bit depth and channels, and most importantly the <b>pixel size</b>. This
          file has no calibration, so sizes are reported in pixels. If you know your microscope's pixel size in µm,
          enter it here and areas will also be given in µm².
        </>
      ),
    },
    {
      target: 'method-select',
      onEnter: () => showInspector('analyse'),
      title: 'Choose a method',
      body: (
        <>
          <b>Cellpose-SAM</b> was the most accurate in our tests but is slow without a GPU. <b>StarDist</b> is much
          faster and nearly as good on typical nuclei. The <b>classical watershed</b> is fully explainable and is the
          one the learning notebooks build step by step. The defaults are a good start.
        </>
      ),
    },
    {
      target: 'run-analysis',
      title: 'Analyse',
      body: (
        <>
          Click <b>Analyse</b>. The first Cellpose-SAM run also loads the model, which can take about a minute. You
          can keep using the app while it runs.
        </>
      ),
      ready: analysis !== null,
      waitHint: running ? 'Analysing… this step unlocks when it finishes.' : 'Click Analyse to continue.',
      action: { label: 'Analyse for me', run: () => void analyse(), busy: running },
    },
    {
      target: 'viewer',
      onEnter: () => showPane('image'),
      title: 'Check the outlines by eye',
      body: (
        <>
          Each nucleus is now filled with its own colour. Before trusting any number, look closely: are touching
          nuclei split, and are dim ones found? Click a nucleus to select it. <b>View</b> switches between the plain
          image, filled nuclei, <b>Outlines</b> and <b>Flagged</b>, which marks nuclei worth a second look.
        </>
      ),
    },
    {
      target: 'inspector',
      onEnter: () => showInspector('results'),
      title: 'The results',
      body: (
        <>
          <b>Results</b> gives the count, how many nuclei to review, the nucleus you selected and statistics for the
          whole population. Nuclei cut off by the image edge are left out of shape statistics, because their shapes
          are incomplete.
        </>
      ),
    },
    {
      target: 'results-panel',
      onEnter: () => showPane('data'),
      title: 'Every nucleus, in detail',
      body: (
        <>
          Below the image, <b>Measurements</b> has one row per nucleus and <b>Charts</b> plots any measurement.
          Clicking a row or a point selects that nucleus in the image.
        </>
      ),
    },
    {
      target: 'tab-cellcycle',
      onEnter: () => showPane('data'),
      title: 'Cell cycle',
      body: (
        <>
          This estimates the share of cells in G1, S and G2/M from each nucleus's total DNA stain. One image usually
          has too few nuclei for a reliable answer, and the app will warn you about that. Pool several images with a
          batch for real results.
        </>
      ),
    },
    {
      target: 'batch-panel',
      onEnter: () => showPane('images'),
      title: 'Many images at once',
      body: (
        <>
          With several images open, this runs the same method and settings on all of them. Afterwards you can
          compare images side by side and get a pooled cell-cycle report.
        </>
      ),
    },
    {
      target: 'export',
      title: 'Export',
      body: (
        <>
          <b>Export</b> saves the measurement table as CSV, or everything as a .zip: the table, the label image, an
          annotated picture and every setting used, so the analysis can be checked or repeated later.
          <br />
          <br />
          That's the whole workflow. You can reopen this tour at any time from the <b>?</b> menu.
        </>
      ),
    },
  ]

  const remove = async (id: string) => {
    await deleteImage(id)
    if (id === selectedId) setSelectedId(null)
    await refresh()
  }

  const m = selected?.metadata
  const flagColours = [
    ['irregular', 'rgb(255,80,80)'],
    ['large', 'rgb(255,150,40)'],
    ['small', 'rgb(255,220,60)'],
    ['saturated', 'rgb(220,90,255)'],
  ] as const
  const baseLayers = analysis
    ? [
        { value: 'original', label: 'Original image' },
        ...(analysis.results.layers.includes('processed') ? [{ value: 'processed', label: 'After preprocessing' }] : []),
        ...(analysis.results.layers.includes('seed_map')
          ? [
              {
                value: 'seed_map',
                label:
                  (analysis.params as ClassicalParams).detection?.seed_source === 'distance' ? 'Distance map' : 'Seed map',
              },
            ]
          : []),
        ...(analysis.results.layers.includes('background') ? [{ value: 'background', label: 'Estimated background' }] : []),
      ]
    : []
  const subtitle = m
    ? [
        `${m.width} × ${m.height} px`,
        `${m.bit_depth}-bit`,
        m.size_c > 1 ? `${m.size_c} channels` : null,
        m.calibration.is_calibrated ? `${m.calibration.pixel_size_x!.toPrecision(3)} µm per pixel` : 'no pixel size',
      ]
        .filter(Boolean)
        .join(', ')
    : images.length > 0
      ? `${images.length} image${images.length === 1 ? '' : 's'} open`
      : 'Nuclei analysis for fluorescence microscopy'

  const viewControl = analysis && (
    <SegmentedControl
      size="xs"
      value={overlay === 'mask' ? 'labels' : overlay}
      onChange={(v) => setOverlay(v as typeof overlay)}
      data={[
        { value: 'none', label: 'Image' },
        { value: 'labels', label: 'Nuclei' },
        { value: 'outlines', label: 'Outlines' },
        { value: 'flagged', label: 'Flagged' },
      ]}
      aria-label="View"
      data-testid="view-control"
    />
  )

  const displayPopover = m && (
    <Popover position="bottom-end" width={290} trapFocus returnFocus>
      <Popover.Target>
        <Button variant="default" size="xs" data-testid="display-button">
          Display
        </Button>
      </Popover.Target>
      <Popover.Dropdown>
        <Stack gap="sm">
          <div>
            <Text size="xs" fw={600} mb={4}>
              Contrast
            </Text>
            <SegmentedControl
              fullWidth
              size="xs"
              value={plane.mode}
              onChange={(v) => setPlane((p) => ({ ...p, mode: v as ContrastMode }))}
              data={[
                { value: 'percentile', label: 'Auto' },
                { value: 'full-range', label: 'Min–max' },
                { value: 'dtype-range', label: `Full ${m.bit_depth}-bit` },
              ]}
            />
            <Text size="xs" c="dimmed" mt={4}>
              Changes only the picture on screen, never the measurements.
            </Text>
          </div>
          {m.size_c > 1 && (
            <Select
              size="xs"
              label="Channel"
              data={m.channel_names.map((n, i) => ({ value: String(i), label: n }))}
              value={String(plane.channel)}
              onChange={(v) => changePlane({ channel: Number(v ?? 0) })}
              allowDeselect={false}
              comboboxProps={{ withinPortal: false }}
            />
          )}
          {m.size_z > 1 && (
            <div>
              <Text size="xs" fw={600}>
                Z plane {plane.z + 1} of {m.size_z}
              </Text>
              <Slider min={0} max={m.size_z - 1} value={plane.z} onChange={(z) => changePlane({ z })} label={null} />
            </div>
          )}
          {m.size_t > 1 && (
            <div>
              <Text size="xs" fw={600}>
                Time point {plane.t + 1} of {m.size_t}
              </Text>
              <Slider min={0} max={m.size_t - 1} value={plane.t} onChange={(t) => changePlane({ t })} label={null} />
            </div>
          )}
          {analysis && (
            <>
              <div>
                <Text size="xs" fw={600} mb={4}>
                  Overlay opacity
                </Text>
                <Slider min={0.1} max={1} step={0.05} value={overlayOpacity} onChange={setOverlayOpacity} label={null} aria-label="Overlay opacity" />
              </div>
              <Switch
                size="xs"
                label="Show foreground mask instead of nuclei"
                checked={overlay === 'mask'}
                onChange={(e) => setOverlay(e.currentTarget.checked ? 'mask' : 'labels')}
              />
              {analysis.results.n_seeds > 0 && (
                <Switch
                  size="xs"
                  label={`Show seeds (${analysis.results.n_seeds})`}
                  checked={showSeeds}
                  onChange={(e) => setShowSeeds(e.currentTarget.checked)}
                />
              )}
              {baseLayers.length > 1 && (
                <Select
                  size="xs"
                  label="Underlying image"
                  description="Intermediate steps of the classical method"
                  data={baseLayers}
                  value={baseLayer}
                  onChange={(v) => v && setBaseLayer(v as typeof baseLayer)}
                  allowDeselect={false}
                  comboboxProps={{ withinPortal: false }}
                />
              )}
            </>
          )}
        </Stack>
      </Popover.Dropdown>
    </Popover>
  )

  const openButton = (props: { size?: string; variant?: string; children?: React.ReactNode; testId?: string }) => (
    <FileButton onChange={(f) => f.length && handleFiles(f)} accept={ACCEPT} multiple>
      {(fb) => (
        <Button {...fb} size={props.size ?? 'xs'} variant={props.variant ?? 'default'} loading={uploading} data-testid={props.testId}>
          {props.children ?? 'Open images…'}
        </Button>
      )}
    </FileButton>
  )

  const runLabel = running ? 'Analysing…' : stale ? 'Analyse again' : 'Analyse'
  const isPhone = typeof window !== 'undefined' && window.matchMedia('(max-width: 760px)').matches

  return (
    <div
      className="bi-shell"
      data-sidebar={sidebarOpen ? 'open' : 'closed'}
      data-pane={pane}
      onDragOver={(e) => {
        e.preventDefault()
        setDragOver(true)
      }}
      onDragLeave={(e) => {
        if (e.currentTarget === e.target) setDragOver(false)
      }}
      onDrop={(e) => {
        e.preventDefault()
        setDragOver(false)
        void handleFiles(Array.from(e.dataTransfer.files))
      }}
    >
      <header className="bi-toolbar">
        <Tooltip label={sidebarOpen ? 'Hide images' : 'Show images'}>
          <ActionIcon
            variant="subtle"
            color="gray"
            className="bi-hide-phone"
            onClick={() => setSidebarOpen(!sidebarOpen)}
            aria-label={sidebarOpen ? 'Hide images' : 'Show images'}
            aria-pressed={sidebarOpen}
          >
            <SidebarIcon />
          </ActionIcon>
        </Tooltip>
        <div className="bi-title">
          <b data-testid="title">{selected ? selected.metadata.filename : 'BioImage'}</b>
          <span>{subtitle}</span>
        </div>
        <div className="bi-hide-phone">{viewControl}</div>
        {displayPopover}
        {analysis && (
          <Menu position="bottom-end">
            <Menu.Target>
              <Button variant="default" size="xs" data-tour="export" data-testid="export-menu">
                Export
              </Button>
            </Menu.Target>
            <Menu.Dropdown>
              <Menu.Item component="a" href={exportUrl(analysis.id, 'csv')} data-testid="export-csv">
                Measurements (CSV)
              </Menu.Item>
              <Menu.Item component="a" href={exportUrl(analysis.id, 'zip')} data-testid="export-zip">
                Everything (.zip)
                <Text size="xs" c="dimmed">
                  Table, summary, label image, annotated picture and settings
                </Text>
              </Menu.Item>
            </Menu.Dropdown>
          </Menu>
        )}
        {selected && (
          <Tooltip disabled={isPhone} label={running ? 'Analysis running' : `${runLabel} (${navigator.platform.startsWith('Mac') ? '⌘' : 'Ctrl'}+Enter)`}>
            <Button size="xs" onClick={() => void analyse()} loading={running} disabled={!method || !params} data-testid="run-analysis">
              {runLabel}
            </Button>
          </Tooltip>
        )}
        <Menu position="bottom-end">
          <Menu.Target>
            <ActionIcon variant="subtle" color="gray" aria-label="Help" data-testid="help-menu">
              <Text fw={600} size="sm">
                ?
              </Text>
            </ActionIcon>
          </Menu.Target>
          <Menu.Dropdown>
            <Menu.Item onClick={() => setTourOpen(true)} data-testid="tour-open">
              Show the tutorial
            </Menu.Item>
            <Menu.Item component="a" href="https://github.com/felixwalker345/bioimage#readme" target="_blank" rel="noreferrer">
              Documentation
            </Menu.Item>
            <Menu.Divider />
            <Menu.Label>BioImage {APP_VERSION}. For research and learning, not for diagnosis.</Menu.Label>
          </Menu.Dropdown>
        </Menu>
      </header>

      <nav className="bi-sidebar" aria-label="Images">
        <div className="bi-section-title">
          <span>Images</span>
          <FileButton onChange={(f) => f.length && handleFiles(f)} accept={ACCEPT} multiple>
            {(fb) => (
              <Tooltip label="Open images">
                <ActionIcon {...fb} variant="subtle" color="gray" size="sm" aria-label="Open images" loading={uploading} data-testid="upload-button">
                  <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden>
                    <path d="M7 2.5v9M2.5 7h9" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
                  </svg>
                </ActionIcon>
              </Tooltip>
            )}
          </FileButton>
        </div>
        <div style={{ flex: 1, overflowY: 'auto', paddingBottom: 8 }}>
          {images.length === 0 && (
            <>
              <Text size="xs" c="dimmed" px="md" className="bi-hide-phone">
                No images yet.
              </Text>
              <Stack className="bi-phone-only" gap="sm" p="md">
                <Title order={3}>Open microscope images</Title>
                <Text size="sm" c="dimmed">
                  Fluorescence images of stained nuclei, as TIFF, OME-TIFF, PNG or JPEG. They stay on this device.
                </Text>
                {openButton({ size: 'md', variant: 'filled' })}
                <Button size="md" variant="default" onClick={() => void openSample('bbbc039')} loading={uploading} data-testid="load-sample-phone">
                  Try a sample image
                </Button>
              </Stack>
            </>
          )}
          {images.map((img) => (
            <div
              key={img.id}
              className="bi-image-row"
              role="button"
              tabIndex={0}
              aria-current={img.id === selectedId}
              onClick={() => {
                select(img.id)
                showPane('image')
              }}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault()
                  select(img.id)
                  showPane('image')
                }
              }}
            >
              <img src={displayUrl(img.id, { channel: 0, z: 0, t: 0, mode: 'percentile' })} alt="" loading="lazy" />
              <div style={{ minWidth: 0 }}>
                <b title={img.metadata.filename}>{img.metadata.filename}</b>
                <span>
                  {img.metadata.width} × {img.metadata.height}, {img.metadata.bit_depth}-bit
                </span>
              </div>
              <Tooltip label="Remove from list">
                <ActionIcon
                  className="bi-remove"
                  size="sm"
                  variant="subtle"
                  color="gray"
                  aria-label={`Remove ${img.metadata.filename}`}
                  onClick={(e) => {
                    e.stopPropagation()
                    void remove(img.id)
                  }}
                >
                  <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden>
                    <path d="M3 3l6 6M9 3l-6 6" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
                  </svg>
                </ActionIcon>
              </Tooltip>
            </div>
          ))}
        </div>
        {images.length >= 2 && (
          <div className="bi-pane-foot">
            <BatchPanel
              images={images}
              method={method}
              params={params}
              channel={plane.channel}
              onOpen={(imageId, analysisId) => {
                showPane('image')
                void openFromBatch(imageId, analysisId)
              }}
            />
          </div>
        )}
      </nav>

      <main className="bi-centre">
        {error && (
          <Alert
            color="red"
            withCloseButton
            onClose={() => setError(null)}
            m="sm"
            data-testid="error"
            style={{ position: 'absolute', zIndex: 20, left: '50%', transform: 'translateX(-50%)', maxWidth: 520 }}
          >
            {error}
          </Alert>
        )}
        {selected && m ? (
          <>
            <div className="bi-canvas">
              {analysis && (
                <div className="bi-phone-only" style={{ position: 'absolute', top: 10, left: 0, right: 0, zIndex: 3, display: 'flex', justifyContent: 'center' }}>
                  {viewControl}
                </div>
              )}
              {analysis && overlay === 'flagged' && (
                <div className="bi-card" data-testid="flag-legend" style={{ position: 'absolute', top: isPhone ? 54 : 12, left: 12, zIndex: 3, background: 'var(--bi-glass)', backdropFilter: 'blur(20px)', padding: '8px 10px' }}>
                  {flagColours.map(([flag, colour]) => (
                    <Text key={flag} size="xs">
                      <span style={{ color: colour }}>■</span> {flag} ({analysis.results.summary.flag_counts?.[flag] ?? 0})
                    </Text>
                  ))}
                  <Text size="xs" c="dimmed">
                    Nuclei at the edge are not marked.
                  </Text>
                </div>
              )}
              <div style={{ position: 'absolute', inset: 0 }}>
                <ImageViewer
                  key={selected.id}
                  src={analysis && baseLayer !== 'original' ? layerUrl(analysis.id, baseLayer) : displayUrl(selected.id, plane)}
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
            </div>
            {analysis && measurements && (
              <section className="bi-drawer" data-open={drawerOpen} aria-label="Measurements">
                <ResultsPanel
                  analysisId={analysis.id}
                  table={measurements}
                  calibrated={m.calibration.is_calibrated}
                  selectedLabel={nucleus?.label ?? null}
                  onSelect={selectLabel}
                  open={drawerOpen}
                  onToggle={() => setDrawerOpen(!drawerOpen)}
                />
              </section>
            )}
            {!analysis && pane === 'data' && (
              <div className="bi-empty">
                <Text c="dimmed" size="sm">
                  Analyse an image to see its measurements here.
                </Text>
              </div>
            )}
          </>
        ) : (
          <div className="bi-empty">
            <div className="bi-drop" data-over={dragOver}>
              <Title order={3} mb={6}>
                Open microscope images
              </Title>
              <Text size="sm" c="dimmed" mb="lg">
                Fluorescence images of stained nuclei, as TIFF, OME-TIFF, PNG or JPEG. Drop them here or choose them.
                They stay on this computer.
              </Text>
              <Group justify="center" gap="sm">
                {openButton({ size: 'sm', variant: 'filled', testId: 'empty-open' })}
                <Button size="sm" variant="default" onClick={() => void openSample('bbbc039')} loading={uploading} data-testid="load-sample">
                  Try a sample image
                </Button>
              </Group>
            </div>
          </div>
        )}
      </main>

      <aside className="bi-inspector" data-tour="inspector" aria-label="Inspector">
        {selected && m ? (
          <>
            <div className="bi-pane-head">
              <SegmentedControl
                fullWidth
                size="xs"
                value={inspectorTab}
                onChange={(v) => setInspectorTab(v as InspectorTab)}
                data={[
                  { value: 'analyse', label: 'Analyse' },
                  { value: 'results', label: 'Results', disabled: !analysis },
                  { value: 'info', label: 'Info' },
                ]}
                data-testid="inspector-tabs"
              />
            </div>
            <div className="bi-pane-body">
              {inspectorTab === 'analyse' &&
                (method && params ? (
                  <AnalysisPanel
                    methods={methods}
                    onMethodChange={(name) => {
                      const mm = methods.find((x) => x.name === name)
                      if (mm) setMethod(mm)
                    }}
                    method={method}
                    params={params}
                    onChange={setParams}
                    onReset={() => setParams(method.defaults)}
                  />
                ) : (
                  <Text size="sm" c="dimmed">
                    Loading methods…
                  </Text>
                ))}
              {inspectorTab === 'results' && analysis && (
                <ResultsInspector
                  result={analysis}
                  calibration={m.calibration}
                  nucleus={nucleus}
                  history={history}
                  stale={stale}
                  reviewCount={
                    measurements
                      ? measurements.rows.filter((r) => String(r.qc_flags ?? '').split(';').some((f) => f && f !== 'border')).length
                      : null
                  }
                  methodTitle={methodTitle(methods.find((x) => x.name === analysis.params.method) ?? { name: analysis.params.method, title: analysis.params.method })}
                  onOpenAnalysis={(id) => void openAnalysis(id)}
                />
              )}
              {inspectorTab === 'info' && (
                <MetadataPanel record={selected} onSetCalibration={(v) => void changeCalibration(v)} />
              )}
            </div>
            {(running || analysisError) && (
              <div className="bi-pane-foot">
                {running && method && <RunStatus job={job} method={method} onCancel={() => job && void cancelJob(job.id)} />}
                {analysisError && (
                  <Alert color="red" p="xs" data-testid="analysis-error">
                    <Text size="xs">{analysisError}</Text>
                  </Alert>
                )}
              </div>
            )}
          </>
        ) : (
          <div className="bi-pane-body">
            <Text size="sm" c="dimmed">
              Open an image to choose a method and see its details.
            </Text>
          </div>
        )}
      </aside>

      <nav className="bi-tabbar" aria-label="Sections">
        {(
          [
            ['images', 'Images', true],
            ['image', 'Image', !!selected],
            ['inspect', 'Analysis', !!selected],
            ['data', 'Data', !!analysis],
          ] as const
        ).map(([p, label, enabled]) => (
          <button key={p} aria-current={pane === p ? 'page' : undefined} disabled={!enabled} onClick={() => showPane(p)} data-testid={`tab-${p}`}>
            <TabIcon pane={p} />
            {label}
          </button>
        ))}
      </nav>
      {tourOpen && <Tour steps={tourSteps} onClose={() => setTourOpen(false)} />}
    </div>
  )
}

function SidebarIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden>
      <rect x="1.75" y="2.75" width="12.5" height="10.5" rx="2" fill="none" stroke="currentColor" strokeWidth="1.3" />
      <path d="M6 3v10" stroke="currentColor" strokeWidth="1.3" />
    </svg>
  )
}

function TabIcon({ pane }: { pane: Pane }) {
  const common = { fill: 'none', stroke: 'currentColor', strokeWidth: 1.6, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const }
  return (
    <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden>
      {pane === 'images' && (
        <>
          <rect x="3" y="5" width="12" height="12" rx="2" {...common} />
          <path d="M7 3h10a2 2 0 0 1 2 2v10" {...common} />
        </>
      )}
      {pane === 'image' && (
        <>
          <circle cx="8" cy="9" r="3" {...common} />
          <circle cx="14.5" cy="13" r="3.5" {...common} />
          <circle cx="8.5" cy="15.5" r="1.8" {...common} />
        </>
      )}
      {pane === 'inspect' && <path d="M4 6h14M4 11h14M4 16h9M15 14.5l2 2 3-4" {...common} />}
      {pane === 'data' && <path d="M4 18V9M9 18V4M14 18v-7M19 18v-4" {...common} />}
    </svg>
  )
}
