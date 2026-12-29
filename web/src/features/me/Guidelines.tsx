import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { listCards, unverifyCard, verifyCard } from '../../lib/api'
import { Button } from '../../ui'

/** The coach quotes a guideline only once its quote was checked against the source. */
export function Guidelines() {
  const cache = useQueryClient()
  const { data, error } = useQuery({ queryKey: ['cards'], queryFn: listCards })
  const mark = useMutation({
    mutationFn: ({ id, checked }: { id: string; checked: boolean }) => (checked ? verifyCard(id) : unverifyCard(id)),
    onSuccess: () => Promise.all([['cards'], ['week']].map((queryKey) => cache.invalidateQueries({ queryKey }))),
  })
  const problem = error ?? mark.error
  return <section aria-label="Guidelines">
    <h2>Guidelines</h2>
    <p className="soft">The coach quotes one only after you check that its source says it.</p>
    {problem && <p role="alert">{problem.message}</p>}
    <ul className="guidelines">
      {data?.map((card) => {
        const checked = card.verified_by_user_at !== null
        return <li key={card.id}>
          <q>{card.quote}</q>
          <small><a href={card.url} target="_blank" rel="noreferrer">{card.title}</a> {card.source_org}, {checked ? 'checked by you' : 'not checked yet'}</small>
          <Button variant="secondary" disabled={mark.isPending} onClick={() => mark.mutate({ id: card.id, checked: !checked })}>{checked ? 'Take back' : 'The source says this'}</Button>
        </li>
      })}
    </ul>
  </section>
}
