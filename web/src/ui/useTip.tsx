import { useEffect, useState, type ReactNode } from 'react'
import './Chart.css'

export interface Reading { x: number; y: number; title: string; note: string }

/** One reading at a time, over the mark at `x`, `y` on the screen. It leaves as soon as the page moves. */
export function useTip(): [tip: ReactNode, show: (reading: Reading | null) => void] {
  const [reading, setReading] = useState<Reading | null>(null)
  useEffect(() => {
    if (!reading) return
    const hide = () => setReading(null)
    window.addEventListener('scroll', hide, { passive: true })
    return () => window.removeEventListener('scroll', hide)
  }, [reading])
  return [reading && <p className="tip" role="status" style={{ left: `clamp(118px, ${reading.x}px, calc(100vw - 118px))`, top: reading.y }}>
    <b>{reading.title}</b><span>{reading.note}</span></p>, setReading]
}
