// API types, snake_case, matching the backend's JSON exactly.
// Decimals travel as strings (`Dec`) and are never parsed for arithmetic in the browser.

export type Dec = string
export type IsoDay = string // YYYY-MM-DD, the user's local calendar date
export type IsoDateTime = string
export type Unit = 'g' | 'ml'
export type QuantitySource = 'weighed' | 'package' | 'label_portion' | 'user_estimate' | 'photo_estimate'
export type QuantityKind = 'recorded' | 'estimated_range'
export type MealType = 'breakfast' | 'lunch' | 'dinner' | 'snack'
export type DayStatus = 'not_logged' | 'partial' | 'complete'
export type Nutrient =
  | 'energy_kcal'
  | 'protein'
  | 'carbohydrate'
  | 'sugars'
  | 'fat'
  | 'saturated_fat'
  | 'fibre'
  | 'salt'
  | 'caffeine'
  | 'alcohol'
  | 'polyols'
  | 'erythritol'
export type Qualifier = 'none' | 'trace' | 'less_than'
export type ValueSource = 'label' | 'ciqual' | 'off_contributor' | 'manual'
export type Derivation = 'direct' | 'converted' | 'computed'
export type Verification = 'unverified' | 'user_verified' | 'flagged'

// --- Days and meals -------------------------------------------------------------------

export interface Quantity {
  kind: QuantityKind
  value: Dec
  lower: Dec | null
  upper: Dec | null
  unit: Unit
  source: QuantitySource
}

/** One nutrient on one logged item. Unknown: lower/upper null. Known with upper null: open bound. */
export interface ItemNutrient {
  known: boolean
  lower: Dec | null
  upper: Dec | null
  qualifier: Qualifier
}

export interface ItemView extends FoodKind {
  item_id: number
  name: string
  requested_product_id: number
  resolved_product_id: number
  profile_revision_id: number
  quantity: Quantity
  nutrients: Partial<Record<Nutrient, ItemNutrient>>
  logged_at: IsoDateTime
  consumed_at: IsoDateTime | null
  /** Set when the item was added from a meal template; items sharing a dish group in the day view. */
  dish?: string | null
}

export interface MealView {
  meal_id: number
  meal_type: MealType
  skipped: boolean
  items: ItemView[]
}

export interface NutrientState {
  recorded: { lower: Dec | null; upper: Dec | null }
  unresolved: string[]
  unquantified: string[]
  additions_undeclared: string[]
  fields_complete: boolean
  log_complete: boolean
}

/** What a food is drawn with: its kind and its colour. */
export interface FoodKind {
  group?: string | null
  family?: Family
}

/** The food colours: fruit and veg; grains, beans and nuts; fish; what to keep low; the rest. */
export type Family = 'veg' | 'seed' | 'fish' | 'limit' | 'rest'

export interface PlateSlice {
  /** null: several small foods of one colour. */
  name: string | null
  family: Family
  group: string | null
  lower: Dec
  upper: Dec | null
  share: Dec
  foods: number
  /** Part of an idea being tried, not eaten. */
  fresh: boolean
}

export interface PlateView {
  /** Radius of the helping, 0 to 1 of the plate. */
  fill: Dec
  slices: PlateSlice[]
}

export interface GoalLine {
  key: 'fruit_veg' | 'fibre' | 'protein' | 'sugars' | 'saturated_fat' | 'salt'
  kind: 'reach' | 'limit'
  unit: string
  /** null: needs a profile. */
  target: Dec | null
  lower: Dec
  /** null: a food's value is unknown. */
  upper: Dec | null
  left: Dec | null
  status: 'met' | 'over' | 'open'
  /** False when the day could hold noticeably more than the log proves. */
  sure: boolean
}

export interface DayGoals {
  /** Why there is no calorie goal, when the app gives none for this profile. */
  withheld?: string | null
  energy: { eaten: Dec; target: Dec | null; left: Dec | null; sure: boolean }
  lines: GoalLine[]
}

/** A day ready to draw: every figure is computed by the server. */
export interface DayPicture {
  plate: PlateView
  goals: DayGoals
}

export interface DayView extends DayPicture {
  day: IsoDay
  status: DayStatus
  completed_at: IsoDateTime | null
  meals: MealView[]
  nutrients: Record<Nutrient, NutrientState>
}

export interface AddItemPayload {
  product_id: number
  amount: Dec
  lower?: Dec | null
  upper?: Dec | null
  unit: Unit
  quantity_source: QuantitySource
  consumed_at?: IsoDateTime | null
  dish?: string
}

export type PatchItemPayload = Partial<Omit<AddItemPayload, 'product_id'>>

export interface ItemResult {
  item_id: number
  nutrients: Partial<Record<Nutrient, ItemNutrient>>
}

