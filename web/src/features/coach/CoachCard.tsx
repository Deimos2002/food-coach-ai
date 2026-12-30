import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { ApiError, generateCoachReview, getCoachReview } from '../../lib/api'
import { unbroken } from '../../lib/format'
import type { CoachFeedbackValue, CoachResponse, CoachReview, CoachSuggestion } from '../../lib/types'
import { Button } from '../../ui/Button'
import { Pill } from '../../ui/Pill'
import { AdviceFigure } from './AdviceFigure'
import './CoachCard.css'
import { NoteFigure } from './NoteFigure'
import { useAnswer } from './useAnswer'

const ANSWERS: [CoachFeedbackValue, string][] = [['will_try', "I'll try this"], ['up', 'Helpful'], ['down', 'Not for me']]
const NOTED: Record<CoachFeedbackValue, string> = {
  will_try: 'Noted. It stays on Today as a reminder.', up: 'Noted.', down: "Noted. It won't show on Today.",
}
const shortDay = (day: string) => new Date(`${day}T12:00:00`).toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric' })

function Advice({ suggestion, review, index }: { suggestion: CoachSuggestion; review: CoachReview; index: number }) {
  const answer = useAnswer(review)
  const said = answer.variables && answer.isSuccess ? answer.variables.value : review.feedback?.[index]
  const facts = review.fact_sheet.facts.filter((fact) => suggestion.fact_ids.includes(fact.id))
  const { why, when, sources = [] } = suggestion
  if (suggestion.kind === 'keep_going') return <article className="advice"><h3>{suggestion.title}</h3><p>{unbroken(suggestion.body)}</p></article>
  return (
    <article className="advice">
      <h3>{suggestion.title}</h3>
      <p>{unbroken(suggestion.body)}</p>
      {when && <p className="advice-when">{when}</p>}
      {why === undefined ? <AdviceFigure suggestion={suggestion} sheet={review.fact_sheet} />
        : <p className="advice-why">{unbroken(why)}{sources.map((x) => <span key={x.url}> <a href={x.url} target="_blank" rel="noreferrer">{x.title}</a></span>)}</p>}
      <div role="group" aria-label={`Your answer: ${suggestion.title}`} className="advice-answers">
        {ANSWERS.map(([value, label]) => <Pill key={value} selected={said === value}
          onClick={() => { if (!answer.isPending) answer.mutate({ index, value }) }}>{label}</Pill>)}
      </div>
      {answer.isSuccess && said && <p role="status" className="soft">{NOTED[said]}</p>}
      {answer.error && <p role="alert">{answer.error.message}</p>}
      {(why === undefined || facts.length > 0) && <details>
        <summary>{why === undefined ? 'Why this?' : 'The figures behind it'}</summary>
        <ul aria-label="Figures behind it">
          {facts.map((fact) => <li key={fact.id}>
            <p>{fact.message}</p>
            {fact.days.length > 0 && <p>From {fact.days.map(shortDay).join(', ')}.</p>}
            {fact.unknown_for.length > 0 && <p>Not known for: {fact.unknown_for.join(', ')}</p>}
            {fact.additions_undeclared.length > 0 &&
              <p>Logged without the salt or fat used in cooking: {fact.additions_undeclared.join(', ')}</p>}
          </li>)}
        </ul>
        {why === undefined && sources.length > 0 && <ul aria-label="Sources">
          {sources.map((source) => <li key={`${source.url}:${source.locator}`}>
            <a href={source.url} target="_blank" rel="noreferrer">{source.title}</a> ({source.locator})
          </li>)}
        </ul>}
      </details>}
    </article>
  )
}

export interface CoachCardProps {
  isoWeek: string
  completeDays: number
  /** Offered while this week has too few complete days. */
  onLastWeek?: () => void
}

