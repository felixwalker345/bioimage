import { ActionIcon, Box, Group, Loader, Text, Tooltip } from '@mantine/core'
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { Calibration } from '../api'
import { type Viewport, fitViewport, screenToImage, zoomAt } from '../viewport'

interface Props {
  src: string
  width: number
  height: number
  calibration: Calibration
  /** Transparent RGBA image drawn over the base image (e.g. the foreground mask). */
  overlaySrc?: string | null
  overlayOpacity?: number
  /** Points to mark, as [row, col] in image pixels (e.g. detection seeds). */
  points?: [number, number][] | null
  /** Outline to highlight, as [row, col] vertices in pixel-centre coordinates. */
  highlight?: [number, number][] | null
  /** Called with integer pixel coordinates when the user clicks without dragging. */
  onPixelClick?: (row: number, col: number) => void
}

/**
 * Zoom/pan viewer. Mouse wheel zooms around the cursor, dragging pans.
 * Pixels are drawn unsmoothed when zoomed in so individual pixels stay visible,
 * which matters when judging segmentation boundaries later.
 */
export function ImageViewer({
  src,
  width,
  height,
  calibration,
  overlaySrc,
  overlayOpacity = 1,
  points,
  highlight,
  onPixelClick,
}: Props) {
  const boxRef = useRef<HTMLDivElement>(null)
  const [view, setView] = useState<Viewport>({ x: 0, y: 0, scale: 1 })
  // Track which src has finished loading instead of resetting flags in an effect.
  const [loadedSrc, setLoadedSrc] = useState<string | null>(null)
  const [failedSrc, setFailedSrc] = useState<string | null>(null)
  const loading = loadedSrc !== src && failedSrc !== src
  const failed = failedSrc === src
  const [dragging, setDragging] = useState(false)
  const [cursor, setCursor] = useState<{ u: number; v: number } | null>(null)
  const drag = useRef<{ x: number; y: number; vx: number; vy: number } | null>(null)

  const fit = useCallback(() => {
    const box = boxRef.current
    if (box) setView(fitViewport(width, height, box.clientWidth, box.clientHeight))
  }, [width, height])

  useLayoutEffect(fit, [fit])

  // Wheel listener must be non-passive to prevent page scroll.
  useEffect(() => {
    const box = boxRef.current
    if (!box) return
    const onWheel = (e: WheelEvent) => {
      e.preventDefault()
      const r = box.getBoundingClientRect()
      const factor = Math.exp(-e.deltaY * 0.0015)
      setView((v) => zoomAt(v, factor, e.clientX - r.left, e.clientY - r.top))
    }
    box.addEventListener('wheel', onWheel, { passive: false })
    return () => box.removeEventListener('wheel', onWheel)
  }, [])

  const onPointerDown = (e: React.PointerEvent) => {
    ;(e.target as Element).setPointerCapture(e.pointerId)
    drag.current = { x: e.clientX, y: e.clientY, vx: view.x, vy: view.y }
    setDragging(true)
  }
  const onPointerMove = (e: React.PointerEvent) => {
    const r = boxRef.current!.getBoundingClientRect()
    const p = screenToImage(view, e.clientX - r.left, e.clientY - r.top)
    setCursor(p.u >= 0 && p.v >= 0 && p.u < width && p.v < height ? p : null)
    const d = drag.current
    if (d) setView((v) => ({ ...v, x: d.vx + e.clientX - d.x, y: d.vy + e.clientY - d.y }))
  }
  const onPointerUp = (e: React.PointerEvent) => {
    const d = drag.current
    drag.current = null
    setDragging(false)
    if (d && onPixelClick && Math.hypot(e.clientX - d.x, e.clientY - d.y) < 4) {
      const r = boxRef.current!.getBoundingClientRect()
      const p = screenToImage(view, e.clientX - r.left, e.clientY - r.top)
      if (p.u >= 0 && p.v >= 0 && p.u < width && p.v < height) onPixelClick(Math.floor(p.v), Math.floor(p.u))
    }
  }

  const zoomCentre = (factor: number) => {
    const box = boxRef.current!
    setView((v) => zoomAt(v, factor, box.clientWidth / 2, box.clientHeight / 2))
  }
  const oneToOne = () => {
    const box = boxRef.current!
    setView({ scale: 1, x: (box.clientWidth - width) / 2, y: (box.clientHeight - height) / 2 })
  }

  const px = cursor ? `x ${Math.floor(cursor.u)}, y ${Math.floor(cursor.v)} px` : ''
  const um =
    cursor && calibration.is_calibrated
      ? ` · ${(cursor.u * calibration.pixel_size_x!).toFixed(2)}, ${(
          cursor.v * calibration.pixel_size_y!
        ).toFixed(2)} µm`
      : ''

  return (
    <Box pos="relative" h="100%" style={{ display: 'flex', flexDirection: 'column' }}>
      <Box
        ref={boxRef}
        data-testid="viewer"
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerLeave={() => setCursor(null)}
        onDoubleClick={fit}
        style={{
          flex: 1,
          overflow: 'hidden',
          position: 'relative',
          cursor: dragging ? 'grabbing' : 'crosshair',
          background: '#000',
          touchAction: 'none',
        }}
      >
        <div
          style={{
            position: 'absolute',
            left: 0,
            top: 0,
            width,
            height,
            transformOrigin: '0 0',
            transform: `translate(${view.x}px, ${view.y}px) scale(${view.scale})`,
            imageRendering: view.scale >= 2 ? 'pixelated' : 'auto',
            userSelect: 'none',
          }}
        >
          <img
            src={src}
            alt="Microscopy image"
            draggable={false}
            onLoad={() => setLoadedSrc(src)}
            onError={() => setFailedSrc(src)}
            style={{ position: 'absolute', inset: 0, width, height }}
          />
          {overlaySrc && (
            <img
              src={overlaySrc}
              alt="Overlay"
              data-testid="overlay"
              draggable={false}
              style={{ position: 'absolute', inset: 0, width, height, opacity: overlayOpacity }}
            />
          )}
          {highlight && highlight.length > 2 && (
            <svg
              data-testid="highlight"
              width={width}
              height={height}
              viewBox={`0 0 ${width} ${height}`}
              style={{ position: 'absolute', inset: 0, overflow: 'visible', pointerEvents: 'none' }}
            >
              <polygon
                points={highlight.map(([r, c]) => `${c + 0.5},${r + 0.5}`).join(' ')}
                fill="rgba(255,255,255,0.15)"
                stroke="#fff"
                strokeWidth={2.5 / view.scale}
              />
            </svg>
          )}
          {points && points.length > 0 && (
            <svg
              data-testid="seed-layer"
              width={width}
              height={height}
              viewBox={`0 0 ${width} ${height}`}
              style={{ position: 'absolute', inset: 0, overflow: 'visible', pointerEvents: 'none' }}
            >
              {points.map(([r, c], i) => (
                <g key={i} transform={`translate(${c + 0.5} ${r + 0.5})`}>
                  {/* Sizes divided by scale so markers stay the same size on screen. */}
                  <circle r={4 / view.scale} fill="none" stroke="#000" strokeWidth={3 / view.scale} />
                  <circle r={4 / view.scale} fill="none" stroke="#ffd43b" strokeWidth={1.5 / view.scale} />
                </g>
              ))}
            </svg>
          )}
        </div>
        {loading && (
          <Loader pos="absolute" top="50%" left="50%" style={{ transform: 'translate(-50%,-50%)' }} />
        )}
        {failed && (
          <Text c="red" pos="absolute" top={12} left={12}>
            The display image could not be loaded.
          </Text>
        )}
      </Box>
      <Group justify="space-between" px="sm" py={4} bg="dark.7">
        <Group gap={4}>
          <Tooltip label="Zoom out">
            <ActionIcon variant="subtle" onClick={() => zoomCentre(1 / 1.5)} aria-label="Zoom out">
              −
            </ActionIcon>
          </Tooltip>
          <Tooltip label="Zoom in">
            <ActionIcon variant="subtle" onClick={() => zoomCentre(1.5)} aria-label="Zoom in">
              +
            </ActionIcon>
          </Tooltip>
          <Tooltip label="Fit to window (double-click)">
            <ActionIcon variant="subtle" onClick={fit} aria-label="Fit" w={40}>
              Fit
            </ActionIcon>
          </Tooltip>
          <Tooltip label="One screen pixel per image pixel">
            <ActionIcon variant="subtle" onClick={oneToOne} aria-label="Actual size" w={40}>
              1:1
            </ActionIcon>
          </Tooltip>
          <Text size="xs" c="dimmed" ff="monospace" ml="xs">
            {(view.scale * 100).toFixed(0)}%
          </Text>
        </Group>
        <Text size="xs" c="dimmed" ff="monospace" data-testid="cursor-position">
          {px}
          {um}
        </Text>
      </Group>
    </Box>
  )
}
