import { beforeEach, describe, expect, it } from 'vitest'
import { markDone, TOUR_DONE_KEY, tourWasDone } from './tour'

// vitest runs in node here, so give the module a minimal in-memory localStorage.
const store = new Map<string, string>()
globalThis.localStorage = {
  getItem: (k: string) => store.get(k) ?? null,
  setItem: (k: string, v: string) => void store.set(k, v),
  clear: () => store.clear(),
} as unknown as Storage

describe('first-use tutorial flag', () => {
  beforeEach(() => localStorage.clear())
  it('shows the tour until it is finished or skipped', () => {
    expect(tourWasDone()).toBe(false)
    markDone()
    expect(localStorage.getItem(TOUR_DONE_KEY)).toBe('1')
    expect(tourWasDone()).toBe(true)
  })
})
