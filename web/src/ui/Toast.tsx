import { useEffect, type ReactNode } from 'react'

/** A short message with a way back; it leaves by itself. */
export function Toast({ children, onEnd }: { children: ReactNode; onEnd: () => void }) {
  useEffect(() => {
    const timer = setTimeout(onEnd, 8000)
    return () => clearTimeout(timer)
  }, [onEnd])
  return <div className="toast" role="status">{children}</div>
}
