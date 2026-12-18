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
  Text,
  Title,
} from '@mantine/core'
import { useCallback, useEffect, useState } from 'react'
import {
  type ContrastMode,
  type ImageRecord,
  type PlaneSelection,
  deleteImage,
  displayUrl,
  listImages,
  uploadImage,
} from './api'
import { ImageViewer } from './components/ImageViewer'
import { MetadataPanel } from './components/MetadataPanel'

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

  const select = (id: string) => {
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
      aside={{ width: 330, breakpoint: 'md' }}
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
            Phase 1 · image import and viewing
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
                    onChange={(v) => setPlane((p) => ({ ...p, channel: Number(v ?? 0) }))}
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
                      onChange={(z) => setPlane((p) => ({ ...p, z }))}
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
                      onChange={(t) => setPlane((p) => ({ ...p, t }))}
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
              </Group>
              <div style={{ flex: 1, minHeight: 0 }}>
                <ImageViewer
                  key={selected.id}
                  src={displayUrl(selected.id, plane)}
                  width={m.width}
                  height={m.height}
                  calibration={m.calibration}
                />
              </div>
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

      <AppShell.Aside p="md">
        <ScrollArea h="100%">
          {selected ? (
            <MetadataPanel record={selected} />
          ) : (
            <Text size="sm" c="dimmed">
              Image metadata appears here.
            </Text>
          )}
        </ScrollArea>
      </AppShell.Aside>
    </AppShell>
  )
}
