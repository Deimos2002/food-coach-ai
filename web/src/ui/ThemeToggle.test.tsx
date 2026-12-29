import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { phonePrefersDark } from '../test/theme'
import { ThemeToggle } from './ThemeToggle'

const root = document.documentElement
const toggle = () => screen.getByRole('button', { name: 'Dark mode' })
beforeEach(() => { localStorage.clear(); delete root.dataset.theme })
afterEach(() => { cleanup(); vi.restoreAllMocks(); phonePrefersDark(false) })

it('follows the phone until it is told otherwise', () => {
  render(<ThemeToggle />)
  expect(toggle()).toHaveAttribute('aria-pressed', 'false')
  act(() => phonePrefersDark(true))
  expect(toggle()).toHaveAttribute('aria-pressed', 'true')
  expect(root.dataset.theme).toBeUndefined()
  expect(localStorage).toHaveLength(0)
})

it('remembers a choice, and forgets it when it matches the phone again', () => {
  const { unmount } = render(<ThemeToggle />)
  fireEvent.click(toggle())
  expect(root.dataset.theme).toBe('dark')
  unmount()
  render(<ThemeToggle />)
  expect(toggle()).toHaveAttribute('aria-pressed', 'true')
  fireEvent.click(toggle())
  expect(root.dataset.theme).toBeUndefined()
  expect(localStorage).toHaveLength(0)
})

it('ignores the dark mode the old app saved without being asked', () => {
  localStorage.setItem('foodcoach-theme', 'dark')
  render(<ThemeToggle />)
  expect(toggle()).toHaveAttribute('aria-pressed', 'false')
})

it('still switches when browser storage is unavailable', () => {
  for (const method of ['getItem', 'setItem', 'removeItem'] as const) vi.spyOn(Storage.prototype, method).mockImplementation(() => { throw Error('blocked') })
  render(<ThemeToggle />)
  fireEvent.click(toggle())
  expect(root.dataset.theme).toBe('dark')
})

it('matches the browser bar to a chosen theme', () => {
  const meta = document.createElement('meta')
  meta.name = 'theme-color'
  document.head.append(meta)
  render(<ThemeToggle />)
  expect(meta.content).toBe('#fffdfb')
  fireEvent.click(toggle())
  expect(meta.content).toBe('#1b1413')
  meta.remove()
})
