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

it('an idea alone is its own small plate', () => {
  const dish = dishOf({ fill: '1', slices: [slice('Rice', '0.5'), slice('Salmon', '0.3', { fresh: true, lower: '130' }), slice('Lentil', '0.2', { fresh: true, lower: '390' })] })
  expect(dish.slices.map((s) => [s.name, s.fresh])).toEqual([['Salmon', false], ['Lentil', false]])
  expect(dish.slices.map((s) => Number(s.share).toFixed(2))).toEqual(['0.60', '0.40'])
  expect(Number(dish.fill)).toBe(1)
})
