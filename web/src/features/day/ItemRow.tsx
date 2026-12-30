import { formatQuantity } from '../../lib/format'
import type { ItemView } from '../../lib/types'
import { FoodMark } from './Plate'

export interface ItemRowProps {
  item: ItemView
  onEdit?: (item: ItemView) => void
}

/** One logged food; the whole row opens it for a change. */
export function ItemRow({ item, onEdit }: ItemRowProps) {
  const merged = item.requested_product_id !== item.resolved_product_id
  const content = <><FoodMark family={item.family} group={item.group} name={item.name} /><span>{item.name}{!item.nutrients.energy_kcal?.known && <small>calories not known</small>}</span> <span>{formatQuantity(item.quantity)}</span></>
  return (
    <li className="item-row">
      {onEdit ? <button type="button" title="Change or remove" onClick={() => onEdit(item)}>{content}</button> : <div>{content}</div>}
      {merged && <span role="status">product since merged / updated</span>}
    </li>
  )
}
