// Display-only geometry: the server sends each slice's share, this turns it into a drawing.
import type { PlateSlice, PlateView } from '../../lib/types'

const FULL = 102
/** The weight that fills the small plate of one dish. */
const DISH_G = 520

export interface Piece {
  slice: PlateSlice
  d: string
  /** The middle of the slice, for its name and its tip. */
  x: number
  y: number
  /** null: no room for the name. */
  label: string | null
}

const at = (r: number, angle: number) => `${(r * Math.sin(angle)).toFixed(2)} ${(-r * Math.cos(angle)).toFixed(2)}`

export function slicePaths({ fill, slices }: PlateView): Piece[] {
  const r = Number((Number(fill) * FULL).toFixed(2))
  let end = 0
  return slices.map((slice) => {
    const start = end
    const width = Number(slice.share) * Math.PI * 2
    end += width
    const middle = start + width / 2
    return {
      slice,
      d: width > 6.28 ? `M0 ${-r}A${r} ${r} 0 1 1 -.01 ${-r}z` : `M0 0L${at(r, start)}A${r} ${r} 0 ${width > Math.PI ? 1 : 0} 1 ${at(r, end)}z`,
      x: width > 6.28 ? 0 : r * 0.7 * Math.sin(middle),
      y: width > 6.28 ? 0 : -r * 0.7 * Math.cos(middle),
      label: slice.name && slice.name.length <= 14 && width * r > 40 ? slice.name : null,
    }
  })
}

/** The dish being tried, alone on a small plate. */
export function dishOf({ slices }: PlateView): PlateView {
  const fresh = slices.filter((s) => s.fresh)
  const sum = (value: (s: PlateSlice) => string) => fresh.reduce((total, s) => total + Number(value(s)), 0)
  const share = sum((s) => s.share)
  return {
    fill: String(Math.min(1, Math.sqrt(sum((s) => s.lower) / DISH_G))),
    slices: fresh.map((s) => ({ ...s, fresh: false, share: String(Number(s.share) / share) })),
  }
}
