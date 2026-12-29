import { stepped } from '../../lib/format'
import type { Unit } from '../../lib/types'
import { IconButton } from './FoodRow'

/** An amount to nudge by 10 or to type. */
export function Stepper({ name, label, value, unit, disabled, onChange }: {
  name: string
  label: string
  value: string
  unit: Unit
  disabled?: boolean
  onChange: (value: string) => void
}) {
  const less = stepped(value, -10)
  return <span className="stepper">
    <IconButton icon="less" label={`Less ${name}`} disabled={disabled || less === null} onClick={() => onChange(less!)} />
    <label><input type="text" inputMode="decimal" aria-label={label} value={value} disabled={disabled} onChange={(e) => onChange(e.target.value)} /> {unit}</label>
    <IconButton icon="add" label={`More ${name}`} disabled={disabled} onClick={() => onChange(stepped(value, 10)!)} />
  </span>
}
