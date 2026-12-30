import type { GuideLine } from '../../lib/types'

const LIMITS: Record<string, [name: string, is: string]> = {
  processed_meat: ['processed meat', 'is'], red_meat: ['red meat', 'is'], sugary_drinks: ['sweet drinks', 'are'],
}
const upper = (text: string) => text[0]!.toUpperCase() + text.slice(1)

/** One sentence on the week: a passed limit first, then what to plan. It claims only what the log proves. */
export function weekSentence(lines: GuideLine[], { logged, past }: { logged: boolean; past: boolean }): string {
  if (!logged) return past ? 'Nothing was logged that week.' : 'Nothing logged this week yet.'
  // Drinks are judged by the day: a big glass on Monday is that, not a week over its limit.
  const glasses = lines.find((x) => x.key === 'sugary_drinks' && x.status === 'over')?.days_over ?? 0
  const over = lines.filter((x) => x.status === 'over' && !(x.key === 'sugary_drinks' && glasses)).map((x) => LIMITS[x.key] ?? [x.key, 'is'] as const)
  const drinks = glasses ? `More than a glass of sweet drinks on ${glasses} ${glasses === 1 ? 'day' : 'days'}.` : ''
  const others = over.length
    ? upper(`${over.map(([name]) => name).join(' and ')} ${past ? 'went' : over.length > 1 ? 'are' : over[0]![1]} over the limit.`) : ''
  const limit = [others, drinks].filter(Boolean).join(' ')

  if (past) {
    // Oily fish is part of the fish goal, not a goal of its own.
    const oily = lines.find((x) => x.key === 'oily_fish')
    const goals = lines.filter((x) => x.kind === 'reach' && x !== oily)
      .map((x) => (x.key === 'fish' && x.status === 'met' && oily ? oily.status : x.status))
    const met = goals.filter((x) => x === 'met').length
    const open = goals.includes('open')
    const reached = met === goals.length ? `All ${met} food goals reached.`
      : met ? `${open ? 'At least ' : ''}${met} of ${goals.length} food goals reached.`
        : open ? 'Too little was logged to say.' : 'No food goal reached.'
    return [reached, limit].filter(Boolean).join(' ')
  }

  const had = (key: string) => Number(lines.find((x) => x.key === key)?.lower ?? 0)
  const fish = had('fish') === 0 ? 'two fish, one of them oily,' : had('oily_fish') === 0 ? 'one oily fish' : had('fish') === 1 ? 'one more fish' : ''
  const beans = ['two dishes of beans', 'one dish of beans'][had('pulses')] ?? ''
  const plan = [fish, beans].filter(Boolean).join(' and ').replace(/,$/, '')
  return [limit, plan ? `Still to plan: ${plan}.` : 'Fish and beans are done for the week.'].filter(Boolean).join(' ')
}
