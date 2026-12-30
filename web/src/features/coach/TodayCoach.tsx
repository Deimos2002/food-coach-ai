import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { getCoachToday } from '../../lib/api'
import { isoWeekOf } from '../../lib/dates'
import { unbroken } from '../../lib/format'
import type { CoachFeedbackValue, CoachReview, IsoDay } from '../../lib/types'
import { Pill } from '../../ui/Pill'
import './CoachCard.css'
import { useAnswer } from './useAnswer'

function TopAdvice({ review }: { review: CoachReview }) {
  const answer = useAnswer(review)
  const said = review.suggestions.map((_, n) => review.feedback?.[n] ?? null)
  const trying = said.indexOf('will_try')
  const index = trying >= 0 ? trying : said.findIndex((x, n) => x !== 'down' && review.suggestions[n]!.kind !== 'keep_going')
  const advice = review.suggestions[index]
  if (!advice) return null
  const say = (value: CoachFeedbackValue) => { if (!answer.isPending) answer.mutate({ index, value }) }
  return <section className="today-coach" aria-label="Your coach">
    <h2>Your coach</h2>
    {trying >= 0 && <p className="soft">You are trying this</p>}
    <h3>{advice.title}</h3>
    {(trying < 0 || !advice.when) && <p>{unbroken(advice.body)}</p>}
    {advice.when && <p className="advice-when">{advice.when}</p>}
    {answer.error && <p role="alert">{answer.error.message}</p>}
    <div>
      {trying < 0 && <><Pill onClick={() => say('will_try')}>I'll try this</Pill><Pill onClick={() => say('down')}>Not for me</Pill></>}
      <Link className="ui-button ui-button--ghost" to={`/week/${review.iso_week}`}>See why</Link>
    </div>
  </section>
}

/** The one advice that matters most today; it never holds up or replaces the day itself. */
export function TodayCoach({ day }: { day: IsoDay }) {
  const { data } = useQuery({ queryKey: ['coach-today', day], queryFn: () => getCoachToday(day), retry: false })
  if (!data) return null
  if (data.review) return <TopAdvice review={data.review} />
  return <section className="today-coach" aria-label="Your coach">
    <h2>Your coach</h2>
    {data.message ? <p className="soft">{data.message}</p> : data.complete_days < 3
      ? <p className="soft">Your coach needs 3 complete days in a week to say something useful. This week has {data.complete_days}.</p>
      : <><p>Your coach can read {data.iso_week === isoWeekOf(day) ? 'this' : 'last'} week and say what to change first.</p>
        <Link className="ui-button ui-button--secondary" to={`/week/${data.iso_week}`}>Ask your coach</Link></>}
  </section>
}
