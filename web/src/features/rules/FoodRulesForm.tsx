import './rules.css'
import { useFoodRules } from './useFoodRules'

const RULES = [['halal', 'Halal'], ['no_pork', 'No pork'], ['no_alcohol', 'No alcohol']] as const

export function FoodRulesForm() {
  const { query, change, save } = useFoodRules()
  const { data: rules } = query
  return <section aria-label="Food rules">
    <header className="rules-head"><h2>Food rules</h2><p role="status">{save.isSuccess && 'Saved'}</p></header>
    <p className="soft">Dishes and swaps that break a rule, or that can't be checked, are never offered.</p>
    {query.isPending && <p role="status">Loading food rules…</p>}
    {query.error && <p role="alert">{query.error.message}</p>}
    {rules && <>
      <div className="rows">{RULES.map(([key, label]) => <button key={key} type="button" className="switch" role="switch" aria-checked={rules[key]} onClick={() => change({ [key]: !rules[key] })}>
        {label}<i />
      </button>)}</div>
      <div className="allergies" role="group" aria-labelledby="allergies">
        <h3 id="allergies">Allergies</h3>
        <div className="chips">{rules.options.map(({ id, label }) => {
          const on = rules.allergens.includes(id)
          return <button key={id} type="button" aria-pressed={on} onClick={() => change({ allergens: on ? rules.allergens.filter((a) => a !== id) : [...rules.allergens, id] })}>{label}</button>
        })}</div>
        {rules.allergens.length > 0 && <p>With an allergy, always read the label too: the app looks for words in names and ingredients lists, recipes change, and the product data can be wrong.</p>}
      </div>
      {save.error && <p role="alert">Not saved. {save.error.message}</p>}
    </>}
  </section>
}
