import type { CSSProperties } from 'react'
import { dateText } from '../../lib/dates'
import type { TrendsWeek } from '../../lib/types'
import { useTip } from '../../ui/useTip'
import { GUIDE_ROWS } from '../coach/guideRows'

/** One line of the guide in one week, as a share of its goal or limit; null when the log cannot say. */
function shareOf(week: TrendsWeek, key: string) {
  const line = week.guide.find((x) => x.key === key)!
  if (!week.logged) return { share: null, more: false, text: 'Nothing logged' }
  // A daily average only means something over complete days.
  if (line.unit === 'g_per_day' && !week.complete_days) return { share: null, more: false, text: 'No complete day' }
  const percent = (value: string) => Math.round((Number(value) / Number(line.target)) * 100)
  const share = percent(line.lower)
  if (!share) return { share, more: false, text: 'None logged' }
  const more = line.upper === null || percent(line.upper) !== share
  return { share, more, text: `${more ? 'At least ' : ''}${share}% of the ${line.kind === 'reach' ? 'goal' : 'limit'}` }
}

/** Twelve weeks of the food guide: a plate a week, filled by area to its share of the goal or limit. */
export function GuideWeeks({ weeks }: { weeks: TrendsWeek[] }) {
  const [tip, showTip] = useTip()
  const lines = weeks[0]!.guide.filter((x) => x.key !== 'oily_fish')
  const nameOf = (key: string) => GUIDE_ROWS[key]?.[0] ?? key
  return <section aria-label="Twelve weeks of the food guide">
    <h2>Twelve weeks of the food guide</h2>
    <p className="soft">One plate a week. A full plate means the goal or the limit was reached.</p>
    <div className="weave" onPointerLeave={(e) => { if (e.pointerType === 'mouse') showTip(null) }}>
      {(['reach', 'limit'] as const).map((kind) => <div key={kind}>
        <h3>{kind === 'reach' ? 'Fill up' : 'Keep low'}</h3>
        {lines.filter((x) => x.kind === kind).map(({ key }) => <div key={key} className={`weave-row f-${GUIDE_ROWS[key]?.[1] ?? 'rest'}`}>
          <span>{nameOf(key)}</span>
          <div role="group" aria-label={nameOf(key)}>{weeks.map((week) => {
            const { share, text } = shareOf(week, key)
            const radius = Math.sqrt(Math.min(100, share ?? 0) / 100) * 70
            return <i key={week.start} className={share === null ? 'gap' : kind === 'limit' && share > 100 ? 'over' : undefined}
              style={{ '--q': `${radius.toFixed(1)}%` } as CSSProperties}
              onPointerEnter={(e) => {
                const { left, top, width } = e.currentTarget.getBoundingClientRect()
                showTip({ x: left + width / 2, y: top, title: text, note: `${nameOf(key)}, ${week === weeks.at(-1) ? 'this week so far' : `week of ${dateText(week.start)}`}` })
              }} />
          })}</div>
        </div>)}
      </div>)}
      <p className="weave-axis"><span>{dateText(weeks[0]!.start)}</span><span>this week</span></p>
    </div>
    {tip}
    <details className="as-table"><summary>Show as a table</summary><div role="region" aria-label="Food guide table" tabIndex={0}><table>
      <caption>Share of the food guide goal or limit, by week</caption>
      <thead><tr><td />{weeks.map((week) => <th key={week.start} scope="col">{week === weeks.at(-1) ? 'This week' : dateText(week.start)}</th>)}</tr></thead>
      <tbody>{lines.map(({ key }) => <tr key={key}><th scope="row">{nameOf(key)}</th>{weeks.map((week) => {
        const { share, more } = shareOf(week, key)
        return <td key={week.start}>{share === null ? '–' : `${more ? '≥ ' : ''}${share}%`}</td>
      })}</tr>)}</tbody>
    </table></div></details>
  </section>
}
