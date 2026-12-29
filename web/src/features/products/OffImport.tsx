import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { ApiError, importOff, offSearch } from '../../lib/api'
import type { Unit } from '../../lib/types'
import { Button } from '../../ui'
import { FoodRow, IconButton } from '../add/FoodRow'
import '../add/AddPage.css'
import { useOpenNew } from './useOpenNew'

const needsBasis = (error: Error | null) =>
  error instanceof ApiError && error.status === 409 && (error.body as { needs_basis?: unknown } | null)?.needs_basis === true

/** Finds a product in Open Food Facts, by its barcode or its name. */
export function OffImport() {
  const [text, setText] = useState('')
  const lookup = useMutation({ mutationFn: offSearch })
  const importer = useMutation({
    mutationFn: ({ code, basis }: { code: string; basis?: Unit }) => importOff(code, basis),
    onSuccess: useOpenNew(),
  })
  const asks = needsBasis(importer.error)
  const busy = importer.isPending || lookup.isPending
  const error = lookup.error ?? (asks ? null : importer.error)
  const hits = lookup.data?.flatMap((hit) => (hit.code ? [{ code: hit.code, name: hit.product_name || hit.code, brand: typeof hit.brands === 'string' ? hit.brands : '' }] : []))

  return <section className="off-import" aria-label="Open Food Facts">
    <form onSubmit={(event) => {
      event.preventDefault()
      importer.reset()
      lookup.reset()
      const code = text.replaceAll(' ', '')
      if (/^\d+$/.test(code)) importer.mutate({ code })
      else lookup.mutate(text.trim())
    }}>
      <label>Barcode or name <input required autoComplete="off" value={text} onChange={(e) => setText(e.target.value)} /></label>
      <Button type="submit" variant="secondary" disabled={busy}>Find</Button>
    </form>
    <p className="soft">Looks in Open Food Facts.</p>
    {busy && <p role="status">Looking…</p>}
    {error && <p role="alert">{error.message}</p>}
    {hits?.length === 0 && <p>No product found.</p>}
    {asks && <div role="group" aria-label="Is the label per 100 g or per 100 ml?" className="asks">
      <p>Is the label per 100 g or per 100 ml?</p>
      {(['g', 'ml'] as const).map((basis) => <Button key={basis} onClick={() => importer.mutate({ code: importer.variables!.code, basis })}>Per 100 {basis}</Button>)}
    </div>}
    {hits && hits.length > 0 && <ul className="food-list" aria-label="Found products">
      {hits.map((hit, n) => <FoodRow key={`${hit.code}-${n}`} mark={null} name={hit.name} detail={hit.brand}>
        <IconButton icon="add" label={`Import ${hit.name}`} disabled={busy} onClick={() => importer.mutate({ code: hit.code })} />
      </FoodRow>)}
    </ul>}
  </section>
}
