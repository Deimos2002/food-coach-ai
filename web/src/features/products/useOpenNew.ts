import { useQueryClient } from '@tanstack/react-query'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { returnTarget } from './returnTarget'

/** After a product is made or imported: back to the meal it was for, else to its page. */
export function useOpenNew() {
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const cache = useQueryClient()
  return async ({ product_id }: { product_id: number }) => {
    await cache.invalidateQueries({ queryKey: ['search'] })
    const target = returnTarget(params)
    if (target) navigate(target.path, { state: { reopenMealId: target.mealId, productId: product_id } })
    else navigate(`/products/${product_id}`)
  }
}
