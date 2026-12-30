import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { createAlias, listAliases, updateAlias } from '../../lib/api'
import { ProductSearch } from '../add/ProductSearch'
import { type PickedProduct } from '../add/food'
import type { Alias } from '../../lib/types'
import { Button, PageHeader } from '../../ui'
import { Modal } from '../../ui/Modal'
import { FoodMark } from '../day/Plate'
import '../rules/rules.css'
import './saved.css'

interface AliasFormProps {
  initial?: Alias
  onClose: () => void
}

/** A new or edited alias picks its product through search. */
function AliasForm({ initial, onClose }: AliasFormProps) {
  const qc = useQueryClient()
  const [text, setText] = useState(initial?.text ?? '')
  const [product, setProduct] = useState<PickedProduct | null>(null)
  const productId = product?.product_id ?? initial?.product_id ?? null

  const mutation = useMutation({
    mutationFn: () => {
      if (productId === null) throw new Error('pick a product')
      return initial ? updateAlias(initial.id, text, productId) : createAlias(text, productId)
    },
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ['aliases'] })
      onClose()
    },
  })

  return <Modal className="side-panel" label={initial ? 'Edit alias' : 'New alias'} busy={mutation.isPending} onClose={onClose}>
    <h2>{initial ? 'Edit alias' : 'New alias'}</h2>
    <form className="fields" onSubmit={(e) => { e.preventDefault(); mutation.mutate() }}>
      <label>Alias text <input autoFocus value={text} onChange={(e) => setText(e.target.value)} /></label>
      {product ? <div className="food-head">
        <FoodMark family={product.family} group={product.group} name={product.name} /><h2>{product.name}</h2>
        <Button variant="secondary" onClick={() => setProduct(null)}>Change</Button>
      </div> : <ProductSearch onPick={setProduct} />}
      {mutation.error && <p role="alert">{mutation.error.message}</p>}
      <Button type="submit" disabled={mutation.isPending || !text.trim() || productId === null}>Save alias</Button>
      <Button variant="secondary" onClick={onClose}>Cancel</Button>
    </form>
  </Modal>
}

export function AliasesPage() {
  const { data, error } = useQuery({ queryKey: ['aliases'], queryFn: listAliases })
  const [editing, setEditing] = useState<Alias | 'new' | null>(null)
  return <main className="aliases">
    <PageHeader title="Aliases" />
    <p className="soft">Your own words for a food: type one in the search and it finds that food.</p>
    {error && <p role="alert">{error.message}</p>}
    {data && data.length > 0 && <div className="rows">
      {data.map((a) => <div key={a.id} className="row">
        <span>{a.text}</span>{a.suspended && <small>Suspended</small>}
        <Button variant="secondary" onClick={() => setEditing(a)}>Edit</Button>
      </div>)}
    </div>}
    <Button onClick={() => setEditing('new')}>New alias</Button>
    {editing && <AliasForm initial={editing === 'new' ? undefined : editing} onClose={() => setEditing(null)} />}
  </main>
}
