import type { Family } from '../../lib/types'

/** Name, colour, and what counts, per line of the guide. */
export const GUIDE_ROWS: Record<string, [name: string, family: Family, counts: string]> = {
  fruit_veg: ['Fruit and veg', 'veg', 'Five 80 g portions a day. The dashed line is 400 g.'],
  pulses: ['Beans, lentils', 'seed', 'A serving counts from 40 g.'],
  fish: ['Fish', 'fish', 'A serving counts from 40 g. One of the two should be oily: salmon, sardines, mackerel, trout.'],
  wholegrain: ['Whole grains', 'seed', 'A day counts from 25 g.'],
  nuts: ['Unsalted nuts', 'seed', 'A small handful a day; a day counts from 10 g.'],
  processed_meat: ['Processed meat', 'limit', 'Ham, bacon, sausages, pâté.'],
  red_meat: ['Red meat', 'limit', 'Beef, veal, lamb and the like, without poultry.'],
  sugary_drinks: ['Sweet drinks', 'limit', 'One 200 ml glass a day at most. Fruit juice and light sodas count here. A drink logged in grams is read as millilitres.'],
}
