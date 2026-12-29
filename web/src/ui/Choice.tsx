import { useId } from 'react'
import { Pill } from './Pill'

/** A question with a few answers, all in view. */
export function Choice<T extends string>({ label, value, options, onChange }: {
  label: string
  value: T
  options: readonly (readonly [T, string])[]
  onChange: (value: T) => void
}) {
  const id = useId()
  return <div className="choice" role="group" aria-labelledby={id}>
    <span id={id}>{label}</span>
    {options.map(([key, name]) => <Pill key={key} selected={key === value} onClick={() => onChange(key)}>{name}</Pill>)}
  </div>
}
