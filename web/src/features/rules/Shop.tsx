import './rules.css'
import { useFoodRules } from './useFoodRules'

/** The shops most products in the catalogue name, most products first. */
const SHOPS = ['Leclerc', 'Carrefour', 'Magasins U', 'Auchan', 'Intermarché', 'Cora', 'Franprix', 'Monoprix', 'Casino', 'Lidl', 'Aldi']

export function Shop() {
  const { query: { data: rules }, change, save } = useFoodRules()
  if (!rules) return null
  const listed = SHOPS.find((shop) => shop.toLowerCase() === rules.store?.toLowerCase())
  return <section aria-label="Shop">
    <header className="rules-head"><h2>Shop</h2><p role="status">{save.isSuccess && 'Saved'}</p></header>
    <p className="soft">Swaps sold there come first.</p>
    <div className="rows"><div className="row">
      <label htmlFor="shop">My shop</label>
      <select id="shop" value={listed ?? rules.store ?? ''} onChange={(e) => change({ store: e.target.value || null })}>
        <option value="">Any shop</option>
        {rules.store && !listed && <option>{rules.store}</option>}
        {SHOPS.map((shop) => <option key={shop}>{shop}</option>)}
      </select>
    </div></div>
    {save.error && <p role="alert">Not saved. {save.error.message}</p>}
  </section>
}
