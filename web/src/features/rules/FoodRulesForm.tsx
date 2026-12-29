import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { getFoodRules, putFoodRules } from '../../lib/api'
import type { FoodRules, FoodRulesIn } from '../../lib/types'
import { Button } from '../../ui/Button'
import './rules.css'

const RULES = [['halal', 'Halal'], ['no_pork', 'No pork'], ['no_alcohol', 'No alcohol']] as const

function Form({ saved }: { saved: FoodRules }) {
  const qc = useQueryClient()
  const [rules, setRules] = useState<FoodRulesIn>({
    halal: saved.halal, no_pork: saved.no_pork, no_alcohol: saved.no_alcohol, allergens: saved.allergens, store: saved.store,
  })
  const save = useMutation({ mutationFn: putFoodRules, onSuccess: () => qc.invalidateQueries() })
  const change = (some: Partial<FoodRulesIn>) => {
    setRules((r) => ({ ...r, ...some }))
    save.reset()
  }
  return <form className="food-rules" onSubmit={(e) => { e.preventDefault(); save.mutate(rules) }}>
    <p>Swaps and meal ideas that break a rule, or that can't be checked, are never offered.</p>
    <fieldset>
      <legend>I eat</legend>
      {RULES.map(([key, label]) => <label key={key}>
        <input type="checkbox" checked={rules[key]} onChange={(e) => change({ [key]: e.target.checked })} />{label}
      </label>)}
    </fieldset>
    <fieldset>
      <legend>I am allergic or intolerant to</legend>
      {saved.options.map(({ id, label }) => <label key={id}>
        <input type="checkbox" checked={rules.allergens.includes(id)} onChange={(e) => change({
          allergens: e.target.checked ? [...rules.allergens, id] : rules.allergens.filter((a) => a !== id),
        })} />{label}
      </label>)}
    </fieldset>
    <label className="store">My usual store
      <input type="text" maxLength={60} placeholder="For example Leclerc" value={rules.store ?? ''} onChange={(e) => change({ store: e.target.value || null })} />
    </label>
    {rules.allergens.length > 0 && <p>With an allergy, always read the label too: recipes change and the product data can be wrong.</p>}
    {save.error && <p role="alert">{save.error.message}</p>}
    <Button type="submit" disabled={save.isPending}>Save food rules</Button>
    {save.isSuccess && <p role="status">Food rules saved</p>}
  </form>
}

export function FoodRulesForm() {
  const query = useQuery({ queryKey: ['food-rules'], queryFn: getFoodRules, retry: false })
  return <section aria-label="Food rules">
    <h2>Food rules</h2>
    {query.isPending && <p role="status">Loading food rules…</p>}
    {query.error && <p role="alert">{query.error.message}</p>}
    {query.data && <Form saved={query.data} />}
  </section>
}
