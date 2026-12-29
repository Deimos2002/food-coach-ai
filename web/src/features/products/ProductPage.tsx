import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useParams } from 'react-router-dom'
import { acceptRevision, createOverride, getDay, getProduct, reconfirmOverride, setCookingAdditions, tryFoods } from '../../lib/api'
import { formatRange } from '../../lib/format'
import { localDay } from '../../lib/dates'
import type { Nutrient, Product, ProductRevision, ProductValue } from '../../lib/types'
import { Button, PageHeader } from '../../ui'
import { Choice } from '../../ui/Choice'
import { shownName } from '../add/food'
import { payloadOf, portionName, quantity } from '../add/quantity'
import { Goals } from '../day/Goals'
import { FoodMark } from '../day/Plate'
import '../day/day.css'
import { RuleNote } from '../rules/RuleNote'
import { COOKED_ANSWERS, COOKED_WITH, LABEL, printed, RARE, type LabelLine } from './label'
import './products.css'

const LINES = [...LABEL, ...RARE]
const SOURCES = { label: 'the label', ciqual: 'Ciqual, the French food table', off_contributor: 'Open Food Facts', manual: 'your own entry' }
const CHECKS = { unverified: 'not checked', user_verified: 'checked by you', flagged: 'looks wrong' }

const from = (v: ProductValue) => `${SOURCES[v.source ?? 'manual']}, ${CHECKS[v.verification ?? 'unverified']}`

function figure({ unit }: LabelLine, v: ProductValue) {
  if (!v.known) return 'not known'
  if (v.qualifier === 'trace') return 'traces'
  return v.qualifier === 'less_than' && v.upper !== null ? `< ${formatRange(v.upper, v.upper, unit)}` : formatRange(v.lower, v.upper, unit)
}

/** The label, in the order of a French pack; what is unknown and where it comes from are said once. */
function Label({ product }: { product: Product }) {
  const known = LINES.flatMap((line) => { const value = product.values[line.key]; return value?.known ? [{ line, value }] : [] })
  const unknown = LINES.filter((line) => !product.values[line.key]?.known).map((line) => line.name.toLowerCase())
  const sources = known.map(({ value }) => from(value))
  const main = [...new Set(sources)].sort((a, b) => sources.filter((x) => x === b).length - sources.filter((x) => x === a).length)[0]
  const per = `100 ${product.basis_unit}`
  return <section>
    <h2>Per {per}</h2>
    {known.length > 0 && <table className="label-table" aria-label={`Values per ${per}`}><tbody>
      {known.map(({ line, value }) => <tr key={line.key} className={line.part && 'part'}>
        <th scope="row">{printed(line)}</th><td>{figure(line, value)}{from(value) !== main && <small>{from(value)}</small>}</td>
      </tr>)}
    </tbody></table>}
    {main && <p className="soft">From {main}.</p>}
    {unknown.length > 0 && <p className="soft">Not known: {unknown.join(', ')}.</p>}
  </section>
}

/** What a usual helping would do to today. */
function OnYourDay({ product }: { product: Product }) {
  const day = localDay()
  const portion = product.portions[0]
  const food = payloadOf(product.product_id, quantity(product.basis_unit, String(portion?.amount ?? '100')))
  const now = useQuery({ queryKey: ['day', day], queryFn: () => getDay(day) }).data
  const then = useQuery({ queryKey: ['day', day, 'try', JSON.stringify([food])], queryFn: () => tryFoods(day, [food]), retry: false }).data
  if (!now || !then) return null
  return <Goals title={`${portion ? portionName(portion, product.basis_unit) : `100 ${product.basis_unit}`} on your day`} goals={now.goals} tried={then.goals} />
}

const when = ({ created_at }: ProductRevision) => new Date(created_at).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' })

