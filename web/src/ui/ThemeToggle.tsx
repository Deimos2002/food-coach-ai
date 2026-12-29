import { useEffect, useState, useSyncExternalStore } from 'react'

type Theme = 'light' | 'dark'

/** A new name on purpose: the old one was saved as dark without anyone choosing it. */
const KEY = 'foodcoach-look'
const COLOR = { light: '#fffdfb', dark: '#1b1413' }

const phone = () => window.matchMedia('(prefers-color-scheme: dark)')
const onPhoneChange = (tell: () => void) => {
  const query = phone()
  query.addEventListener('change', tell)
  return () => query.removeEventListener('change', tell)
}

function savedTheme(): Theme | null {
  try {
    const saved = localStorage.getItem(KEY)
    return saved === 'light' || saved === 'dark' ? saved : null
  } catch { return null /* Browser storage can be disabled. */ }
}

/** Light or dark follows the phone; the switch overrides it. */
export function ThemeToggle() {
  const system: Theme = useSyncExternalStore(onPhoneChange, () => phone().matches) ? 'dark' : 'light'
  const [chosen, setChosen] = useState(savedTheme)
  const theme = chosen ?? system
  useEffect(() => {
    if (chosen) document.documentElement.dataset.theme = chosen
    else delete document.documentElement.dataset.theme
    document.querySelectorAll('meta[name="theme-color"]').forEach((meta) => meta.setAttribute('content', COLOR[theme]))
    try {
      if (chosen) localStorage.setItem(KEY, chosen)
      else localStorage.removeItem(KEY)
    } catch { /* Switching still works without persistence. */ }
  }, [chosen, theme])

  const next = theme === 'dark' ? 'light' : 'dark'
  return <button className="theme-toggle" type="button" aria-label="Dark mode" title={`Switch to ${next}`} aria-pressed={theme === 'dark'} onClick={() => setChosen(next === system ? null : next)}>
    <svg aria-hidden="true" viewBox="0 0 24 24">
      {theme === 'dark' ? <path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z" /> : <><circle cx="12" cy="12" r="4" /><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5" /></>}
    </svg>
  </button>
}
