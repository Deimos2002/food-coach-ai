import type { AddItemPayload, SearchHit } from '../src/lib/types'

/** What backend/evals/demo/record.py kept of the real app's answers. */
export interface Saved {
  /** By the address asked. */
  answers: Record<string, unknown>
  searches: Record<string, SearchHit[]>
  /** What was read in a typed sentence. */
  sentences: Record<string, unknown>
  /** Today with the foods tried on it. */
  tries: Record<string, unknown>
}

const LOCKED = 'This demo is locked, so nothing you change is saved.'
const stem = (word: string) => word.replace(/e?s$/, '')
const plain = (text: string) => text.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase().trim()
const nameOf = (hit: SearchHit) => plain(`${hit.name} ${hit.name_en ?? ''} ${hit.type === 'meal' ? '' : hit.brand ?? ''}`)
const codeOf = (hit: SearchHit) => hit.type === 'meal' ? `meal-${hit.template_id}` : String(hit.product_id)
const allHits = ({ searches }: Saved) => [...new Map(Object.values(searches).flat().map((hit) => [codeOf(hit), hit])).values()]

/** The saved search, else the first one that starts like it, else the saved foods with all its words. */
function find(saved: Saved, typed: string): SearchHit[] {
  const q = plain(typed)
  const key = Object.keys(saved.searches).find((x) => plain(x) === q) ?? Object.keys(saved.searches).find((x) => plain(x).startsWith(q))
  if (key !== undefined) return saved.searches[key]!
  const words = q.split(/[\s,]+/)
  return allHits(saved).filter((hit) => words.every((word) => nameOf(hit).includes(stem(word)))).slice(0, 25)
}

/** The same key as in record.py. */
const keyOf = (foods: AddItemPayload[]) => foods.map((x) => `${x.product_id}:${Number(x.amount)}${x.unit}`).sort().join(',')

/** Answers a request of the app from what was saved; every change is refused. */
export function answer(saved: Saved, method: string, url: URL, body?: unknown): { status: number; body: unknown } {
  const ok = (found: unknown) => ({ status: 200, body: found })
  const no = (status: number, detail: string) => ({ status, body: { detail } })
  const path = url.pathname.replace(/^\/api/, '')
  if (method === 'GET') {
    if (path === '/search') return ok(find(saved, url.searchParams.get('q') ?? ''))
    const known = saved.answers[path + url.search]
    if (known !== undefined) return ok(known)
    const day = /^\/days\/(.+)$/.exec(path)?.[1]
    if (day) return ok({ ...saved.answers['/days/2026-11-02'] as object, day })
    if (/^\/week\//.test(path)) return ok(saved.answers['/week/2026-W45'])
    return no(404, 'This is not part of the demo.')
  }
  if (path === '/parse') return ok(saved.sentences[(body as { text: string }).text.toLowerCase()] ?? [])
  if (/^\/days\/[^/]+\/try$/.test(path)) {
    const tried = saved.tries[keyOf((body as { foods: AddItemPayload[] }).foods)]
    return tried === undefined ? no(404, 'This amount is not part of the demo.') : ok(tried)
  }
  if (path.startsWith('/scan/')) {
    const hit = allHits(saved).find((x) => x.type !== 'meal' && x.barcode === path.slice(6))
    return hit ? ok(hit) : no(422, 'This product is not part of the demo.')
  }
  if (path.startsWith('/coach/weeks/')) return no(403, 'The coach does not run in this demo: its notes were written by the AI once, and saved.')
  return no(403, LOCKED)
}