// --- Search -----------------------------------------------------------------------------

export interface Portion {
  label: string
  amount: Dec
  kind: string
}

export interface SearchResult extends FoodKind {
  type?: 'product'
  product_id: number
  name: string
  name_en?: string | null
  brand: string | null
  is_fast_food?: boolean
  basis_unit: Unit
  portions: Portion[]
  kcal_per_100: Dec | null
  /** Tells apart two packets of the same name. */
  barcode?: string | null
  /** Null when no food rule is set. */
  rules?: RuleVerdict | null
}

export interface MealResult {
  type: 'meal'
  template_id: number
  name: string
  name_en: string | null
  cuisine: string | null
  chain: string | null
  estimate: boolean
  plate?: PlateView
}

export type SearchHit = SearchResult | MealResult

/** A nutrient value on a template ingredient; same shape as the backend's item nutrient JSON. */
export interface TemplateNutrient {
  known: boolean
  lower: Dec | null
  upper: Dec | null
}

export interface MealTemplate {
  id: number
  name: string
  name_en: string | null
  cuisine: string | null
  chain: string | null
  estimate: boolean
  source_url: string | null
  items: (FoodKind & {
    product_id: number
    name: string
    name_en: string | null
    grams: Dec
    nutrients: Partial<Record<Nutrient, TemplateNutrient>>
  })[]
  totals: Partial<Record<Nutrient, TemplateNutrient>>
  /** Null when no food rule is set. */
  rules?: RuleVerdict | null
}

export interface RecentItem extends FoodKind {
  product_id: number
  name: string
  name_en?: string | null
  brand: string | null
  basis_unit: Unit
  last_amount: Dec
  last_unit: Unit
  last_logged_at: IsoDateTime
  rules?: RuleVerdict | null
}

/** Raw Open Food Facts search hit, passed through unchanged from OFF. */
export type OffProduct = Record<string, unknown> & { code?: string; product_name?: string }

// --- Products ---------------------------------------------------------------------------

export interface ProductValue {
  known: boolean
  lower: Dec | null
  upper: Dec | null
  qualifier: Qualifier
  // Present only when known.
  source?: ValueSource
  derivation?: Derivation
  verification?: Verification
}

export interface ProductRevision {
  id: number
  status: string
  created_at: IsoDateTime
}

export interface ProductOverride {
  id: number
  version: number
  nutrient: Nutrient
  value: ProductValue
  pinned_revision_id: number
  retain_across_revisions: boolean
  needs_reconfirm: boolean
}

export interface Product extends FoodKind {
  product_id: number
  owner: 'user' | 'catalogue'
  name: string
  name_en?: string | null
  brand: string | null
  basis_unit: Unit
  kind: 'product' | 'dish'
  includes_cooking_additions: 'yes' | 'no' | 'unanswered' | null
  values: Record<Nutrient, ProductValue>
  portions: Portion[]
  revisions: ProductRevision[]
  pending_reviews: number[]
  overrides: ProductOverride[]
  /** Null when no food rule is set. */
  rules?: RuleVerdict | null
}

/** A point `{value}` or a range `{lower, upper}` (upper null = open). */
export type ValueIn = { value: Dec } | { lower: Dec; upper: Dec | null }

export interface ProductIn {
  kind: 'product' | 'dish'
  includes_cooking_additions?: 'yes' | 'no' | 'unanswered' | null
  name: string
  brand?: string | null
  basis_unit: Unit
  state?: string
  density_g_per_ml?: Dec | null
  density_source?: string | null
  values?: Partial<Record<Nutrient, ValueIn | null>>
}

export interface OverrideIn {
  nutrient: Nutrient
  value: ValueIn | null
  retain_across_revisions?: boolean
  reason?: string
}

// --- Weight, profile, targets -----------------------------------------------------------

export interface WeightEntry {
  day: IsoDay
  kg: Dec
}

export interface WeightTrendPoint {
  day: IsoDay
  /** What the scale said that day; `trend` is the smoothed line through all of them. */
  kg: Dec
  trend: Dec
  flagged: boolean
  suggest_confirm: boolean
}

export type Sex = 'male' | 'female'
export type Goal = 'lose' | 'maintain' | 'gain'

export interface Profile {
  sex: Sex
  birth_year: number
  height_cm: Dec
  activity: Dec // one of "1.2" | "1.375" | "1.55" | "1.725"
  goal: Goal
  pace_pct_per_week: Dec
}

