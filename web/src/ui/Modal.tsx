import { useLayoutEffect, useRef, type ReactNode } from 'react'

/**
 * A dialog that holds the keyboard. The browser's own: focus goes in, Tab stays in, Escape closes
 * it, and focus goes back to where it was. `busy` keeps it open while something is being saved.
 */
export function Modal({ label, className, busy = false, onClose, children }: { label: string; className: string; busy?: boolean; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null)
  // Before paint, and closed before it leaves the page: that is what gives the focus back.
  useLayoutEffect(() => {
    const dialog = ref.current!
    dialog.showModal()
    return () => dialog.close()
  }, [])
  return <dialog ref={ref} className={className} aria-label={label} onCancel={(e) => {
    e.preventDefault()
    if (!busy) onClose()
  }}>{children}</dialog>
}
