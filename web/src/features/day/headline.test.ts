import { expect, it } from 'vitest'
import { goalLines } from '../../test/handlers'
import { headline } from './headline'

const say = (...args: Parameters<typeof headline>) => headline(...args).replaceAll('\u00a0', ' ')
const met = { status: 'met', left: '0' } as const
const reached = { fruit_veg: met, fibre: met, protein: met }

it('names at most two goals still to reach', () => {
  expect(say(goalLines({ fruit_veg: { left: '45' }, fibre: { left: '14' } }), { logged: true })).toBe('45 g of fruit or veg and 14 g of fibre to go.')
  expect(say(goalLines({ ...reached, protein: { left: '30' } }), { logged: true })).toBe('30 g of protein to go.')
})

it('says "up to" when the log does not prove the gap', () => {
  expect(say(goalLines({ fruit_veg: { left: '45', sure: false }, fibre: { left: '14', sure: false } }), { logged: true })).toBe('Up to 45 g of fruit or veg and 14 g of fibre to go.')
  expect(say(goalLines({ fruit_veg: { left: '45' }, fibre: { left: '14', sure: false } }), { logged: true })).toBe('45 g of fruit or veg and up to 14 g of fibre to go.')
})

it('puts a passed limit first', () => {
  expect(say(goalLines({ fruit_veg: { left: '45' }, salt: { status: 'over' } }), { logged: true })).toBe('Salt is over the limit. 45 g of fruit or veg to go.')
  expect(say(goalLines({ ...reached, sugars: { status: 'over' }, salt: { status: 'over' } }), { logged: true })).toBe('Sugars and salt are over the limit.')
})

it('claims a goal only once the log proves it', () => {
  expect(say(goalLines(reached), { logged: true })).toBe('Fruit, veg, fibre and protein: all reached.')
  expect(say(goalLines({ ...reached, fibre: { left: '1' } }), { logged: true })).toBe('Fruit, veg, fibre and protein: as good as reached.')
  expect(say(goalLines({ ...reached, protein: { target: null, left: null, sure: false } }), { logged: true })).toBe('Fruit, veg and fibre: all reached.')
})

it('says what a past day reached', () => {
  expect(say(goalLines({ fibre: met, protein: met, salt: { status: 'over' } }), { logged: true, past: 'Friday' })).toBe('Friday reached fibre and protein. Salt was over the limit.')
  expect(say(goalLines({ fruit_veg: { left: '45' }, fibre: { left: '14', sure: false } }), { logged: true, past: 'Friday' })).toBe('Friday ended 45 g of fruit or veg and up to 14 g of fibre short.')
  expect(say(goalLines(), { logged: false, past: 'Friday' })).toBe('Nothing logged on Friday.')
})

it('shows what an idea would leave', () => {
  expect(say(goalLines(), { logged: false })).toBe('Nothing logged yet.')
  expect(say(goalLines({ fruit_veg: met, protein: met, fibre: { left: '6' } }), { logged: false, trying: 'dinner' })).toBe('With this dinner: 6 g of fibre to go.')
  expect(say(goalLines(reached), { logged: true, trying: 'snack' })).toBe('This snack would cover all that is left.')
  expect(say(goalLines({ ...reached, salt: { status: 'over' } }), { logged: true, trying: 'dinner' })).toBe('With this dinner, salt is over the limit.')
})
