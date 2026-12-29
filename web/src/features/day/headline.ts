import { formatDec } from '../../lib/format'
import type { GoalLine, MealType } from '../../lib/types'

const NAMES: Record<GoalLine['key'], string> = {
  fruit_veg: 'fruit, veg', fibre: 'fibre', protein: 'protein', sugars: 'sugars', saturated_fat: 'saturated fat', salt: 'salt',
}
const MISSING: Partial<Record<GoalLine['key'], string>> = { fruit_veg: 'fruit or veg' }
/** A gap this small (of the target) is not worth a headline. */
const SMALL = 0.04

const upper = (text: string) => text[0]!.toUpperCase() + text.slice(1)
const list = (words: string[]) => (words.length < 2 ? words.join('') : `${words.slice(0, -1).join(', ')} and ${words.at(-1)}`)

/** One sentence on the day: a passed limit first, then what is missing. It claims only what the log proves. */
export function headline(lines: GoalLine[], { logged, past, trying }: {
  logged: boolean
  /** The weekday, for a day that is over. */
  past?: string
  /** The meal whose idea is being tried on the plate. */
  trying?: MealType
}): string {
  if (!logged && !trying) return past ? `Nothing logged on ${past}.` : 'Nothing logged yet.'
  const over = lines.filter((x) => x.kind === 'limit' && x.status === 'over')
  const goals = lines.filter((x) => x.kind === 'reach' && x.target !== null)
  const open = goals.filter((x) => x.status !== 'met')
  const gaps = open.filter((x) => Number(x.left) > Number(x.target) * SMALL).slice(0, over.length ? 1 : 2)
  const unsureFirst = gaps[0]?.sure === false
  const missing = gaps.map((x, n) => `${!x.sure && (n === 0 || !unsureFirst) ? 'up to ' : ''}${formatDec(x.left, 0)}\u00a0${x.unit} of ${MISSING[x.key] ?? NAMES[x.key]}`).join(' and ')
  const be = over.length > 1 || over[0]?.key === 'sugars' ? ['are', 'were'] : ['is', 'was']
  const limit = over.length ? `${list(over.map((x) => NAMES[x.key]))} ${be[past ? 1 : 0]} over the limit.` : ''

  if (past) {
    const met = list(goals.filter((x) => x.status === 'met').map((x) => NAMES[x.key]))
    const day = met ? `${past} reached ${met}.` : missing ? `${past} ended ${missing} short.` : ''
    return [day, limit && upper(limit)].filter(Boolean).join(' ')
  }
  if (trying) {
    if (limit) return `With this ${trying}, ${limit}`
    return missing ? `With this ${trying}: ${missing} to go.` : `This ${trying} would cover all that is left.`
  }
  if (limit || missing) return [limit && upper(limit), missing && `${upper(missing)} to go.`].filter(Boolean).join(' ')
  return `${upper(list(goals.map((x) => NAMES[x.key])))}: ${open.length ? 'as good as reached' : 'all reached'}.`
}
