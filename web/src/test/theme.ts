/** jsdom has no matchMedia: a phone whose light or dark setting a test can change. */
let dark = false
const listeners = new Set<() => void>()

export function phonePrefersDark(value: boolean) {
  dark = value
  listeners.forEach((tell) => tell())
}

window.matchMedia = ((query: string) => ({
  media: query,
  get matches() { return query.includes('dark') && dark },
  addEventListener: (_: string, listener: () => void) => listeners.add(listener),
  removeEventListener: (_: string, listener: () => void) => listeners.delete(listener),
})) as unknown as typeof window.matchMedia
