import { Button, Group, Paper, Progress, Text, Title } from '@mantine/core'
import { type ReactNode, useEffect, useLayoutEffect, useState } from 'react'
import { markDone } from '../tour'

/**
 * A first-use guided tour.
 *
 * Each step points at one element of the app (found by its data-tour or
 * data-testid attribute), dims the rest of the screen around it and explains
 * what it is for. Some steps wait for the user to do something (load an image,
 * run an analysis) and offer a button that does it for them.
 */
export interface TourStep {
  /** data-tour or data-testid of the element to point at; none centres the card. */
  target?: string
  title: string
  body: ReactNode
  /** Runs once when the step opens (switch a tab, for example). */
  onEnter?: () => void
  /** When given, Next is disabled until this is true. */
  ready?: boolean
  /** What the user has to do before Next unlocks. */
  waitHint?: string
  /** A button that does the step's action for the user. */
  action?: { label: string; run: () => void; busy?: boolean }
}

function findTarget(name?: string): HTMLElement | null {
  if (!name) return null
  return document.querySelector<HTMLElement>(`[data-tour="${name}"], [data-testid="${name}"]`)
}

const PAD = 6
const CARD_W = 380

export function Tour({ steps, onClose }: { steps: TourStep[]; onClose: () => void }) {
  const [index, setIndex] = useState(0)
  const [rect, setRect] = useState<DOMRect | null>(null)
  const [view, setView] = useState({ w: window.innerWidth, h: window.innerHeight })
  const step = steps[index]
  const last = index === steps.length - 1

  // Run the step's onEnter once, then bring its target into view.
  useEffect(() => {
    step.onEnter?.()
    const t = window.setTimeout(() => findTarget(step.target)?.scrollIntoView({ block: 'nearest', inline: 'nearest' }), 80)
    return () => window.clearTimeout(t)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [index])

  // Follow the target as the layout changes (panels open, images load).
  useLayoutEffect(() => {
    let frame = 0
    const tick = () => {
      const el = findTarget(step.target)
      const r = el?.getBoundingClientRect() ?? null
      setRect((old) =>
        old && r && old.x === r.x && old.y === r.y && old.width === r.width && old.height === r.height ? old : r,
      )
      setView((v) => (v.w === window.innerWidth && v.h === window.innerHeight ? v : { w: window.innerWidth, h: window.innerHeight }))
      frame = window.setTimeout(tick, 200)
    }
    tick()
    return () => window.clearTimeout(frame)
  }, [step.target])

  const finish = () => {
    markDone()
    onClose()
  }

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') finish()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  const blocked = step.ready === false
  const visible = rect && rect.width > 0 && rect.height > 0 ? rect : null

  // Card placement: beside the target where there is room, else above or below it,
  // else (and on narrow screens) at the bottom of the screen.
  const narrow = view.w < 700
  const cardStyle: React.CSSProperties = { position: 'fixed', zIndex: 1001, width: Math.min(CARD_W, view.w - 24) }
  if (!visible) {
    Object.assign(cardStyle, { left: '50%', top: '50%', transform: 'translate(-50%, -50%)' })
  } else if (narrow) {
    const targetLow = visible.top + visible.height / 2 > view.h / 2
    Object.assign(cardStyle, { left: 12, right: 12, width: 'auto', [targetLow ? 'top' : 'bottom']: 12 })
  } else if (visible.left - CARD_W - 24 > 0) {
    Object.assign(cardStyle, { left: visible.left - CARD_W - 16, top: clampTop(visible.top, view.h) })
  } else if (visible.right + CARD_W + 24 < view.w) {
    Object.assign(cardStyle, { left: visible.right + 16, top: clampTop(visible.top, view.h) })
  } else if (visible.bottom + 260 < view.h) {
    Object.assign(cardStyle, { left: clampLeft(visible.left, view.w), top: visible.bottom + 12 })
  } else {
    Object.assign(cardStyle, { left: clampLeft(visible.left, view.w), bottom: view.h - visible.top + 12 })
  }

  return (
    <>
      {/* The spotlight is a ring around the target whose huge shadow dims the rest.
          It ignores the pointer, so the user can still use the highlighted control. */}
      <div
        data-testid="tour-spotlight"
        style={{
          position: 'fixed',
          zIndex: 1000,
          pointerEvents: 'none',
          borderRadius: 8,
          transition: 'all 200ms ease',
          ...(visible
            ? {
                left: visible.left - PAD,
                top: visible.top - PAD,
                width: visible.width + 2 * PAD,
                height: visible.height + 2 * PAD,
                boxShadow: '0 0 0 2px var(--mantine-color-cyan-4), 0 0 0 9999px rgba(0,0,0,0.55)',
              }
            : { inset: 0, background: 'rgba(0,0,0,0.55)' }),
        }}
      />
      <Paper shadow="xl" p="md" withBorder style={cardStyle} data-testid="tour-card" role="dialog" aria-label="Tutorial">
        <Group justify="space-between" mb={6} wrap="nowrap">
          <Text size="xs" c="dimmed">
            Step {index + 1} of {steps.length}
          </Text>
          <Button size="compact-xs" variant="subtle" color="gray" onClick={finish} data-testid="tour-skip">
            {last ? 'Close' : 'Skip tutorial'}
          </Button>
        </Group>
        <Progress value={((index + 1) / steps.length) * 100} size="xs" mb="sm" />
        <Title order={5} mb={6}>
          {step.title}
        </Title>
        <Text size="sm" component="div" style={{ lineHeight: 1.5 }}>
          {step.body}
        </Text>
        {blocked && step.waitHint && (
          <Text size="xs" c="cyan.3" mt="sm" data-testid="tour-wait">
            {step.waitHint}
          </Text>
        )}
        <Group justify="space-between" mt="md" wrap="nowrap">
          <Button size="xs" variant="default" disabled={index === 0} onClick={() => setIndex(index - 1)} data-testid="tour-back">
            Back
          </Button>
          <Group gap="xs" wrap="nowrap">
            {step.action && (blocked || step.action.busy) && (
              <Button size="xs" variant="light" loading={step.action.busy} onClick={step.action.run} data-testid="tour-action">
                {step.action.label}
              </Button>
            )}
            <Button
              size="xs"
              disabled={blocked}
              onClick={() => (last ? finish() : setIndex(index + 1))}
              data-testid="tour-next"
            >
              {last ? 'Finish' : 'Next'}
            </Button>
          </Group>
        </Group>
      </Paper>
    </>
  )
}

function clampTop(top: number, h: number) {
  return Math.max(12, Math.min(top, h - 320))
}

function clampLeft(left: number, w: number) {
  return Math.max(12, Math.min(left, w - CARD_W - 12))
}