function ProductDetail({ product }: { product: Product }) {
  const cache = useQueryClient()
  const [nutrient, setNutrient] = useState<Nutrient>('salt')
  const [value, setValue] = useState('')
  const [reason, setReason] = useState('')
  const [retain, setRetain] = useState(false)
  const onSuccess = () => Promise.all([['product', product.product_id], ['day'], ['search']].map((queryKey) => cache.invalidateQueries({ queryKey })))
  const accept = useMutation({ mutationFn: (id: number) => acceptRevision(product.product_id, id), onSuccess })
  const reconfirm = useMutation({ mutationFn: reconfirmOverride, onSuccess })
  const correct = useMutation({
    mutationFn: () => createOverride(product.product_id, { nutrient, value: value.trim() ? { value: value.trim().replace(',', '.') } : null, reason, retain_across_revisions: retain }),
    onSuccess,
  })
  const cooking = useMutation({ mutationFn: (answer: 'yes' | 'no' | 'unanswered') => setCookingAdditions(product.product_id, answer), onSuccess })
  const pending = accept.isPending || reconfirm.isPending || correct.isPending || cooking.isPending
  const error = accept.error ?? reconfirm.error ?? correct.error ?? cooking.error

  const mine = product.owner === 'user'
  const waiting = mine ? product.revisions.filter((r) => r.status === 'pending_review') : []
  const inUse = Math.max(...product.revisions.filter((r) => r.status === 'adopted').map((r) => r.id))
  const state = (r: ProductRevision) => (r.status === 'pending_review' ? 'waiting for you' : r.status === 'rejected' ? 'refused' : r.id === inUse ? 'in use' : 'replaced')
  const lineOf = (key: Nutrient) => LINES.find((x) => x.key === key)!
  const small = [shownName(product) !== product.name && product.name, product.brand, mine && (product.kind === 'dish' ? 'A dish of yours' : 'Added by you')].filter(Boolean).join(' · ')

  return <div className="split product-page">
    <main className="lead">
      <PageHeader title={shownName(product)} />
      <p className="product-kind"><FoodMark family={product.family} group={product.group} name={product.name} /><span>{small || 'From the food table'}</span></p>
      <RuleNote rules={product.rules} />
      {error && <p role="alert">{error.message}</p>}
      {waiting.map((r) => <div key={r.id} className="replaced">
        <p>New values arrived on {when(r)}.</p>
        <Button variant="secondary" disabled={pending} onClick={() => accept.mutate(r.id)}>Use them</Button>
      </div>)}
      {product.overrides.filter((o) => o.needs_reconfirm).map((o) => <div key={o.id} className="replaced">
        <p>You set {lineOf(o.nutrient).name.toLowerCase()} to “{figure(lineOf(o.nutrient), o.value)}” before its source changed.</p>
        <Button variant="secondary" disabled={pending} onClick={() => reconfirm.mutate(o.id)}>Keep my figure</Button>
      </div>)}
      {mine && product.kind === 'dish' && <Choice label={COOKED_WITH} options={COOKED_ANSWERS} onChange={(answer) => { if (!pending) cooking.mutate(answer) }}
        value={(cooking.isPending ? cooking.variables : product.includes_cooking_additions) ?? 'unanswered'} />}
      <Label product={product} />
      <details>
        <summary>Correct a value</summary>
        <form className="fields" onSubmit={(e) => { e.preventDefault(); correct.mutate() }}>
          <label>Nutrient <select value={nutrient} onChange={(e) => setNutrient(e.target.value as Nutrient)}>
            {LINES.map((x) => <option key={x.key} value={x.key}>{x.name}</option>)}
          </select></label>
          <label>Corrected value per 100 {product.basis_unit} <input inputMode="decimal" autoComplete="off" placeholder="Empty means not known" value={value} onChange={(e) => setValue(e.target.value)} /></label>
          <label>Reason <input value={reason} onChange={(e) => setReason(e.target.value)} /></label>
          <label className="tick"><input type="checkbox" checked={retain} onChange={(e) => setRetain(e.target.checked)} />Keep it when the source changes</label>
          <Button type="submit" disabled={pending}>Save correction</Button>
          {correct.isSuccess && <p role="status">Saved.</p>}
        </form>
      </details>
      <details>
        <summary>History</summary>
        <ul className="history">
          {product.overrides.map((o) => <li key={`o${o.id}`}>{lineOf(o.nutrient).name} set by you to {figure(lineOf(o.nutrient), o.value)}</li>)}
          {product.revisions.map((r) => <li key={r.id}>{when(r)}, {state(r)}</li>)}
        </ul>
      </details>
    </main>
    <aside className="side" aria-label="On your day"><OnYourDay product={product} /></aside>
  </div>
}

export function ProductPage() {
  const { id = '' } = useParams()
  // IDs are integers, not decimal nutrient or quantity values.
  const productId = parseInt(id, 10)
  const validId = /^\d+$/.test(id) && productId > 0
  const query = useQuery({ queryKey: ['product', productId], queryFn: () => getProduct(productId), enabled: validId })
  if (!validId) return <p role="alert">Invalid product ID.</p>
  if (query.isPending) return <p role="status">Loading product…</p>
  if (query.error) return <p role="alert">{query.error.message}</p>
  return <ProductDetail key={query.data.product_id} product={query.data} />
}
