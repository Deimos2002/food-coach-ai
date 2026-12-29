import { useQuery } from '@tanstack/react-query'
import { getTrends } from '../../lib/api'
import { localDay } from '../../lib/dates'
import { Button } from '../../ui/Button'
import { TabName } from '../../ui/TabName'
import { WeightPanel } from '../weight/WeightPanel'
import { Averages } from './Averages'
import { Burn } from './Burn'
import { GuideWeeks } from './GuideWeeks'
import { trendsSentence } from './trendsSentence'
import './TrendsPage.css'

export function TrendsPage({ today = localDay() }: { today?: string }) {
  const { data, error, isPending, refetch } = useQuery({ queryKey: ['trends', today], queryFn: () => getTrends(today), retry: false })
  return <div className="split trends-page">
    <main className="lead">
      <TabName>Trends</TabName>
      {isPending && <p role="status">Loading trends…</p>}
      {error && <div className="trends-error"><p role="alert">{error.message}</p><Button variant="secondary" onClick={() => void refetch()}>Retry</Button></div>}
      {data && <>
        <h1>{trendsSentence(data, today)}</h1>
        <GuideWeeks weeks={data.weeks} />
      </>}
      <Burn day={today} />
    </main>
    <aside className="side" aria-label="Averages and weight">
      {data && <Averages weeks={data.weeks} targets={data.targets} />}
      <WeightPanel today={today} />
    </aside>
  </div>
}
