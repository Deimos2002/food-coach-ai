import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import type { PlateSlice } from '../../lib/types'
import { DayPlate } from './Plate'
import { dishOf, slicePaths } from './plateGeometry'

const slice = (name: string | null, share: string, more: Partial<PlateSlice> = {}): PlateSlice =>
  ({ name, family: 'veg', group: 'fruit_veg', lower: '100', upper: '100', share, foods: 1, fresh: false, ...more })

it('cuts the plate by weight and names only the slices with room', () => {
  const [half, thin] = slicePaths({ fill: '1', slices: [slice('Apple', '0.95'), slice('Radish', '0.05')] })
  expect(half!.label).toBe('Apple')
  expect(thin!.label).toBeNull()
  expect(half!.d).toMatch(/^M0 0L0.00 -102.00A102 102 0 1 1/)
  expect(slicePaths({ fill: '0.5', slices: [slice('Apple', '1')] })[0]!.d).toContain('A51 51')
  expect(slicePaths({ fill: '1', slices: [slice('A very long name of a dish', '1')] })[0]!.label).toBeNull()
})

it('reads out as a list, with ranges, small foods and what is only being tried', async () => {
  render(<DayPlate plate={{ fill: '0.8', slices: [
    slice('Rice', '0.5', { lower: '150', upper: '210' }), slice(null, '0.2', { foods: 4, lower: '60', upper: '60' }), slice('Salmon', '0.3', { fresh: true }),
  ] }} />)
  const plate = screen.getByRole('img', { name: 'Your plate by weight: Rice, 150 to 210 g; 4 small foods, 60 g; Salmon, 100 g, being tried' })
  await userEvent.setup().hover(plate.querySelectorAll('path[data-slice]')[0]!)
  expect(screen.getByText('150 to 210 g')).toBeInTheDocument()
})

it('an empty day is an empty plate', () => {
  render(<DayPlate plate={{ fill: '0', slices: [] }} />)
  expect(screen.getByRole('img', { name: 'An empty plate' })).toHaveTextContent('Nothing yet')
})

it('a day of drinks is not a day without a log', () => {
  const drink = { item_id: 1, name: 'Orange juice, pure juice', group: 'juice', quantity: { kind: 'recorded', value: '250', lower: null, upper: null, unit: 'ml', source: 'weighed' } }
  const meal = (items: object[]) => [{ meal_id: 1, meal_type: 'breakfast', skipped: false, items }] as never
  const { rerender } = render(<DayPlate plate={{ fill: '0', slices: [] }} meals={meal([drink])} />)
  expect(screen.getByRole('img')).toHaveTextContent('Only drinks logged')
  expect(screen.getByText('Solid food by weight. Drinks: Orange juice, 250 ml.')).toBeInTheDocument()
  rerender(<DayPlate plate={{ fill: '0', slices: [] }} meals={meal([drink, { ...drink, name: 'Broth', group: 'dish' }])} />)
  expect(screen.getByRole('img')).toHaveTextContent('No solid food yet')
})

it('an idea alone is its own small plate', () => {
  const dish = dishOf({ fill: '1', slices: [slice('Rice', '0.5'), slice('Salmon', '0.3', { fresh: true, lower: '130' }), slice('Lentil', '0.2', { fresh: true, lower: '390' })] })
  expect(dish.slices.map((s) => [s.name, s.fresh])).toEqual([['Salmon', false], ['Lentil', false]])
  expect(dish.slices.map((s) => Number(s.share).toFixed(2))).toEqual(['0.60', '0.40'])
  expect(Number(dish.fill)).toBe(1)
})

it('leaves out a name that would be written over another', () => {
  // Two large slices whose names meet at the top of the plate.
  const slice = (name: string, share: string) => ({ name, share, family: 'rest' as const, group: null, lower: '100', upper: '100', foods: 1, fresh: false })
  const names = (slices: ReturnType<typeof slice>[]) => slicePaths({ fill: '0.8', slices }).map((x) => x.label)
  expect(names([slice('Epinard', '0.12'), slice('Riz', '0.76'), slice('Escalope panée', '0.12')])).toEqual(['Epinard', 'Riz', null])
  expect(names([slice('Epinard', '0.3'), slice('Riz', '0.4'), slice('Pomme', '0.3')])).toEqual(['Epinard', 'Riz', 'Pomme'])
})
