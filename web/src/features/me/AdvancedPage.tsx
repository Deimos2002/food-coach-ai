import { Link } from 'react-router-dom'
import { PageHeader } from '../../ui'
import { CoachOps } from '../coach/CoachOps'
import '../rules/rules.css'
import { TrialStats } from '../settings/TrialStats'
import './AdvancedPage.css'
import { Guidelines } from './Guidelines'

export function AdvancedPage() {
  return <main className="advanced">
    <PageHeader title="Advanced" />
    <div className="rows">
      <Link className="row" to="/aliases">Aliases, your own words for a food</Link>
    </div>
    <Guidelines />
    <TrialStats />
    <CoachOps />
  </main>
}
