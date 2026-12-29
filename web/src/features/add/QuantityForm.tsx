import { useState } from 'react'
import type { Portion, QuantitySource, Unit } from '../../lib/types'
import { Pill } from '../../ui/Pill'
import { portionName, type QuantityValue } from './quantity'

const SOURCES: { value: QuantitySource; label: string }[] = [
  { value: 'user_estimate', label: 'Estimate' },
  { value: 'weighed', label: 'Weighed' },
  { value: 'package', label: 'Whole package' },
  { value: 'label_portion', label: 'Label portion' },
]

export interface QuantityFormProps {
  value: QuantityValue
  portions: Portion[]
  basisUnit: Unit
  onChange: (v: QuantityValue) => void
}

/** How much: a portion or an amount. How it was measured is folded away until it matters. */
export function QuantityForm({ value, portions, basisUnit, onChange }: QuantityFormProps) {
  const set = (patch: Partial<QuantityValue>) => onChange({ ...value, ...patch })
  const decimal = (key: 'amount' | 'lower' | 'upper') => ({
    type: 'text', inputMode: 'decimal' as const, autoComplete: 'off', value: value[key],
    onChange: (e: React.ChangeEvent<HTMLInputElement>) => set({ [key]: e.target.value }),
  })
  // Open from the start when there is something in it to see; then it is the user's to open and close.
  const [open] = useState(value.range)
  return (
    <fieldset className="quantity-form">
      {portions.length > 0 && (
        <div role="group" aria-label="Portions" className="chips">
          {portions.map((p) => (
            <Pill key={p.label} selected={value.source === 'label_portion' && value.amount === String(p.amount)}
              onClick={() => set({ amount: String(p.amount), unit: basisUnit, source: 'label_portion' })}>
              {portionName(p, basisUnit)}
            </Pill>
          ))}
        </div>
      )}
      <div className="amount">
        <label>Amount <input {...decimal('amount')} autoFocus={value.amount === ''} /></label>
        <label>
          Unit
          <select value={value.unit} required onChange={(e) => set({ unit: e.target.value as Unit })}>
            {value.unit === '' && <option value="" disabled>Choose unit</option>}
            <option value="g">g</option>
            <option value="ml">ml</option>
          </select>
        </label>
      </div>
      <details open={open}>
        <summary>How it was measured</summary>
        <label>
          Source
          <select value={value.source} onChange={(e) => set({ source: e.target.value as QuantitySource })}>
            {SOURCES.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
          </select>
        </label>
        <label className="tick">
          <input type="checkbox" checked={value.range} onChange={(e) => set({ range: e.target.checked })} />
          Estimate range
        </label>
        {value.range && (
          <div className="amount">
            <label>Lower <input {...decimal('lower')} /></label>
            <label>Upper <input {...decimal('upper')} /></label>
          </div>
        )}
      </details>
    </fieldset>
  )
}
