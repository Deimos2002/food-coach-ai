import { screen } from '@testing-library/react'
import { expect, it } from 'vitest'
import { renderWithProviders } from '../../test/render'
import { emptyDay } from '../../test/handlers'
import { DaySummary } from './DaySummary'

const summary = () => screen.getByRole('region', { name: 'Daily summary' })

it('summary shows energy and three macros against targets', () => {
  const nutrients = emptyDay('2026-10-13').nutrients
  nutrients.energy_kcal.recorded = { lower: '650', upper: '650' }
  nutrients.protein.recorded = { lower: '42', upper: '42' }
  renderWithProviders(<DaySummary day="2026-10-13" bars={[]} nutrients={nutrients} targets={{ kcal: 2100, maintenance_kcal: 2400, protein_g: 120 }} />)
  expect(summary()).toHaveTextContent(/^650of 2\s100 kcal/)
  expect(summary()).toHaveTextContent('Protein42 of 120 g')
  expect(summary()).toHaveTextContent('Carbs0 gFat0 g')
})

it('summary without targets prompts to set them', () => {
  renderWithProviders(<DaySummary day="2026-10-13" bars={[]} nutrients={emptyDay('2026-10-13').nutrients} />)
  expect(screen.getByRole('link', { name: 'Set your targets' })).toHaveAttribute('href', '/me')
})

it('a food without an energy value makes the total a lower bound', () => {
  const nutrients = emptyDay('2026-10-13').nutrients
  nutrients.energy_kcal.recorded = { lower: '650', upper: '650' }
  nutrients.energy_kcal.unresolved = ['Sauce']
  renderWithProviders(<DaySummary day="2026-10-13" bars={[]} nutrients={nutrients} targets={{ kcal: 2100, maintenance_kcal: 2400, protein_g: 120 }} />)
  expect(screen.getByText('≥ 650')).toBeInTheDocument()
})

it('summary rounds fractional energy and macros for readable display', () => {
  const nutrients = emptyDay('2026-10-13').nutrients
  nutrients.energy_kcal.recorded = { lower: '694.99936', upper: '694.99936' }
  nutrients.protein.recorded = { lower: '62.10016', upper: '62.10016' }
  renderWithProviders(<DaySummary day="2026-10-13" bars={[]} nutrients={nutrients} />)
  expect(screen.getByText('695')).toBeInTheDocument()
  expect(summary()).toHaveTextContent('Protein62,1 g')
})
