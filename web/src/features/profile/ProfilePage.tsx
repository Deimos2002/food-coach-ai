import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { ApiError, getProfile, putProfile, weightTrend } from '../../lib/api'
import { localDay } from '../../lib/dates'
import { inputDec } from '../../lib/format'
import type { Profile } from '../../lib/types'
import { Button, PageHeader } from '../../ui'
import { Choice } from '../../ui/Choice'
import '../rules/rules.css'
import './profile.css'
import { TargetsCard } from './TargetsCard'

const defaults: Profile = { sex: 'male', birth_year: 1996, height_cm: '', activity: '1.2', goal: 'maintain', pace_pct_per_week: '0.5' }

const dec = (value: string) => value.trim().replace(',', '.')

/** `kg` is the last weigh-in: without one there are no targets, so the form asks for it. */
function ProfileForm({ initial, kg }: { initial: Profile; kg?: string }) {
  const cache = useQueryClient()
  const [form, setForm] = useState({ ...initial, birth_year: String(initial.birth_year), kg: inputDec(kg ?? ''), height_cm: inputDec(initial.height_cm), pace_pct_per_week: inputDec(initial.pace_pct_per_week) })
  const [saved, setSaved] = useState(false)
  const mutation = useMutation({
    // One request: a height that is refused does not leave a new weight behind.
    mutationFn: ({ kg: weight, ...profile }: Profile & { kg: string }) =>
      putProfile(weight === dec(inputDec(kg ?? '')) ? profile : { ...profile, kg: weight, day: localDay() }),
    onSuccess: async (data) => {
      cache.setQueryData(['profile'], data)
      setSaved(true)
      // Every page draws its goals from these.
      await cache.invalidateQueries()
    },
  })
  type Field = keyof typeof form
  const errors: Partial<Record<Field, string>> = {}
  if (mutation.error instanceof ApiError && mutation.error.status === 422) {
    const body = mutation.error.body as { detail?: { loc?: unknown[]; msg?: string }[] } | null
    if (Array.isArray(body?.detail)) {
      for (const item of body.detail) {
        const field = item.loc?.at(-1)
        if (typeof field === 'string' && field in form && typeof item.msg === 'string') errors[field as Field] = item.msg
      }
    }
  }
  function update(field: Field, value: string) {
    setForm({ ...form, [field]: value })
    setSaved(false)
    mutation.reset()
  }
  function validation(field: Field) {
    return { 'aria-invalid': !!errors[field], 'aria-describedby': errors[field] ? `${field}-error` : undefined }
  }
  function error(field: Field) {
    return errors[field] && <p id={`${field}-error`} role="alert">{errors[field]}</p>
  }
  return <form className="profile-form" onSubmit={(e) => {
    e.preventDefault()
    if (mutation.isPending) return
    mutation.mutate({ ...form, birth_year: parseInt(form.birth_year, 10), kg: dec(form.kg), height_cm: dec(form.height_cm), pace_pct_per_week: dec(form.pace_pct_per_week) })
  }}>
    <fieldset disabled={mutation.isPending}>
      <Choice label="Your weight should" value={form.goal} onChange={(goal) => update('goal', goal)}
        options={[['lose', 'Go down'], ['maintain', 'Stay'], ['gain', 'Go up']]} />{error('goal')}
      <div className="rows">
        {form.goal !== 'maintain' && <><label className="row"><span>How fast, in % of your weight a week, 1 at most</span> <input required inputMode="decimal" value={form.pace_pct_per_week} onChange={(e) => update('pace_pct_per_week', e.target.value)} {...validation('pace_pct_per_week')} /></label>{error('pace_pct_per_week')}</>}
        <label className="row">Weight today (kg) <input required inputMode="decimal" value={form.kg} onChange={(e) => update('kg', e.target.value)} {...validation('kg')} /></label>{error('kg')}
        <label className="row">Height (cm) <input required inputMode="decimal" value={form.height_cm} onChange={(e) => update('height_cm', e.target.value)} {...validation('height_cm')} /></label>{error('height_cm')}
        <label className="row">Birth year <input required inputMode="numeric" pattern="[0-9]{4}" title="Four digits" value={form.birth_year} onChange={(e) => update('birth_year', e.target.value)} {...validation('birth_year')} /></label>{error('birth_year')}
        <label className="row">Sex <select value={form.sex} onChange={(e) => update('sex', e.target.value)} {...validation('sex')}>
          <option value="male">Male</option><option value="female">Female</option>
        </select></label>{error('sex')}
        <label className="row">Activity <select value={form.activity} onChange={(e) => update('activity', e.target.value)} {...validation('activity')}>
          <option value="1.2">Mostly sitting</option><option value="1.375">Sport 1 to 3 days a week</option>
          <option value="1.55">Sport 3 to 5 days a week</option><option value="1.725">Hard sport most days</option>
        </select></label>{error('activity')}
      </div>
      <Button type="submit">Save profile</Button>
    </fieldset>
    {mutation.error && !Object.keys(errors).length && <p role="alert">{mutation.error.message}</p>}
    {saved && <p role="status">Profile saved.</p>}
  </form>
}

export function ProfilePage() {
  const query = useQuery({ queryKey: ['profile'], queryFn: getProfile })
  const weights = useQuery({ queryKey: ['weight-trend'], queryFn: weightTrend })
  const missing = query.error instanceof ApiError && query.error.status === 404
  const failed = missing ? weights.error : query.error ?? weights.error
  return <div className="split">
    <main className="lead">
    <PageHeader title="Your targets" />
    {failed ? <p role="alert">{failed.message}</p> : (query.isPending || weights.isPending) ?
      <p role="status">Loading profile…</p> : <ProfileForm initial={query.data ?? defaults} kg={weights.data?.at(-1)?.kg} />}
    </main>
    <aside className="side" aria-label="Your day"><TargetsCard /></aside>
  </div>
}
