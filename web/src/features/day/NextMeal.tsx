import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { createMeal, getMealIdeas } from '../../lib/api'
import { formatDec } from '../../lib/format'
import type { DayView, IsoDay, MealIdea, MealType } from '../../lib/types'
import { Pill } from '../../ui/Pill'
import { MealTemplateSheet } from '../add/MealTemplateSheet'
import { mealsToCome } from './mealsToCome'

/** "What to eat next": up to three dishes that fit what is left of the day and of the week. */
export function NextMeal({ day, meals, hour = new Date().getHours() }: { day: IsoDay; meals: DayView['meals']; hour?: number }) {
  const qc = useQueryClient()
  const open = mealsToCome(meals, hour)
  const [chosen, setChosen] = useState<MealType | null>(null)
  const meal = chosen && open.includes(chosen) ? chosen : open[0]
  // Under 'day' so that logging a food refreshes the ideas too.
  const ideas = useQuery({ queryKey: ['day', day, 'ideas', meal], queryFn: () => getMealIdeas(day, meal!), enabled: meal !== undefined, retry: false })
  const [sheet, setSheet] = useState<{ mealId: number; idea: MealIdea } | null>(null)
  const start = useMutation({
    mutationFn: async (idea: MealIdea) => ({
      idea, mealId: meals.find((m) => m.meal_type === meal)?.meal_id ?? (await createMeal(day, meal!)).meal_id,
    }),
    onSuccess: setSheet,
    onSettled: () => qc.invalidateQueries({ queryKey: ['day', day], exact: true }),
  })
  const close = () => setSheet(null)
  const left = ideas.data?.left_out ?? 0
  return <>{meal && <section className="next-meal" aria-label="What to eat next">
    <h2>What to eat next</h2>
    {open.length > 1 && <div role="group" aria-label="Meal">
      {open.map((m) => <Pill key={m} selected={m === meal} onClick={() => setChosen(m)}>{m[0]!.toUpperCase() + m.slice(1)}</Pill>)}
    </div>}
    {ideas.isPending && <p role="status">Looking for ideas…</p>}
    {(ideas.error ?? start.error) && <p role="alert">{(ideas.error ?? start.error)!.message}</p>}
    {ideas.data?.suggestions.length === 0 && <p>No dish fits right now.</p>}
    <ol>
      {ideas.data?.suggestions.map((idea) => <li key={idea.template_id}>
        <button type="button" disabled={start.isPending} onClick={() => start.mutate(idea)}>
          <strong>{idea.name}</strong>
          <span>{formatDec(idea.kcal, 0)} kcal{Number(idea.scale) !== 1 && `, ${formatDec(idea.scale, 2)} ${Number(idea.scale) > 1 ? 'servings' : 'serving'}`}</span>
        </button>
        {idea.reasons.length > 0 && <p>{idea.reasons.join(' ')}</p>}
        {idea.cautions.length > 0 && <p className="caution">{idea.cautions.join(' ')}</p>}
      </li>)}
    </ol>
    {left > 0 && <small>{left} {left === 1 ? 'dish' : 'dishes'} left out by your food rules</small>}
  </section>}
  {/* Outside the section: it stays open while its own foods end the meal "to come". */}
  {sheet && <MealTemplateSheet templateId={sheet.idea.template_id} scale={sheet.idea.scale} mealId={sheet.mealId} day={day} onBack={close} onClose={close} />}</>
}
