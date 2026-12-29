import { formatDec } from '../../lib/format'
import type { AddItemPayload, Dec, Portion, QuantitySource, Unit } from '../../lib/types'

export interface QuantityValue {
  amount: string
  /** Empty when a successor's basis unit is unknown: the user must choose. */
  unit: Unit | ''
  source: QuantitySource
  range: boolean
  lower: string
  upper: string
}

export const quantity = (unit: Unit | '', amount = '', source: QuantitySource = 'user_estimate'): QuantityValue =>
  ({ amount, unit, source, range: false, lower: '', upper: '' })

/** The only normalisation: a decimal comma becomes a dot. The string is otherwise sent as typed. */
export const toDec = (s: string): Dec => s.trim().replaceAll(',', '.')
export const validAmount = (s: string) => /^\d+([.,]\d+)?$/.test(s.trim()) && /[1-9]/.test(s)

/** What is sent to log this much of a food. */
export const payloadOf = (product_id: number, q: QuantityValue): AddItemPayload => ({
  product_id,
  amount: toDec(q.amount),
  unit: q.unit as Unit,
  quantity_source: q.source,
  ...(q.range ? { lower: q.lower.trim() ? toDec(q.lower) : null, upper: q.upper.trim() ? toDec(q.upper) : null } : {}),
})

/** "1 pot (170 g)"; some names already say their weight. */
export const portionName = ({ label, amount }: Portion, unit: Unit) =>
  (/\d ?(g|ml)\b/.test(label) ? label : `${label} (${formatDec(String(amount))} ${unit})`)
