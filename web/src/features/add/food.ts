import type { Dec, Family, Portion, SearchResult, Unit } from '../../lib/types'

export const shownName = (r: { name: string; name_en?: string | null }) => r.name_en ?? r.name

/** What the quantity form needs about the picked product. */
export interface PickedProduct {
  product_id: number
  name: string
  basis_unit: Unit
  portions: Portion[]
  family?: Family
  group?: string | null
  /** Prefill from a recent item, if any. */
  last_amount?: Dec
  last_unit?: Unit
}

export const toPicked = ({ product_id, name, name_en, basis_unit, portions, family, group }: Pick<SearchResult, 'product_id' | 'name' | 'name_en' | 'basis_unit' | 'portions' | 'family' | 'group'>): PickedProduct =>
  ({ product_id, name: shownName({ name, name_en }), basis_unit, portions, family, group })
