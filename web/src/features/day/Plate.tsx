import { useState, type ReactNode } from 'react'
import { formatDec, formatQuantity } from '../../lib/format'
import type { Family, MealView, PlateSlice, PlateView } from '../../lib/types'
import { slicePaths, type Piece } from './plateGeometry'
import { texture, type Texture } from './texture'
import './plate.css'

const FAMILIES: Family[] = ['veg', 'seed', 'fish', 'limit', 'rest']
const lite = 'color-mix(in srgb, var(--c) 66%, white)'
const deep = 'color-mix(in srgb, var(--c) 82%, black)'

/** Each texture: the size of its tile, and what is on it. */
const TILES: Record<Texture, [number, ReactNode]> = {
  coins: [22, <><g fill={lite}><circle cx="6" cy="7" r="6.5" /><circle cx="17" cy="17" r="6.5" /></g><g fill="var(--c)"><circle cx="6" cy="7" r="2" /><circle cx="17" cy="17" r="2" /></g></>],
  dots: [13, <><circle cx="3.5" cy="3.5" r="3" fill={lite} /><circle cx="10" cy="4.5" r="2.6" fill={deep} opacity=".55" /><circle cx="6.5" cy="10" r="3" fill={lite} /></>],
  grain: [16, <g fill={lite}><rect x="1" y="3" width="7" height="2.8" rx="1.4" transform="rotate(24 4 4)" /><rect x="8" y="8" width="7" height="2.8" rx="1.4" transform="rotate(-38 11 9)" /><rect x="2" y="11" width="7" height="2.8" rx="1.4" transform="rotate(70 5 12)" /></g>],
  sticks: [20, <g strokeLinecap="round"><path d="M-2 9L13 -4M7 25L23 11" stroke={lite} strokeWidth="5" /><path d="M2 19L15 7" stroke={deep} strokeWidth="4.5" opacity=".5" /></g>],
  leaf: [24, <><path d="M3 12C5 4 12 3 14 4 13 10 10 14 3 12zM12 22c0-7 5-9 10-8-1 6-4 9-10 8z" fill={lite} /><path d="M4 11.5L12 5M13 21l7-6" stroke={deep} opacity=".6" /></>],
  lines: [14, <path d="M-2 4Q5 9 16 3M-2 11Q5 16 16 10" stroke={lite} strokeWidth="2.2" fill="none" />],
  half: [20, <><path d="M3 9a6 6 0 0 1 12 0z" fill={lite} /><path d="M8 19a5 5 0 0 1 10 0z" fill={deep} opacity=".45" /></>],
  crumb: [15, <><circle cx="4" cy="4" r="1.5" fill={deep} opacity=".35" /><circle cx="11" cy="10" r="1.9" fill={lite} /></>],
}

/** The food textures, once per page; every plate and food mark refers to them. */
export function FoodTextures() {
  return <svg className="food-textures" width="0" height="0" aria-hidden="true"><defs>
    {FAMILIES.flatMap((family) => Object.entries(TILES).map(([name, [size, drawing]]) => (
      <pattern key={family + name} id={`food-${family}-${name}`} className={`f-${family}`} width={size} height={size} patternUnits="userSpaceOnUse">
        <rect width={size} height={size} fill="var(--c)" />{drawing}
      </pattern>)))}
  </defs></svg>
}

const fillOf = ({ family, group, name }: PlateSlice) => (name === null ? `var(--${family})` : `url(#food-${family}-${texture(group, name)})`)

/** A logged food's own small mark, drawn like its slice. */
export function FoodMark({ family = 'rest', group, name }: { family?: Family; group?: string | null; name: string }) {
  return <svg className="food-mark" viewBox="0 0 28 28" aria-hidden="true"><circle cx="14" cy="14" r="14" fill={`url(#food-${family}-${texture(group, name)})`} /></svg>
}

/** A plate small enough to read by its colours alone. */
export function SmallPlate({ plate = { fill: '0', slices: [] } }: { plate?: PlateView }) {
  return <svg className="small-plate" viewBox="-128 -128 256 260" aria-hidden="true">
    <circle cx="3" cy="6" r="122" className="plate-shadow" /><circle r="122" className="plate-china" /><circle r="112" className="plate-rim" strokeWidth="7" />
    {slicePaths(plate).map(({ slice, d }, n) => <path key={n} d={d} fill={`var(--${slice.family})`} className="plate-cut" strokeWidth="3" />)}
  </svg>
}

