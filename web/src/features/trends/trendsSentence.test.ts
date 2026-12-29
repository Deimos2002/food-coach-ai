import { expect, it } from 'vitest'
import { trendsSentence } from './trendsSentence'

const say = (changes: object, since: string | null = '2026-10-26', logged = true) =>
  trendsSentence({ changes, since, weeks: [{ logged }] } as never, '2027-01-15')

it('says what went up and what went down, and since when', () => {
  expect(say({ fibre: 'up', sugars: 'down', saturated_fat: 'unclear', salt: 'unclear' })).toBe('Fibre is up and sugar is down since October.')
  expect(say({ fibre: 'unclear', sugars: 'down', saturated_fat: 'down', salt: 'down' })).toBe('Sugar, saturated fat and salt are down since October.')
  expect(say({ salt: 'up' })).toBe('Salt is up since October.')
})

it('names the day when it all happened this month', () => {
  expect(say({ fibre: 'up' }, '2027-01-04')).toBe('Fibre is up since 4 January.')
})

it('claims nothing it cannot prove', () => {
  expect(say({ fibre: 'unclear', salt: 'unclear' })).toBe('No clear change since October.')
  expect(say({}, null)).toBe('Too early to say what is changing.')
  expect(say({}, null, false)).toBe('Nothing logged in the last twelve weeks.')
})
