import { configure, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { readFileSync } from 'node:fs'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App from '../src/App'
import { setTokenProvider } from '../src/lib/auth'
import type { SearchHit } from '../src/lib/types'
import { answer, type Saved } from './answers'
import { DemoDate } from './today'

configure({ asyncUtilTimeout: 5000 })
const saved = JSON.parse(readFileSync('demo/public/data/saved.json', 'utf8')) as Saved
const ask = (method: string, path: string, body?: unknown) => answer(saved, method, new URL(`http://x/api${path}`), body)
const names = (q: string) => (ask('GET', `/search?q=${encodeURIComponent(q)}`).body as SearchHit[]).map((hit) => hit.name)

beforeEach(() => vi.stubGlobal('Date', DemoDate))
afterEach(() => vi.unstubAllGlobals())

test('a day or a week outside the log is empty', () => {
  expect(ask('GET', '/days/2026-12-30').body).toMatchObject({ day: '2026-12-30', status: 'partial' })
  expect(ask('GET', '/days/2025-03-01').body).toMatchObject({ day: '2025-03-01', status: 'not_logged', meals: [] })
  expect(ask('GET', '/week/2025-W10').body).toMatchObject({ complete_days: 0 })
})

test('a search finds the start of a word, several words, and nothing for a food that is not saved', () => {
  expect(names('salm')).toEqual(names('salmon'))
  expect(names('Salmon')).not.toHaveLength(0)
  for (const name of names('greek yogurt')) expect(name.toLowerCase()).toMatch(/greek.*yogurt|yogurt.*greek/)
  expect(names('greek yogurt')).not.toHaveLength(0)
  expect(names('xyzzy')).toEqual([])
})

test('a food tried on the plate gets its saved answer, in any order and way of writing the amount', () => {
  const [key] = Object.entries(saved.tries).find(([k]) => k.split(',').length > 1)!
  const foods = key.split(',').map((food) => {
    const [, product_id, amount, unit] = /^(\d+):([\d.]+)(\w+)$/.exec(food)!
    return { product_id: Number(product_id), amount: `${amount}${amount!.includes('.') ? '' : '.000'}`, unit }
  })
  expect(ask('POST', '/days/2026-12-30/try', { foods: foods.reverse() })).toEqual({ status: 200, body: saved.tries[key] })
  expect(ask('POST', '/days/2026-12-30/try', { foods: [{ product_id: 1, amount: '7', unit: 'g' }] }).status).toBe(404)
})

test('every change is refused', () => {
  const changes = [['POST', '/meals'], ['POST', '/meals/1/items'], ['POST', '/meals/1/foods'], ['DELETE', '/meal-items/1'],
    ['PUT', '/days/2026-12-29/status'], ['PUT', '/profile'], ['PUT', '/food-rules'], ['PUT', '/weights/2026-12-30'],
    ['POST', '/coach/weeks/2026-W52?regenerate=true'], ['POST', '/coach/reviews/1/feedback'], ['DELETE', '/me/data']]
  for (const [method, path] of changes) {
    const { status, body } = ask(method!, path!, {})
    expect(status).toBe(403)
    expect((body as { detail: string }).detail).toMatch(/demo/)
  }
})

test('the real app runs on the saved answers, and a food cannot be added', async () => {
  vi.stubGlobal('fetch', async (url: URL | string, init?: RequestInit) => {
    const { status, body } = answer(saved, init?.method ?? 'GET', new URL(url), init?.body ? JSON.parse(init.body as string) : undefined)
    return Response.json(body, { status })
  })
  setTokenProvider({ getToken: async () => 'none' })
  render(<App />)
  expect(await screen.findByText(/You are trying this/)).toBeInTheDocument()
  const ideas = await screen.findAllByRole('button', { name: /kcal/, expanded: false })
  await userEvent.click(ideas[0]!)
  await userEvent.click(await screen.findByRole('button', { name: /^Add to/ }))
  expect(await screen.findByText(/Nothing was added: .*demo/)).toBeInTheDocument()
  await userEvent.click(within(screen.getByRole('navigation', { name: 'Primary' })).getByRole('link', { name: 'Week' }))
  await userEvent.click(await screen.findByRole('button', { name: 'Go to last week' }))
  expect(await screen.findByText(/Written by AI from your log on 30 December/)).toBeInTheDocument()
}, 20_000)
