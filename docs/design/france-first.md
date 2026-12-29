# France-first food coach: design

Built for one person eating in France who wants a healthier diet. The app keeps its founding rules:
an unknown value is never 0, every claim carries its evidence, the model never computes, and
nothing is claimed that the log cannot support.

## What was wrong

| Finding (measured on the code) | Effect |
|---|---|
| The sugar rule compared *total* sugars with the WHO *free* sugar limit | A day of fruit, milk and plain yogurt (71.9 g, none added) was flagged as over the limit |
| Swaps only matched the same brand and the same name | 6.0% of high-sugar and 4.8% of high-salt supermarket products had one |
| No dietary rules | Nothing stopped a suggestion the user cannot eat |
| The calorie target was a formula that never learned | A formula is a population average, not this user |
| Logging needed a search per food | Slowest part of the app |

## Parts

**1. French reference values.** Sugar is judged as ANSES does: 100 g a day, not counting
lactose and galactose. `product_info` stores, per product, the share of its sugars that is
milk sugar as a range `[lower, upper]`: exact from Ciqual's lactose and galactose columns,
0 for foods without milk, and a wide range when only a category is known. "Over" is claimed
on the lower bound only. Fibre (30 g a day) and saturated fat (12% of energy) join energy,
protein and salt. Each limit has a guideline card that the user must verify before it is cited.

**2. French food guide.** Each logged item gets a food group (Ciqual group codes; Open Food
Facts category or name for packaged food). The week is compared with the public-health
advice (fruit and vegetables, pulses, fish, nuts, whole grain, processed meat, red meat,
sugary drinks). Items without a group are counted in the upper bound, so "not reached" is
only said when it is certain.

**3. Food rules.** A private setting: halal, no pork, no alcohol, and the 14 EU allergens.
`check(food, rules)` returns `ok`, `avoid` or `unsure`, with reasons. It fails closed:
missing ingredients are `unsure`, and only `ok` foods are ever suggested. Logging is never
blocked; a rule that is broken shows a warning.

**4. Learned calorie target.** Maintenance is measured from the log (mean intake minus the
energy in the weight trend) and blended with the formula by precision, so few or noisy days
barely move it. It is fixed for each ISO week and uses only earlier days.

**5. Swaps.** Same kind of product, any brand, at least 30% less of the nutrient, and not
worse on the others. Products sold at the user's store come first. The food rules
decide last; packaged products are looked up on Open Food Facts for their ingredients.

**6. Logging.** Barcode scan with the phone camera (local catalogue first, then Open Food
Facts), and one typed sentence in French or English ("2 oeufs, 100 g de pain") parsed by
code, not by a model. The user confirms before anything is saved.

**7. What to eat next.** A deterministic ranking of dishes, saved meals and simple foods
against what is left today and what the week still lacks. Three ideas, each with its reason.

**8. Coach.** The new facts go through the same validator, which also rejects advice naming a
food the user avoids. The rules themselves are never sent to the model. No live model run
without the owner's approval.

## Not built, on purpose

- Calories from a photo: published tests put the error at about a third of a meal's energy.
- Health claims about how a food made the user feel: one person's log cannot show cause.
- Bulk scraping of Open Food Facts: its bulk search needs an account, so products are looked
  up one at a time, when needed.

## How it is judged

Each part has a measurement, not only tests: false sugar alarms, food-group accuracy on a
hand-labelled sample, rule checks on known halal, pork and alcohol cases, target error in a
simulation, swap reach, and sentences parsed correctly. Results go in `docs/evidence.md`.
