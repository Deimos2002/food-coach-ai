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

/** Whether two names, about 7 units a letter and 15 high, would touch. */
const touch = (a: Piece, b: Piece) => Math.abs(a.y - b.y) < 15 && Math.abs(a.x - b.x) < (a.label!.length + b.label!.length) * 3.5

export function slicePaths({ fill, slices }: PlateView): Piece[] {
  const r = Number((Number(fill) * FULL).toFixed(2))
  let end = 0
  const pieces: Piece[] = []
  for (const slice of slices) {
    const start = end
    const width = Number(slice.share) * Math.PI * 2
    end += width
    const middle = start + width / 2
    const piece: Piece = {
      slice,
      d: width > 6.28 ? `M0 ${-r}A${r} ${r} 0 1 1 -.01 ${-r}z` : `M0 0L${at(r, start)}A${r} ${r} 0 ${width > Math.PI ? 1 : 0} 1 ${at(r, end)}z`,
      x: width > 6.28 ? 0 : r * 0.7 * Math.sin(middle),
      y: width > 6.28 ? 0 : -r * 0.7 * Math.cos(middle),
      label: slice.name && slice.name.length <= 14 && width * r > 40 ? slice.name : null,
    }
    if (piece.label && pieces.some((other) => other.label && touch(piece, other))) piece.label = null
    pieces.push(piece)
  }
  return pieces
}

/** One dish alone on a small plate, which it fills at DISH_G. */
export function dishPlate(slices: PlateSlice[]): PlateView {
  const sum = (value: (s: PlateSlice) => string) => slices.reduce((total, s) => total + Number(value(s)), 0)
  const share = sum((s) => s.share)
  return {
    fill: String(Math.min(1, Math.sqrt(sum((s) => s.lower) / DISH_G))),
    slices: slices.map((s) => ({ ...s, fresh: false, share: String(Number(s.share) / share) })),
  }
}

/** The dish being tried, without the rest of the day. */
export const dishOf = ({ slices }: PlateView) => dishPlate(slices.filter((s) => s.fresh))
