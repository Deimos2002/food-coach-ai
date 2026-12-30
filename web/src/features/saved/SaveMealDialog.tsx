import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { createSavedMeal } from '../../lib/api'
import { formatQuantity } from '../../lib/format'
import type { ItemView } from '../../lib/types'
import { Button } from '../../ui'
import { Modal } from '../../ui/Modal'
import '../add/AddPage.css'
import { FoodRow } from '../add/FoodRow'
import { FoodMark } from '../day/Plate'

/** Saves the foods of a meal under a name, to log them again in one tap. */
export function SaveMealDialog({ items, onClose }: { items: ItemView[]; onClose: () => void }) {
  const qc = useQueryClient()
  const [name, setName] = useState('')
  const save = useMutation({
    mutationFn: () => createSavedMeal({
      name,
      items: items.map((it) => ({ product_id: it.resolved_product_id, amount: it.quantity.value, unit: it.quantity.unit })),
    }),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ['saved-meals'] })
      onClose()
    },
  })
  return <Modal className="side-panel" label="Save as meal" busy={save.isPending} onClose={onClose}>
    <h2>Save this meal</h2>
    <form className="fields" onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
      <label>Name <input autoFocus value={name} onChange={(e) => setName(e.target.value)} /></label>
      <ul className="food-list">
        {items.map((it) => <FoodRow key={it.item_id} name={it.name} detail={formatQuantity(it.quantity)} mark={<FoodMark family={it.family} group={it.group} name={it.name} />} />)}
      </ul>
      {save.error && <p role="alert">{save.error.message}</p>}
      <Button type="submit" disabled={save.isPending || !name.trim()}>Save</Button>
      <Button variant="secondary" onClick={onClose}>Cancel</Button>
    </form>
  </Modal>
}
