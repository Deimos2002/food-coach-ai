import { useMutation, useQueryClient } from '@tanstack/react-query'
import { sendCoachFeedback } from '../../lib/api'
import type { CoachFeedbackValue, CoachResponse, CoachReview } from '../../lib/types'

/** Answers a suggestion, and lets both Week and Today know. */
export function useAnswer(review: CoachReview) {
  const cache = useQueryClient()
  return useMutation({
    mutationFn: ({ index, value }: { index: number; value: CoachFeedbackValue }) => sendCoachFeedback(review.id, index, value),
    onSuccess: (_, { index, value }) => {
      cache.setQueryData<CoachResponse | null>(['coach', review.iso_week], (old) => old && 'review' in old
        ? { ...old, review: { ...old.review, feedback: old.review.suggestions.map((_, n) => (n === index ? value : old.review.feedback?.[n] ?? null)) } } : old)
      return cache.invalidateQueries({ queryKey: ['coach-today'] })
    },
  })
}
