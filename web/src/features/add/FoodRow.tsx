import type { ReactNode } from 'react'

/** One line of a food list: its drawing, its name, what is known about it, and what can be done. */
export function FoodRow({ mark, name, detail, onOpen, disabled, children }: {
  mark: ReactNode
  name: string
  detail?: ReactNode
  /** Makes the name a button. */
  onOpen?: () => void
  disabled?: boolean
  children?: ReactNode
}) {
  const text = <><strong>{name}</strong>{detail && <> <small>{detail}</small></>}</>
  return <li className="food-row">
    {mark}
    {onOpen ? <button type="button" className="food-name" disabled={disabled} onClick={onOpen}>{text}</button> : <span className="food-name">{text}</span>}
    {children}
  </li>
}

const ICONS = { add: 'M12 5v14M5 12h14', remove: 'M6 6l12 12M18 6L6 18', less: 'M5 12h14' }

export function IconButton({ icon, label, onClick, disabled }: { icon: keyof typeof ICONS; label: string; onClick: () => void; disabled?: boolean }) {
  return <button type="button" className={`icon-button ${icon}`} aria-label={label} disabled={disabled} onClick={onClick}>
    <svg aria-hidden="true" viewBox="0 0 24 24"><path d={ICONS[icon]} /></svg>
  </button>
}
