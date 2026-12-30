import type { RuleVerdict } from '../../lib/types'
import './rules.css'

const SAYS = { ok: 'Nothing found against your food rules', avoid: 'Breaks your food rules', unsure: "Can't be sure it fits your food rules" }

/** A food against the user's own rules. It informs; it never stops the user from logging. */
export function RuleNote({ rules }: { rules?: RuleVerdict | null }) {
  if (!rules) return null
  const why = [...rules.reasons, ...rules.notes].join('; ')
  return <p role="note" className={`rule-note rule-note--${rules.status}`}><strong>{SAYS[rules.status]}</strong>{why && `: ${why}`}</p>
}
