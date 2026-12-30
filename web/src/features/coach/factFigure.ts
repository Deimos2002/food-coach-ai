import { formatAverage, formatDec, formatRange } from '../../lib/format'
import type { Fact } from '../../lib/types'

const LABELS: Record<string, string> = { energy_vs_target: 'Energy', protein_vs_target: 'Protein', sugars_daily: 'Sugars', salt_daily: 'Salt', fibre_vs_target: 'Fibre', saturated_fat_vs_limit: 'Saturated fat' }

/**
 * What a fact's numbers stand for (see backend week_rules.py): energy and protein are daily averages
 * over complete days; sugars and salt describe the single highest day against a daily limit.
 */
export function factFigure({ rule, claim, values }: Fact): { label: string; figure: string; note: string } {
  const label = LABELS[rule] ?? rule
  const unit = values.unit ?? ''
  if (values.target !== undefined && values.recorded_lower !== undefined) {
    return { label, figure: formatAverage(values.recorded_lower, values.recorded_upper ?? null, unit), note: `a day on average, ${rule.endsWith('_vs_limit') ? 'limit' : 'target'} ${formatDec(values.target, 0)} ${unit}` }
  }
  const limit = `limit ${rule === 'salt_daily' ? 'under ' : ''}${formatDec(values.threshold ?? null)} ${unit}`
  if (claim === 'exceeds') {
    const days = values.days_exceeding
    return { label, figure: formatRange(values.recorded_lower ?? null, null, unit), note: `on the highest day, ${limit}${days ? `. ${rule === 'salt_daily' ? 'Not under it' : 'Over'} on ${days} ${days === '1' ? 'day' : 'days'}` : ''}` }
  }
  if (claim === 'within') return { label, figure: `≤ ${formatDec(values.recorded_upper ?? null)} ${unit}`, note: `on the highest day, ${limit}` }
  return { label, figure: '?', note: "Can't tell yet" }
}
