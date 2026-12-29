import { expect, it } from 'vitest'
import { texture } from './texture'

it('draws each kind of food its own way, in both languages', () => {
  expect(texture('fruit_veg', 'Spinach, raw')).toBe('leaf')
  expect(texture('fruit_veg', 'Épinard, cuit')).toBe('leaf')
  expect(texture('fruit_veg', 'French bean, cooked')).toBe('sticks')
  expect(texture('fruit_veg', 'Tomate, crue')).toBe('half')
  expect(texture('fruit_veg', 'Banana')).toBe('coins')
  expect(texture('pulses', 'Lentil')).toBe('dots')
  expect(texture('starch', 'Rice')).toBe('grain')
  expect(texture('oily_fish', 'Salmon')).toBe('lines')
  expect(texture(null, 'Something')).toBe('crumb')
})
