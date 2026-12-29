import type { Nutrient } from '../../lib/types'

export interface LabelLine {
  key: Nutrient
  name: string
  /** The words on a French pack. */
  french: string
  unit: 'kcal' | 'g' | 'mg'
  /** A part of the line above it. */
  part?: true
}

/** The order of a French nutrition label. */
export const LABEL: LabelLine[] = [
  { key: 'energy_kcal', name: 'Energy', french: 'Énergie', unit: 'kcal' },
  { key: 'fat', name: 'Fat', french: 'Matières grasses', unit: 'g' },
  { key: 'saturated_fat', name: 'Saturated fat', french: 'dont acides gras saturés', unit: 'g', part: true },
  { key: 'carbohydrate', name: 'Carbohydrate', french: 'Glucides', unit: 'g' },
  { key: 'sugars', name: 'Sugars', french: 'dont sucres', unit: 'g', part: true },
  { key: 'fibre', name: 'Fibre', french: 'Fibres alimentaires', unit: 'g' },
  { key: 'protein', name: 'Protein', french: 'Protéines', unit: 'g' },
  { key: 'salt', name: 'Salt', french: 'Sel', unit: 'g' },
]

/** On few labels. */
export const RARE: LabelLine[] = [
  { key: 'caffeine', name: 'Caffeine', french: 'Caféine', unit: 'mg' },
  { key: 'alcohol', name: 'Alcohol', french: 'Alcool', unit: 'g' },
  { key: 'polyols', name: 'Polyols', french: 'Polyols', unit: 'g' },
  { key: 'erythritol', name: 'Erythritol', french: 'Érythritol', unit: 'g' },
]

/** The line as printed: "of which sugars". */
export const printed = ({ name, part }: LabelLine) => (part ? `of which ${name.toLowerCase()}` : name)

export const COOKED_WITH = 'Does this include cooking oil and salt?'
export const COOKED_ANSWERS = [['yes', 'Yes'], ['no', 'No'], ['unanswered', 'Not sure']] as const
