import type { CSSProperties } from 'react'
import './MacroBar.css'

type MacroBarProps = { label: string; text: string; value: number | null; target: number | null; unit: string; tone: 'protein' | 'carbs' | 'fat' }

/** `text` is the reading as shown ("≥ 42"); `value` only sizes the bar. No target: a dashed rule, never an invented scale. */
export function MacroBar({ label, text, value, target, unit, tone }: MacroBarProps) {
  const share = value === null || target === null || target <= 0 ? 0 : Math.min(1, Math.max(0, value / target))
  return <div className={`ui-macro ui-macro--${tone}`}>
    <span>{label}</span>
    <p><strong>{text}</strong> {target === null ? unit : `of ${target} ${unit}`}</p>
    <i aria-hidden="true" className={target === null ? 'ui-macro-none' : undefined}><b style={{ '--share': share } as CSSProperties} /></i>
  </div>
}