const amount = ({ lower, upper }: PlateSlice) => {
  const from = formatDec(lower, 0)
  return upper === null ? `at least ${from} g` : lower === upper ? `${from} g` : `${from} to ${formatDec(upper, 0)} g`
}
const title = ({ name, foods }: PlateSlice) => name ?? `${foods} small foods`

const DRINKS = ['drink', 'juice', 'sugary_drink', 'alcohol']

/** The day's solid food on a laid table, each food a slice as big as its weight; drinks are named under it. */
export function DayPlate({ plate, meals = [] }: { plate: PlateView; meals?: MealView[] }) {
  const [tip, setTip] = useState<Piece | null>(null)
  const items = meals.flatMap((meal) => meal.items)
  const drinks = items.filter((x) => DRINKS.includes(x.group ?? ''))
  const nothing = !items.length ? 'Nothing yet' : drinks.length === items.length ? 'Only drinks logged' : 'No solid food yet'
  const pieces = slicePaths(plate)
  const label = pieces.length ? `Your plate by weight: ${pieces.map(({ slice }) => `${title(slice)}, ${amount(slice)}${slice.fresh ? ', being tried' : ''}`).join('; ')}` : items.length ? `An empty plate: ${nothing.toLowerCase()}` : 'An empty plate'
  return <><div className="table-cloth"><div className="day-plate">
    <svg viewBox="0 0 375 312" role="img" aria-label={label} onPointerLeave={(e) => { if (e.pointerType === 'mouse') setTip(null) }}>
      <path className="cutlery" transform="translate(26 156)" d="M-9 -88v34c0 9 5 13 6 14l-1.5 114c0 7 9 7 9 0l-1.5 -114c1 -1 6 -5 6 -14v-34h-3v30h-3v-30h-3v30h-3v-30z" />
      <path className="cutlery" transform="translate(350 156)" d="M-6 -88c11 6 13 40 9 86l-2 0 1.5 74c0 8 -9 8 -9 0z" />
      <g transform="translate(188 153) scale(1.13)">
        <circle cx="5" cy="9" r="122" className="plate-shadow" /><circle r="122" className="plate-china" onPointerDown={() => setTip(null)} />
        <circle r="114" className="plate-rim" strokeWidth="2.5" /><circle r="104" className="plate-well" strokeWidth="2" />
        {pieces.map((piece, n) => <path key={n} data-slice d={piece.d} fill={fillOf(piece.slice)} className={`plate-cut${piece.slice.fresh ? ' fresh' : ''}`} strokeWidth="2.5" onPointerEnter={() => setTip(piece)} />)}
        {pieces.map((piece, n) => piece.label && <text key={n} x={piece.x.toFixed(1)} y={(piece.y + 4).toFixed(1)} textAnchor="middle">{piece.label}</text>)}
        {!pieces.length && <text textAnchor="middle" y="4">{nothing}</text>}
      </g>
    </svg>
    {tip && <p className="plate-tip" style={{ left: `${(188 + 1.13 * tip.x) / 3.75}%`, top: `${(153 + 1.13 * tip.y) / 3.12}%` }}><b>{title(tip.slice)}</b><span>{amount(tip.slice)}</span></p>}
  </div></div>
    <p className="plate-caption">Solid food by weight.{drinks.length > 0 && ` Drinks: ${drinks.map((x) => `${x.name.split(',')[0]}, ${formatQuantity(x.quantity)}`).join('; ')}.`}</p>
  </>
}

/** What the colours mean. */
export function PlateKey() {
  const names: Record<Family, string> = { veg: 'Fruit, veg', seed: 'Whole grains, beans, nuts', fish: 'Fish', limit: 'Keep low', rest: 'Everything else, or not known' }
  return <ul className="plate-key" aria-label="Colours">{FAMILIES.map((f) => <li key={f} className={`f-${f}`}>{names[f]}</li>)}</ul>
}
