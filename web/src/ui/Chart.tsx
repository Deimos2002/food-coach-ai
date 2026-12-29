import { useRef, useState, type KeyboardEvent, type PointerEvent, type ReactNode } from 'react'
import './Chart.css'
import { useTip } from './useTip'

/** `x` and `y` run from 0 to 1, `y` upwards; a null `y` is a gap in the line. */
export interface ChartPoint { x: number; y: number | null; open?: boolean; title: string; note: string }
type Known = ChartPoint & { y: number }

const place = ({ x, y }: { x: number; y: number }) => ({ left: `${x * 100}%`, bottom: `${y * 100}%` })

/**
 * One line, read by pointer or by arrow key. Only the line is SVG, stretched to its box; dots and
 * words (`children`) are HTML over it, so they keep their size.
 */
export function Chart({ label, points, className = '', children }: { label: string; points: ChartPoint[]; className?: string; children?: ReactNode }) {
  const box = useRef<HTMLDivElement>(null)
  const [at, setAt] = useState<number | null>(null)
  const [tip, showTip] = useTip()
  const known = points.filter((p): p is Known => p.y !== null)
  const last = known.length - 1
  const lines = points.reduce<Known[][]>((all, p) => {
    if (p.y === null) all.push([])
    else all.at(-1)!.push(p as Known)
    return all
  }, [[]])

  function read(n: number | null) {
    const p = n === null ? undefined : known[n]
    setAt(p ? n : null)
    if (!p) return showTip(null)
    const { left, top, width, height } = box.current!.getBoundingClientRect()
    showTip({ x: left + p.x * width, y: top + (1 - p.y) * height, title: p.title, note: p.note })
  }
  function point(e: PointerEvent) {
    const { left, width } = box.current!.getBoundingClientRect()
    const x = (e.clientX - left) / width
    read(known.reduce((best, p, n) => (Math.abs(p.x - x) < Math.abs(known[best]!.x - x) ? n : best), 0))
  }
  function key(e: KeyboardEvent) {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[e.key]
    if (!step) return
    e.preventDefault()
    read(at === null ? last : Math.min(last, Math.max(0, at + step)))
  }

  const now = tip && at !== null ? known[at] : undefined
  return <div ref={box} className={`chart ${className}`} onPointerMove={point} onPointerDown={point} onPointerLeave={(e) => { if (e.pointerType === 'mouse') read(null) }}>
    {children}
    <svg role="img" aria-label={label} tabIndex={0} viewBox="0 0 100 100" preserveAspectRatio="none" onKeyDown={key} onBlur={() => read(null)}>
      {lines.map((line, n) => line.length > 1 && <polyline key={n} points={line.map((p) => `${p.x * 100},${(1 - p.y) * 100}`).join(' ')} />)}
    </svg>
    {now && <i className="chart-cross" style={{ left: `${now.x * 100}%` }} />}
    {lines.flatMap((line) => line.map((p) => (line.length === 1 || p.open || p === known[last] || p === now)
      && <i key={p.x} className={`chart-dot${p.open ? ' open' : ''}`} style={place(p)} />))}
    {tip}
  </div>
}
