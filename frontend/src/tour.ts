// Remembers in this browser whether the first-use tutorial has been finished or skipped.
export const TOUR_DONE_KEY = 'bioimage.tour.v1.done'

export function tourWasDone(): boolean {
  try {
    return localStorage.getItem(TOUR_DONE_KEY) === '1'
  } catch {
    return false
  }
}

export function markDone() {
  try {
    localStorage.setItem(TOUR_DONE_KEY, '1')
  } catch {
    /* private mode: the tour simply shows again next time */
  }
}

