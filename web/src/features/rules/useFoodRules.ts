import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { getFoodRules, putFoodRules } from '../../lib/api'
import type { FoodRules, FoodRulesIn } from '../../lib/types'

const queryKey = ['food-rules']

/** The rules, and `change`, which shows at once and saves at once. */
export function useFoodRules() {
  const cache = useQueryClient()
  const query = useQuery({ queryKey, queryFn: getFoodRules, retry: false })
  const save = useMutation({
    // One at a time: each save carries every rule, so an older one must never land last.
    mutationKey: queryKey, scope: { id: 'food-rules' }, networkMode: 'always',
    mutationFn: ({ after: { halal, no_pork, no_alcohol, allergens, store } }: { before: FoodRules; after: FoodRules }) =>
      putFoodRules({ halal, no_pork, no_alcohol, allergens, store }),
    // The screen may never show a rule that is not in force.
    onError: (_, { before }) => cache.setQueryData(queryKey, before),
    // Once the last quick change is in: read the rules back now, and ideas and swaps when next shown.
    onSettled: () => {
      if (cache.isMutating({ mutationKey: queryKey }) !== 1) return
      void cache.invalidateQueries({ refetchType: 'none' })
      void cache.invalidateQueries({ queryKey })
    },
  })
  function change(some: Partial<FoodRulesIn>) {
    const before = cache.getQueryData<FoodRules>(queryKey)
    if (!before) return
    void cache.cancelQueries({ queryKey })
    const after = { ...before, ...some }
    cache.setQueryData(queryKey, after)
    save.mutate({ before, after })
  }
  return { query, change, save }
}
