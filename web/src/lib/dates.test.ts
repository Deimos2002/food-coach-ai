import { describe, expect, it } from 'vitest'
import { addDays, localDay, isoWeekOf, addWeeks } from './dates'

describe('localDay', () => {
  it('uses the local calendar date at 00:30', () => {
    expect(localDay(new Date(2026, 9, 13, 0, 30))).toBe('2026-10-13')
  })
})

describe('addDays', () => {
  it('crosses month ends', () => {
    expect(addDays('2026-10-31', 1)).toBe('2026-11-01')
    expect(addDays('2026-03-01', -1)).toBe('2026-02-28')
  })
})

describe('isoWeekOf and addWeeks', () => {
  it('iso_week_of_handles_year_boundary', () => {
    // 2026-12-31 is a Thursday, ISO week 53 of 2026.
    expect(isoWeekOf('2026-12-31')).toBe('2026-W53')
    // 2027-01-01 is a Friday, still ISO week 53 of 2026.
    expect(isoWeekOf('2027-01-01')).toBe('2026-W53')
    // 2027-01-04 is a Monday, ISO week 1 of 2027.
    expect(isoWeekOf('2027-01-04')).toBe('2027-W01')
    expect(addWeeks('2026-W53', 1)).toBe('2027-W01')
    expect(addWeeks('2027-W01', -1)).toBe('2026-W53')
  })
})
