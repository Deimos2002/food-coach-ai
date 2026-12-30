import { expect, it } from 'vitest'
import { guideLine as line } from './fixtures'
import { weekSentence } from './weekSentence'

const now = { logged: true, past: false }
const past = { logged: true, past: true }

it.each([
  [{ fish: '0', oily: '0', pulses: '0' }, 'Still to plan: two fish, one of them oily, and two dishes of beans.'],
  [{ fish: '1', oily: '0', pulses: '1' }, 'Still to plan: one oily fish and one dish of beans.'],
  [{ fish: '1', oily: '1', pulses: '2' }, 'Still to plan: one more fish.'],
  [{ fish: '2', oily: '0', pulses: '1' }, 'Still to plan: one oily fish and one dish of beans.'],
  [{ fish: '2', oily: '1', pulses: '3' }, 'Fish and beans are done for the week.'],
])('says what is left to plan: %o', ({ fish, oily, pulses }, text) => {
  expect(weekSentence([line('pulses', { lower: pulses }), line('fish', { lower: fish }), line('oily_fish', { lower: oily, target: '1' })], now)).toBe(text)
})

it('says a passed limit first', () => {
  const lines = [line('pulses', { lower: '1' }), line('fish', { lower: '2' }), line('oily_fish', { lower: '1', target: '1' }),
    line('sugary_drinks', { kind: 'limit', status: 'over' }), line('red_meat', { kind: 'limit', status: 'within' })]
  expect(weekSentence(lines, now)).toBe('Sweet drinks are over the limit. Still to plan: one dish of beans.')
})

it('drinks are told by the day', () => {
  const drinks = (days_over: number) => line('sugary_drinks', { kind: 'limit', status: 'over', days_over })
  const done = [line('pulses', { lower: '2' }), line('fish', { lower: '2' }), line('oily_fish', { lower: '1', target: '1' })]
  expect(weekSentence([...done, drinks(1)], now)).toBe('More than a glass of sweet drinks on 1 day. Fish and beans are done for the week.')
  expect(weekSentence([...done, drinks(3), line('red_meat', { kind: 'limit', status: 'over' })], now))
    .toBe('Red meat is over the limit. More than a glass of sweet drinks on 3 days. Fish and beans are done for the week.')
})

it('a past week says what was reached, and only what the log proves', () => {
  const met = [line('fruit_veg', { status: 'met' }), line('pulses', { status: 'met' }), line('fish', { status: 'met' })]
  expect(weekSentence([...met, line('oily_fish', { status: 'not_met' }), line('nuts', { status: 'not_met' })], past)).toBe('2 of 4 food goals reached.')
  expect(weekSentence([...met, line('nuts', { status: 'open' })], past)).toBe('At least 3 of 4 food goals reached.')
  expect(weekSentence([...met, line('red_meat', { kind: 'limit', status: 'over' })], past)).toBe('All 3 food goals reached. Red meat went over the limit.')
  expect(weekSentence([line('nuts', { status: 'not_met' })], past)).toBe('No food goal reached.')
  expect(weekSentence([line('nuts', { status: 'open' })], past)).toBe('Too little was logged to say.')
})

it('claims nothing about a week with nothing in it', () => {
  expect(weekSentence([line('pulses')], { logged: false, past: false })).toBe('Nothing logged this week yet.')
  expect(weekSentence([line('pulses')], { logged: false, past: true })).toBe('Nothing was logged that week.')
})