/** Whole numbers: the backend sends these as JSON integers, not decimal strings. */
export interface Targets {
  /** Null together with `kcal` and `protein_g` when the formula does not fit the person. */
  maintenance_kcal: number | null
  /** Null when no safe target can be given: `withheld` says why. */
  kcal: number | null
  protein_g: number | null
  withheld?: string | null
  /** The target was raised to the least the app suggests. */
  floor?: boolean
  protein_per_kg?: Dec
  /** What the general reference for adults would be at this weight. */
  protein_reference_g?: number
  /** Where the maintenance comes from: the user's own intake and weight, or the formula. */
  learned?: {
    used: boolean
    logged_days: number
    weigh_ins: number
    plus_minus_kcal: number
    formula_kcal: number
    formula_plus_minus_kcal: number
  }
}

// --- Food rules --------------------------------------------------------------------------

export interface FoodRulesIn {
  halal: boolean
  no_pork: boolean
  no_alcohol: boolean
  allergens: string[]
  store: string | null
}

export interface FoodRules extends FoodRulesIn {
  /** Every allergen that can be chosen. */
  options: { id: string; label: string }[]
}

/** A food against the rules. `unsure` means it could not be checked, never that it is fine. */
export interface RuleVerdict {
  status: 'ok' | 'avoid' | 'unsure'
  reasons: string[]
  notes: string[]
}

// --- Typed sentences and ideas for the next meal -----------------------------------------

export interface ParsedItem extends FoodKind {
  product_id: number
  name: string
  unit: Unit
  amount: Dec
  lower: Dec | null
  upper: Dec | null
  quantity_source: QuantitySource
}

export interface ParsedFood {
  text: string
  /** False when the user must choose or check. */
  sure: boolean
  choices: { label: string; dish: string | null; items: ParsedItem[]; rules: RuleVerdict | null }[]
}

/** Its plate and goals are the day as it would be with the dish added. */
export interface MealIdea extends DayPicture {
  template_id: number
  name: string
  scale: Dec
  kcal: Dec
  reasons: string[]
  cautions: string[]
  /** What the food rules ask for, such as the kind of meat to buy. */
  notes: string[]
}

export interface MealIdeas {
  meal_kcal: Dec | null
  /** Dishes hidden because they break the food rules or could not be checked. */
  left_out: number
  suggestions: MealIdea[]
}

// --- Saved meals and aliases -----------------------------------------------------------

export interface SavedMealItem extends FoodKind {
  product_id: number
  name: string
  amount: Dec
  unit: Unit
}

export interface SavedMeal {
  id: number
  name: string
  plate: PlateView
  items: SavedMealItem[]
  rules?: RuleVerdict | null
}

export interface SavedMealIn {
  name: string
  items: { product_id: number; amount: Dec; unit: Unit }[]
}

export interface BlockedSavedItem {
  product_id: number
  reason: 'retired' | 'unit changed'
  successors: number[]
}

export interface UseSavedMealResult {
  added: number[]
  blocked: BlockedSavedItem[]
}

export interface Alias {
  id: number
  text: string
  product_id: number
  suspended: boolean
}

// --- Data --------------------------------------------------------------------------------

export interface ExportResult {
  generation: number
  exported_at: IsoDateTime
  data: Record<string, unknown[]>
}

export interface DeleteResult {
  generation: number
  deleted: Record<string, number>
}

// --- Week and cards ----------------------------------------------------------------------

export type IsoWeekStr = string // YYYY-Www

export interface GuidelineCard {
  id: string
  source_org: string
  title: string
  quote: string
  url: string
  retrieved_on: string
  threshold: Dec | null
  unit: string | null
  notes: string | null
  verified_by_user_at: IsoDateTime | null
}

export interface ItemRef {
  day: IsoDay
  meal_id: number
  item_id: number
}

export interface FactContributor {
  id: string
  name: string
  /** `[lower, upper]` fractions of the fact total ("0.38" = 38%), upper null meaning open-ended. Not scaled: use `formatShareRange` for display. */
  share: [Dec, Dec | null]
  additions_undeclared: boolean
  item_refs: ItemRef[]
}

export interface FactSwap {
  id: string
  for: string
  name: string
  /** Present only when the backend resolved this swap to a live product. */
  product_id?: number
  /** Sold at the user's usual store, as far as Open Food Facts knows. */
  at_store?: boolean
  values: {
    from_lower: Dec
    to_upper: Dec
    unit: string
    basis: string
  }
}

export interface Fact {
  id: string
  rule: string
  claim: string
  values: Record<string, string>
  days: IsoDay[]
  card_id: string | null
  message: string
  contributors: FactContributor[]
  unknown_for: string[]
  additions_undeclared: string[]
  swaps: FactSwap[]
}

export interface FactSheet {
  schema_version: number
  week: IsoWeekStr
  coverage: string
  days_included: IsoDay[]
  days_missing: IsoDay[]
  facts: Fact[]
  goal: { type: string; pace_pct_per_week: Dec } | null
  trend: { kg_start: Dec; kg_end: Dec } | null
  hash: string
}

