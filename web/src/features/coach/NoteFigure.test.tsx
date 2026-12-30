import { render, screen, within } from '@testing-library/react'
import { expect, it } from 'vitest'
import { drinkFigure, fishFigure, proteinFigure } from './fixtures'
import { NoteFigure } from './NoteFigure'

const days = (row: HTMLElement) => [...row.querySelectorAll('[data-day]')].map((x) => x.getAttribute('data-day')).join(' ')
const rowsOf = (figure: HTMLElement) => [...figure.querySelectorAll<HTMLElement>('[data-row]')]

it('draws the drinks of the week, and the same meal with the step taken', () => {
  render(<NoteFigure figure={drinkFigure} />)
  const figure = screen.getByRole('figure', { name: 'juice: Lunch on 7 days, Dinner on 7 days. Dinner, next week: water, on any 3 days.' })
  const rows = rowsOf(figure)
  expect(rows.map((x) => x.dataset.row)).toEqual(['Lunch', 'Dinner', 'Dinner, next week'])
  expect(days(rows[1]!)).toBe('was was was was was was was')
  expect(days(rows[2]!)).toBe('new was new was new was was')
  expect(within(figure).getByText('water, on any 3 days')).toBeInTheDocument()
})

it('changes only the days that had the drink', () => {
  render(<NoteFigure figure={{ ...drinkFigure, rows: [{ label: 'Dinner', days: [0, 0, 0, 0, 1, 1, 1] }], next: { label: 'Dinner, next week', row: 'Dinner', days: 1 } }} />)
  expect(days(rowsOf(screen.getByRole('figure'))[1]!)).toBe('none none none none new was was')
  expect(screen.getByText('water, on any 1 day')).toBeInTheDocument()
})

it('says no "any" when every one of them changes', () => {
  render(<NoteFigure figure={{ ...drinkFigure, next: { label: 'Dinner, next week', row: 'Dinner', days: 7 } }} />)
  expect(screen.getByText('water, every time')).toBeInTheDocument()
})

it('draws the days a food was eaten, and next week with the step added', () => {
  render(<NoteFigure figure={fishFigure} />)
  const rows = rowsOf(screen.getByRole('figure', { name: 'fish: This week on 1 day. Next week: on any 2 days.' }))
  expect(days(rows[0]!)).toBe('none was none none none none none')
  expect(days(rows[1]!).split(' ').filter((x) => x !== 'none').sort()).toEqual(['new', 'was'])
})

it('draws what each meal brings, and where the step goes', () => {
  render(<NoteFigure figure={proteinFigure} />)
  const figure = screen.getByRole('figure', { name: 'protein, a day' })
  expect(within(figure).getAllByRole('listitem').map((x) => x.textContent)).toEqual(['Breakfast the step goes here 18 g', 'Lunch 41 g', 'Dinner 36 g'])
})
