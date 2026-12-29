import { useMutation } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { ApiError, scanBarcode } from '../../lib/api'
import { watchBarcodes } from '../../lib/camera'
import type { SearchResult, Unit } from '../../lib/types'
import { Button } from '../../ui/Button'

const status = (error: unknown) => (error instanceof ApiError ? error.status : null)

/** Finds a product by its barcode, from the camera or typed by hand. */
export function ScanFood({ onFound, onClose }: { onFound: (product: SearchResult) => void; onClose: () => void }) {
  const video = useRef<HTMLVideoElement>(null)
  const [typed, setTyped] = useState('')
  const [noCamera, setNoCamera] = useState(false)
  const { mutate, reset, variables, error, isPending, isIdle } = useMutation({
    mutationFn: ({ code, basis }: { code: string; basis?: Unit }) => scanBarcode(code, basis),
    onSuccess: onFound,
  })
  useEffect(() => {
    if (!isIdle || !video.current) return
    return watchBarcodes(video.current, (code) => mutate({ code }), () => setNoCamera(true))
  }, [isIdle, mutate])
  const needsBasis = status(error) === 409

  return <section className="scan-food" aria-label="Scan a barcode">
    {isIdle && !noCamera && <video ref={video} muted playsInline aria-label="Camera" />}
    {isIdle && <p>{noCamera ? 'No camera available here. Type the number under the barcode.' : 'Point the camera at the barcode.'}</p>}
    {isPending && <p role="status">Looking up {variables?.code}…</p>}
    {needsBasis && <>
      <p role="status">Is the label per 100 g or per 100 ml?</p>
      <Button onClick={() => mutate({ code: variables!.code, basis: 'g' })}>Per 100 g</Button>
      <Button onClick={() => mutate({ code: variables!.code, basis: 'ml' })}>Per 100 ml</Button>
    </>}
    {error && !needsBasis && <p role="alert">{status(error) === 404
      ? `${variables?.code} is not in Open Food Facts yet. You can create the product from its label.`
      : error.message}</p>}
    {error && <Button variant="secondary" onClick={reset}>Scan again</Button>}
    <form onSubmit={(e) => { e.preventDefault(); mutate({ code: typed.replaceAll(' ', '') }) }}>
      <label>Barcode number <input inputMode="numeric" pattern="[0-9 ]{8,18}" title="8 to 14 digits" required value={typed} onChange={(e) => setTyped(e.target.value)} /></label>
      <Button type="submit" variant="secondary" disabled={isPending}>Find</Button>
    </form>
    <Button variant="ghost" onClick={onClose}>Back to search</Button>
  </section>
}
