export type Texture = 'leaf' | 'sticks' | 'half' | 'coins' | 'dots' | 'grain' | 'lines' | 'crumb'

const BY_GROUP: Record<string, Texture> = {
  pulses: 'dots', nuts: 'dots', wholegrain: 'grain', starch: 'grain', eggs: 'coins',
  fish: 'lines', oily_fish: 'lines', poultry: 'lines', red_meat: 'lines', processed_meat: 'lines',
}
const PRODUCE: [Texture, RegExp][] = [
  ['leaf', /spinach|salad|lettuce|broccoli|cabbage|leek|herb|epinard|laitue|brocoli|chou|poireau/],
  ['sticks', /bean|asparagus|celery|haricot|asperge|celeri/],
  ['half', /apple|tomat|pear|peach|pepper|eggplant|avocado|pomme|poire|peche|poivron|aubergine|avocat/],
]

/** How a food is drawn: by its kind and, for fruit and vegetables, by its name. */
export function texture(group: string | null | undefined, name: string): Texture {
  if (group !== 'fruit_veg') return BY_GROUP[group ?? ''] ?? 'crumb'
  const plain = name.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '')
  return PRODUCE.find(([, names]) => names.test(plain))?.[0] ?? 'coins'
}
