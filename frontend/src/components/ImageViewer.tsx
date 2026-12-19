import { ActionIcon, Box, Loader, Text, Tooltip } from '@mantine/core'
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
  // Active touch/mouse pointers, for two-finger pinch zoom.
  const pointers = useRef(new Map<number, { x: number; y: number }>())
  const pinch = useRef<number | null>(null)
  // Until the user zooms or pans, keep the image fitted as the pane changes size.
  const moved = useRef(false)

  const fit = useCallback(() => {
    const box = boxRef.current
    if (box && box.clientWidth > 0 && box.clientHeight > 0) {
      moved.current = false
      setView(fitViewport(width, height, box.clientWidth, box.clientHeight))
    }
  }, [width, height])

  useLayoutEffect(fit, [fit])

  useEffect(() => {
    const box = boxRef.current
    if (!box) return
    const ro = new ResizeObserver(() => {
      if (!moved.current) fit()
    })
    ro.observe(box)
    return () => ro.disconnect()
  }, [fit])

  // Wheel listener must be non-passive to prevent page scroll.
  useEffect(() => {
    const box = boxRef.current
    if (!box) return
    const onWheel = (e: WheelEvent) => {
      e.preventDefault()
      const r = box.getBoundingClientRect()
      const factor = Math.exp(-e.deltaY * 0.0015)
      moved.current = true
      setView((v) => zoomAt(v, factor, e.clientX - r.left, e.clientY - r.top))
    }
    box.addEventListener('wheel', onWheel, { passive: false })
    return () => box.removeEventListener('wheel', onWheel)
  }, [])

  const onPointerDown = (e: React.PointerEvent) => {
    ;(e.target as Element).setPointerCapture(e.pointerId)
    pointers.current.set(e.pointerId, { x: e.clientX, y: e.clientY })
    if (pointers.current.size === 2) {
      // Second finger down: switch from panning to pinching.
      const [a, b] = [...pointers.current.values()]
      pinch.current = Math.hypot(a.x - b.x, a.y - b.y)
      drag.current = null
      return
    }
    drag.current = { x: e.clientX, y: e.clientY, vx: view.x, vy: view.y }
    setDragging(true)
  }
  const onPointerMove = (e: React.PointerEvent) => {
    const r = boxRef.current!.getBoundingClientRect()
    if (pointers.current.has(e.pointerId)) pointers.current.set(e.pointerId, { x: e.clientX, y: e.clientY })
    if (pointers.current.size === 2 && pinch.current) {
      const [a, b] = [...pointers.current.values()]
      const dist = Math.hypot(a.x - b.x, a.y - b.y)
      const factor = dist / pinch.current
      pinch.current = dist
      moved.current = true
      setView((v) => zoomAt(v, factor, (a.x + b.x) / 2 - r.left, (a.y + b.y) / 2 - r.top))
      return
    }
    const p = screenToImage(view, e.clientX - r.left, e.clientY - r.top)
    setCursor(p.u >= 0 && p.v >= 0 && p.u < width && p.v < height ? p : null)
    const d = drag.current
    if (d) {
      if (Math.hypot(e.clientX - d.x, e.clientY - d.y) > 3) moved.current = true
      setView((v) => ({ ...v, x: d.vx + e.clientX - d.x, y: d.vy + e.clientY - d.y }))
    }
  }
  const onPointerUp = (e: React.PointerEvent) => {
    pointers.current.delete(e.pointerId)
    if (pointers.current.size < 2) pinch.current = null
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
    moved.current = true
    setView((v) => zoomAt(v, factor, box.clientWidth / 2, box.clientHeight / 2))
  }
  const oneToOne = () => {
    const box = boxRef.current!
    moved.current = true
    setView({ scale: 1, x: (box.clientWidth - width) / 2, y: (box.clientHeight - height) / 2 })
  }

  const px = cursor ? `x ${Math.floor(cursor.u)}, y ${Math.floor(cursor.v)} px` : ''
  const um =
    cursor && calibration.is_calibrated
      ? `, ${(cursor.u * calibration.pixel_size_x!).toFixed(2)}, ${(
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
      <div className="bi-hud" role="toolbar" aria-label="Zoom">
        <Tooltip label="Zoom out">
          <ActionIcon variant="subtle" color="gray" radius="xl" onClick={() => zoomCentre(1 / 1.5)} aria-label="Zoom out">
            <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden>
              <path d="M3 7h8" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
            </svg>
          </ActionIcon>
        </Tooltip>
        <span className="bi-hud-text" aria-live="polite">
          {(view.scale * 100).toFixed(0)}%
        </span>
        <Tooltip label="Zoom in">
          <ActionIcon variant="subtle" color="gray" radius="xl" onClick={() => zoomCentre(1.5)} aria-label="Zoom in">
            <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden>
              <path d="M3 7h8M7 3v8" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
            </svg>
          </ActionIcon>
        </Tooltip>
        <Tooltip label="Fit to window (double-click the image)">
          <ActionIcon variant="subtle" color="gray" radius="xl" onClick={fit} aria-label="Fit" w={40}>
            <Text size="xs" fw={600}>
              Fit
            </Text>
          </ActionIcon>
        </Tooltip>
        <Tooltip label="Actual size: one screen pixel per image pixel">
          <ActionIcon variant="subtle" color="gray" radius="xl" onClick={oneToOne} aria-label="Actual size" w={40}>
            <Text size="xs" fw={600}>
              1:1
            </Text>
          </ActionIcon>
        </Tooltip>
      </div>
      <div className="bi-cursor bi-hide-phone" data-testid="cursor-position">
        {px}
        {um}
      </div>
    </Box>
  )
}
