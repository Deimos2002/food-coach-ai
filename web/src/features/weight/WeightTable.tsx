import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { confirmWeight, deleteWeight, putWeight } from '../../lib/api'
import { dateText } from '../../lib/dates'
import { formatDec } from '../../lib/format'
import type { WeightTrendPoint } from '../../lib/types'
import { Button } from '../../ui/Button'

function Row({ point }: { point: WeightTrendPoint }) {
  const cache = useQueryClient()
  const [editing, setEditing] = useState(false)
  const [kg, setKg] = useState('')
  const [deleting, setDeleting] = useState(false)
  const day = dateText(point.day)
  const onSuccess = async () => {
    setEditing(false)
    await Promise.all([
      cache.invalidateQueries({ queryKey: ['weight-trend'] }),
      cache.invalidateQueries({ queryKey: ['targets'] }),
    ])
  }
  const edit = useMutation({ mutationFn: () => putWeight(point.day, kg.trim().replace(',', '.'), true), onSuccess })
  const remove = useMutation({ mutationFn: () => deleteWeight(point.day), onSuccess })
  const confirm = useMutation({ mutationFn: () => confirmWeight(point.day), onSuccess })
  const pending = edit.isPending || remove.isPending || confirm.isPending
  const error = edit.error ?? remove.error ?? confirm.error
  const open = () => {
    setKg(point.kg.replace('.', ','))
    setDeleting(false)
    setEditing(!editing)
    edit.reset()
  }
  return <>
    <tr>
      <th scope="row">{day}</th><td>{formatDec(point.kg)} kg</td><td>{point.flagged ? '–' : `${formatDec(point.trend)} kg`}</td>
      <td><Button variant="ghost" disabled={pending} aria-label={`Edit weight of ${day}`} aria-expanded={editing} onClick={open}>Edit</Button></td>
    </tr>
    {(point.flagged || editing || error) && <tr className="weight-more"><td colSpan={4}>
      {point.flagged && <div><p>Far from the trend, so left out of it.</p>{point.suggest_confirm && <p>The one before was too. A real change?</p>}
        <Button variant="secondary" disabled={pending} onClick={() => confirm.mutate()}>It is right</Button></div>}
      {editing && !deleting && <form className="weight-form" onSubmit={(e) => { e.preventDefault(); if (!pending) edit.mutate() }}>
        <label>Weight on {day} (kg)<input required inputMode="decimal" disabled={pending} value={kg} onChange={(e) => setKg(e.target.value)} /></label>
        <Button type="submit" disabled={pending}>Save</Button>
        <Button type="button" variant="secondary" disabled={pending} onClick={() => setDeleting(true)}>Delete</Button>
      </form>}
      {editing && deleting && <div role="group" aria-label={`Delete the weight of ${day}`}>
        <p>Delete the weight of {day}?</p>
        <Button variant="danger" disabled={pending} onClick={() => remove.mutate()}>Yes, delete it</Button>
        <Button variant="secondary" disabled={pending} onClick={() => setDeleting(false)}>Keep it</Button>
      </div>}
      {error && <p role="alert">{error.message}</p>}
    </td></tr>}
  </>
}

/** The last thirty weigh-ins, newest first, each one open to correction. */
export function WeightTable({ points }: { points: WeightTrendPoint[] }) {
  const recent = points.slice(-30).toReversed()
  return <details className="as-table weight-table" open={recent.some((p) => p.flagged)}><summary>Show as a table</summary><div><table aria-label="Weigh-ins">
    <thead><tr><th scope="col">Day</th><th scope="col">Weigh-in</th><th scope="col">Trend</th><td /></tr></thead>
    <tbody>{recent.map((p) => <Row key={p.day} point={p} />)}</tbody>
  </table></div></details>
}
