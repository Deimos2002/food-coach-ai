import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { createProduct } from '../../lib/api'
import type { Nutrient, Unit } from '../../lib/types'
import { Button, PageHeader } from '../../ui'
import { Choice } from '../../ui/Choice'
import { COOKED_ANSWERS, COOKED_WITH, LABEL, printed, RARE, type LabelLine } from './label'
import { OffImport } from './OffImport'
import './products.css'
import { useOpenNew } from './useOpenNew'

export function NewProductForm() {
  const [name, setName] = useState('')
  const [brand, setBrand] = useState('')
  const [kind, setKind] = useState<'product' | 'dish'>('product')
  const [basis, setBasis] = useState<Unit>('g')
  const [additions, setAdditions] = useState<'yes' | 'no' | 'unanswered'>('unanswered')
  const [values, setValues] = useState<Partial<Record<Nutrient, string>>>({})
  const create = useMutation({ mutationFn: createProduct, onSuccess: useOpenNew() })
  const line = (x: LabelLine) => <label key={x.key} className={x.part && 'part'}>
    <span>{printed(x)} <small lang="fr">{x.french}</small></span>
    <input inputMode="decimal" autoComplete="off" aria-label={`${x.name} per 100 ${basis}`} value={values[x.key] ?? ''} onChange={(e) => setValues({ ...values, [x.key]: e.target.value })} />
    <span>{x.unit}</span>
  </label>

  return <main className="new-product">
    <PageHeader title="New product" />
    <OffImport />
    <h2>Or copy its label</h2>
    <form className="fields" onSubmit={(event) => {
      event.preventDefault()
      if (create.isPending) return
      create.mutate({
        name: name.trim(), brand: brand.trim() || null, kind, basis_unit: basis,
        // An empty box is unknown, never zero.
        values: Object.fromEntries([...LABEL, ...RARE].map(({ key }) => [key, values[key]?.trim() ? { value: values[key].trim().replace(',', '.') } : null])),
        ...(kind === 'dish' ? { includes_cooking_additions: additions } : {}),
      })
    }}>
      <label>Name <input required value={name} onChange={(e) => setName(e.target.value)} /></label>
      <label>Brand <input value={brand} onChange={(e) => setBrand(e.target.value)} /></label>
      <Choice label="What is it?" value={kind} onChange={setKind} options={[['product', 'A product'], ['dish', 'A dish I cook']]} />
      {kind === 'dish' && <Choice label={COOKED_WITH} value={additions} onChange={setAdditions} options={COOKED_ANSWERS} />}
      <Choice label="Its values are per" value={basis} onChange={setBasis} options={[['g', '100 g'], ['ml', '100 ml']]} />
      <fieldset className="label-lines">
        <legend>Values per 100 {basis}</legend>
        <p className="soft">Leave a box empty when the label does not say. 0 means there is none.</p>
        {LABEL.map(line)}
        <details><summary>Caffeine, alcohol, sweeteners</summary>{RARE.map(line)}</details>
      </fieldset>
      {create.error && <p role="alert">{create.error.message}</p>}
      <Button type="submit" disabled={create.isPending}>Create product</Button>
    </form>
  </main>
}