function WeekCoach({ isoWeek, completeDays, onLastWeek }: CoachCardProps) {
  const cache = useQueryClient()
  const [regenerateBlocked, setRegenerateBlocked] = useState(false)
  const key = ['coach', isoWeek]
  const query = useQuery({
    queryKey: key,
    queryFn: async () => {
      try { return await getCoachReview(isoWeek) }
      catch (error) {
        if (error instanceof ApiError && error.status === 404) return null
        throw error
      }
    },
    retry: false,
    enabled: completeDays >= 3,
    // The server says when a question was given up on, so this ends; a hidden tab does not ask.
    refetchInterval: (q) => q.state.data?.status === 'in_progress' ? 2000 : false,
  })
  const generate = useMutation({
    mutationFn: (regenerate: boolean) => generateCoachReview(isoWeek, regenerate),
    onSuccess: (response) => cache.setQueryData<CoachResponse>(key, response),
    onError: (error) => {
      if (error instanceof ApiError && error.status === 409) setRegenerateBlocked(true)
      // The answer may still be on its way, or in: ask the server, not the lost connection.
      else void cache.invalidateQueries({ queryKey: key })
    },
  })
  const response = query.data
  const insufficient = completeDays < 3 || response?.status === 'insufficient_data'
  const count = response?.status === 'insufficient_data' ? response.complete_days : completeDays
  const review = response && 'review' in response ? response.review : null
  const main = review?.suggestions[0]
  const busy = generate.isPending || response?.status === 'in_progress'
  /** Nothing to show, but the question can be put afresh. */
  const reask = response?.status === 'expired' || response?.status === 'outdated'
  const limited = regenerateBlocked || (review !== null && review.generation_no >= 2)
  const error = query.error ?? (regenerateBlocked ? null : generate.error)
  return (
    <section aria-label="Your coach" className="coach">
      <h2 id="coach" tabIndex={-1}>Your coach</h2>
      {response?.status === 'not_offered' ? <p role="note">{response.message}</p> : insufficient ? <>
        <p>Your coach needs 3 complete days to say something useful. This week has {count}.</p>
        {onLastWeek && <Button variant="secondary" onClick={onLastWeek}>Go to last week</Button>}
      </> : <>
        {query.isLoading && <p role="status">Loading…</p>}
        {error && <p role="alert">{error.message}</p>}
        {query.isError && <Button variant="secondary" onClick={() => void query.refetch()}>Try again</Button>}
        {(response?.status === 'nothing_to_suggest' || response?.status === 'unavailable' || reask) && !busy &&
          <p role="note">{response.message}</p>}
        {busy && <p role="status" className="coach-busy">Reading your week. This takes up to a minute.</p>}
        {!busy && reask && <Button onClick={() => generate.mutate(false)}>{response.status === 'expired' ? 'Ask again' : 'Ask your coach'}</Button>}
        {!busy && response === null && <>
          <p>Your coach picks what to change first, and an AI writes it up. The AI gets a few lines on this week's meals and on how the last step went. Your food rules and allergies are not sent.</p>
          <Button onClick={() => generate.mutate(false)}>Ask your coach</Button>
        </>}
        {main?.opening && <p className="coach-opening">{unbroken(main.opening)}</p>}
        {main?.figure ? <NoteFigure figure={main.figure} /> : main?.why && review && <AdviceFigure suggestion={main} sheet={review.fact_sheet} />}
        {review?.suggestions.map((suggestion, index) => (
          <Advice key={`${review.id}:${index}`} suggestion={suggestion} review={review} index={index} />
        ))}
        {review?.source === 'llm' && <p className="soft">Written by AI from your log on {new Date(review.created_at).toLocaleDateString('en-GB', { day: 'numeric', month: 'long' })}. The app checked its numbers, foods and meals against your log. The line under each advice that gives the figures is the app's own.</p>}
        {!busy && (response?.status === 'ok' || response?.status === 'unavailable') && !limited &&
          <Button variant="secondary" onClick={() => generate.mutate(true)}>Ask again</Button>}
        {limited && <p className="soft">You have asked twice, the most for one week.</p>}
      </>}
    </section>
  )
}

/** Week-scoped mutation state must not leak when the selected week changes. */
export function CoachCard(props: CoachCardProps) {
  return <WeekCoach key={props.isoWeek} {...props} />
}