/** One line of the French food guide. `upper` null: the log cannot rule out more. */
export interface GuideLine {
  key: string
  kind: 'reach' | 'limit'
  unit: 'times' | 'days' | 'g_per_day' | 'g' | 'ml'
  target: Dec
  lower: Dec
  upper: Dec | null
  status: 'met' | 'not_met' | 'over' | 'within' | 'open'
  foods: string[]
  /** Drinks only: days over one glass, and whether grams were read as ml. */
  days_over?: number
  approx?: boolean
  /** What each day is known to have brought: grams or ml, meals with a serving, or 1 for a day that counts. */
  days: { day: IsoDay; amount: Dec; foods: string[] }[]
}

export interface WeekResponse {
  fact_sheet: FactSheet
  complete_days: number
  cards: GuidelineCard[]
  guide: { source_url: string; lines: GuideLine[] }
  /** Swap candidates whose ingredients must be read before they can be offered. */
  swaps_to_check?: number
}

// --- Trends: matches services/trends.py ---------------------------------------------------

export type AverageKey = 'fibre' | 'sugars' | 'saturated_fat' | 'salt'

export interface TrendsWeek {
  iso_week: IsoWeekStr
  /** Its Monday. */
  start: IsoDay
  logged: boolean
  complete_days: number
  guide: Omit<GuideLine, 'days'>[]
  /** Grams a day over the complete days; null without one. `upper` null: a food's value is unknown. `sure` false: it could be noticeably more. */
  averages: Record<AverageKey, { lower: Dec; upper?: Dec | null; sure: boolean }> | null
}

export interface Trends {
  weeks: TrendsWeek[]
  /** null: needs a profile. */
  targets: Record<AverageKey, Dec | null>
  /** The first week compared; null when it is too early to compare. */
  since: IsoDay | null
  changes: Partial<Record<AverageKey, 'up' | 'down' | 'unclear'>>
}

// --- Coach: matches routes_coach.py and coach/service.py -------------------------------

/** Drawn by the coach's own code from the log: seven days (1 = that day had it), or grams a meal. */
export type NoteFigureData =
  | {
    kind: 'drink' | 'food'; family: 'limit' | 'fish' | 'seed'; what: string; instead?: string
    rows: { label: string; days: number[] }[]
    /** `row`: the meal whose drink changes; without it, `days` is how many days have the food. */
    next?: { label: string; row?: string; days: number }
  }
  | { kind: 'meals'; family: 'veg' | 'rest'; what: string; unit: string; rows: { label: string; value: Dec }[]; grows: string }

export interface CoachSuggestion {
  kind: 'swap' | 'habit' | 'keep_going'
  title: string
  body: string
  fact_ids: string[]
  swap_ids: string[]
  /** Guideline passages the advice is based on; absent on older and template reviews. */
  sources?: { title: string; url: string; locator: string }[]
  /** The rest comes with the weekly note (prompt v10) and is absent on older reviews. */
  opening?: string
  when?: string | null
  /** Written by the app from the log and the target, not by the model. */
  why?: string
  figure?: NoteFigureData | null
}

export interface CoachReview {
  id: number
  iso_week: IsoWeekStr
  generation_no: number
  fact_sheet: FactSheet
  suggestions: CoachSuggestion[]
  source: 'llm' | 'template'
  fallback_reason: string | null
  prompt_version: string
  created_at: IsoDateTime
  /** The last answer to each suggestion, in the same order; absent on a review made just now. */
  feedback?: (CoachFeedbackValue | null)[]
}

/** For Today: the newest advice of this week or the last one, or the week to ask about. */
export interface CoachToday {
  iso_week: IsoWeekStr
  complete_days: number
  review: CoachReview | null
  /** Why the coach has nothing to offer this person. */
  message?: string
}

export type CoachResponse =
  | { status: 'ok'; review: CoachReview; note?: string }
  | { status: 'nothing_to_suggest'; review: CoachReview; message: string }
  /** The model produced no review that passed the checker; there is no static fallback. */
  | { status: 'unavailable'; review: CoachReview; message: string }
  | { status: 'in_progress' }
  /** The question was never answered; the advice no longer fits the rules or goal; no advice for this profile. */
  | { status: 'expired' | 'outdated' | 'not_offered'; message: string }
  | { status: 'insufficient_data'; complete_days: number }

export type CoachFeedbackValue = 'up' | 'down' | 'will_try'

export interface CoachFeedback {
  id: number
  review_id: number
  suggestion_index: number
  value: CoachFeedbackValue
}

export interface CoachOpsResponse {
  calls: number
  spent_eur: Dec
  cap_eur: Dec | null
  first_try_pass_rate: Dec | null
  fallback_rate: Dec | null
  p50_ms: number | null
  p95_ms: number | null
}
