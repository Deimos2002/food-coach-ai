import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { ApiError, getProfile, getTargets } from '../../lib/api'
import { localDay } from '../../lib/dates'
import { formatDec } from '../../lib/format'
import { TabName } from '../../ui/TabName'
import { FoodRulesForm } from '../rules/FoodRulesForm'
import { Shop } from '../rules/Shop'
import { YourData } from '../settings/YourData'
import { SavedMeals } from './SavedMeals'
import './MePage.css'

const GOALS = { lose: 'Eat healthier and lose weight.', maintain: 'Eat healthier.', gain: 'Eat healthier and gain weight.' }
const missing = (error: Error | null) => error instanceof ApiError && error.status === 404

export function MePage() {
  const day = localDay()
  const profile = useQuery({ queryKey: ['profile'], queryFn: getProfile, retry: false })
  const targets = useQuery({ queryKey: ['targets', day], queryFn: () => getTargets(day), retry: false })
  const failed = [profile.error, targets.error].find((error) => error && !missing(error))
  return <div className="split me">
    <main className="lead">
      <TabName>Me</TabName>
      <h1>{!profile.isPending && GOALS[profile.data?.goal ?? 'maintain']}</h1>
      {targets.data && <p>{targets.data.kcal === null ? targets.data.withheld
        : `${formatDec(String(targets.data.kcal), 0)} kcal and ${targets.data.protein_g} g of protein a day.`}</p>}
      {failed && <p role="alert">{failed.message}</p>}
      {missing(profile.error) && <><p>Your calories and protein for a day come from your height, age and weight.</p>
        <Link className="ui-button ui-button--primary" to="/profile">Set your targets</Link></>}
      {profile.data && missing(targets.error) && <p>Your calories and protein also need your weight. <Link to="/profile">Add your weight</Link></p>}
      {profile.data && <Link className="ui-button ui-button--secondary" to="/profile">Change goal</Link>}
      <FoodRulesForm />
    </main>
    <aside className="side" aria-label="Shop, saved meals and data">
      <Shop />
      <SavedMeals />
      <YourData />
      <Link className="me-advanced" to="/me/advanced">Advanced</Link>
    </aside>
  </div>
}
