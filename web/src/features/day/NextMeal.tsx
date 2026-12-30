import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { formatDec } from '../../lib/format'
import type { DayView, IsoDay, MealIdea } from '../../lib/types'
import { Button } from '../../ui/Button'
import { Pill } from '../../ui/Pill'
import { MealTemplateSheet } from '../add/MealTemplateSheet'
import { gains } from './gains'
import { headline } from './headline'
import { MEAL_NAMES, mealFor } from './mealFor'
import { SmallPlate } from './Plate'
import { dishOf } from './plateGeometry'
import type { useNextMeal } from './useNextMeal'

/** Dishes that fit what is left of the day and of the week; tapping one tries it on the plate. */
export function NextMeal({ day, view, next }: { day: IsoDay; view: DayView; next: ReturnType<typeof useNextMeal> }) {
  const { open, meal, ideas, tried, add } = next
  const qc = useQueryClient()
  const [sheet, setSheet] = useState<{ mealId: number; idea: MealIdea } | null>(null)
  const change = useMutation({
    mutationFn: async (idea: MealIdea) => ({ idea, mealId: await mealFor(day, meal!, view.meals) }),
    onSuccess: setSheet,
    onSettled: () => qc.invalidateQueries({ queryKey: ['day', day], exact: true }),
  })
  const close = () => setSheet(null)
  const left = ideas.data?.left_out ?? 0
  const error = ideas.error ?? change.error
  return <>{meal && <section className="next-meal" aria-labelledby="next-meal">
    <h2 id="next-meal">For {meal === 'snack' ? 'a snack' : meal}</h2>
    {open.length > 1 && <div role="group" aria-label="Meal">
      {open.map((m) => <Pill key={m} selected={m === meal} onClick={() => next.choose(m)}>{MEAL_NAMES[m]}</Pill>)}
    </div>}
    {ideas.isPending && <p role="status">Looking for ideas…</p>}
    {error && <p role="alert">{error.message}</p>}
    {ideas.data && <p className="soft">{ideas.data.suggestions.length ? 'Tap one to try it on your day.' : 'No dish fits right now.'}</p>}
    <ul>
      {ideas.data?.suggestions.map((idea) => <li key={idea.template_id}>
        <button className="idea" type="button" aria-expanded={idea === tried} onClick={() => next.tryOn(idea)}>
          <SmallPlate plate={dishOf(idea.plate)} /><span>{idea.name}</span><small>{formatDec(idea.kcal, 0)} kcal</small>
        </button>
        {idea === tried && <div className="idea-more">
          {idea.reasons.length > 0 && <p>{idea.reasons.join(' ')}</p>}
          <p className="soft">{gains(view.goals.lines, idea.goals.lines)}</p>
          {idea.cautions.length > 0 && <p className="soft">{idea.cautions.join(' ')}</p>}
          {idea.notes.length > 0 && <p>Your food rules: {idea.notes.join('; ')}.</p>}
          <div>
            <Button variant="secondary" disabled={add.isPending || change.isPending} onClick={() => change.mutate(idea)}>Change amounts</Button>
          </div>
        </div>}
        {idea === tried && <section className="preview-bar" aria-label="Preview">
          <p><b>Preview</b> {idea.name}, {formatDec(idea.kcal, 0)} kcal</p>
          {add.error ? <p role="alert">Nothing was added: {add.error.message}</p>
            : <p className="soft">{headline(idea.goals.lines, { logged: true, trying: meal })}</p>}
          <div>
            <Button disabled={add.isPending} onClick={() => add.mutate({ idea, meal })}>Add to {meal}</Button>
            <Button variant="secondary" disabled={add.isPending} onClick={next.cancel}>Cancel</Button>
          </div>
        </section>}
      </li>)}
    </ul>
    {left > 0 && <small>{left} {left === 1 ? 'dish' : 'dishes'} left out by your food rules</small>}
  </section>}
  {/* Outside the section: it stays open while its own foods end the meal "to come". */}
  {sheet && <MealTemplateSheet templateId={sheet.idea.template_id} scale={sheet.idea.scale} mealId={sheet.mealId} day={day} to={meal ? ` to ${meal}` : ''} onClose={close} />}</>
}
