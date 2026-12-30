# Is it better than what is on the market?

Checked on 29 December 2026. Short answer:

- **Ahead, going by the other apps' public pages:** following the French food guide from what was
  eaten, keeping to personal food rules, and saying what is not known, together in one place.
- **Not better:** photo logging, recipes, vitamins and minerals, polish, and years of real use.
- **Not proven:** that using it makes anyone eat better. It has no real usage data yet.

"The best app on the market" is therefore not a claim this page makes. It shows where this app is
ahead for one person eating in France, and what would settle the rest.

## Where it is ahead

| Question | This app | The market |
|---|---|---|
| Is the sugar limit right for France? | 100 g a day without milk sugar, as [ANSES](https://www.anses.fr/fr/content/sucres-dans-lalimentation) sets it. The old rule raised a false alarm on a day of fruit, milk and plain yogurt (71.9 g, none added); that day is now a test | No app checked publishes how it handles milk sugar |
| Does it follow the French food guide? | Counts what was eaten against 9 lines of the [public guide](https://www.mangerbouger.fr/l-essentiel/les-recommandations-sur-l-alimentation-l-activite-physique-et-la-sedentarite), then suggests the next meal from what is missing | The state's own [Fabrique à menus](https://www.reseau-national-nutrition-sante.fr/fr/la-fabrique-a-menus_-r.html) plans menus from the same guide and follows goals for five food types. Its description mentions no food log |
| Does it respect food rules? | Halal, no pork, no alcohol and 14 allergens, applied to suggestions, swaps and the coach. A food it cannot check is never suggested | Fabrique à menus can leave out pork or all meat; [Jow](https://play.google.com/store/apps/details?id=com.wishop.dev.jow&hl=fr) takes diets into account. Neither page mentions halal |
| Does the calorie target learn? | Yes, from weight and meals | [MacroFactor](https://macrofactor.com/algorithm-accuracy/) does this too, and has the better proof: 748 real users over 100 days. It [says](https://macrofactor.com/macrofactor-vs-cronometer/) Cronometer does not |
| Can it name a better product at the shop? | 22% of sugary and 28.5% of salty products have one; 17% and 19.5% at one large chain. Same brand and name only, as before: 2% | [Yuka](https://yuka.io/application/) also recommends better similar products. Its reach is not published, so this is not compared |
| Can the AI invent a number? | Code computes every number and rejects any other; 20 of 20 planted errors were caught | No app checked publishes such a test |
| Does the coach follow up? | One small step at one meal, then next week: did it happen, counted in the log. If not, a smaller step | Not checked in the other apps |
| Who gets the data? | One user, own database, no ads | [Foodvisor](https://apps.apple.com/fr/app/foodvisor-calorie-et-r%C3%A9gime/id1064020872) lists identifiers used for tracking, and health data linked to identity |

## Where others are ahead

| What | Who | How far |
|---|---|---|
| Photo logging | MyFitnessPal, Lose It!, Cal AI, Foodvisor, MacroFactor | Not built here, on purpose. In a [test on 102 weighed meals](https://www.sciencedaily.com/releases/2026/07/260726015237.htm), four photo apps came out 250 to 345 kcal too low per meal on average. That is a conference result, not yet peer reviewed, and photos remain the quickest way to log |
| Recipes and shopping | [Jow](https://play.google.com/store/apps/details?id=com.wishop.dev.jow&hl=fr) | Over 5,000 recipes and a basket filled in 6,000 shops, against 87 dishes and no basket |
| Vitamins and minerals | [Cronometer](https://macrofactor.com/macrofactor-vs-cronometer/) | Over 90 nutrients, against the few this app judges |
| Proof on real people | [MacroFactor](https://macrofactor.com/algorithm-accuracy/) | 748 users followed for 100 days, against simulations here |
| Polish, phone widgets, watch | All of them | This is a web app for one person |

## What was measured here

Everything below is offline: simulated people, made-up weeks, or the product catalogue.

| What | Before | Now | Run it again |
|---|---|---|---|
| Error of the calorie target (median) | about 300 kcal with a formula | about 130 kcal after four weeks of logs | `pytest tests/domain/test_energy_learned.py` |
| Target within 250 kcal | 41 to 43% | 81 to 82% | same |
| Food-guide lines met in a simulated week, of 9 | 7.4 with random dishes | 8.8 picking any of the three ideas, 9.0 always taking the first | `python -m evals.next_meal.simulate` |
| Weeks meeting all 9 lines, of 40 | 4 with random dishes | 33 and 40 | same |
| Sugary products with a better swap | 2% | 22% | `python -m evals.swaps.reach` |
| Salty products with a better swap | 2% | 28.5% | same |
| Typed sentences understood ("2 oeufs, 100 g de pain") | not possible | 55 of 55 foods in sentences not used for tuning | `pytest tests/domain/test_phrase.py` |
| Packaged foods put in the right group | not possible | 88 to 90% on an unseen sample, plus about 14% left as "can't tell" | labels in `tests/data/food_groups_labelled.csv` |
| Barcodes misread, of 450 drawn ones | not possible | 0, with at least 95% read | `vitest run src/lib/ean.test.ts` |

The simulated weeks were planned with restrictive food rules switched on. The formula's error agrees with what
[MacroFactor publishes](https://macrofactor.com/macrofactor-vs-cronometer/) (46.7% within
250 kcal), because the simulated people were built from those figures.

## Weak points of this evidence

- The simulated weeks assume the suggestions are followed. Real people skip meals and eat out.
- The simulated weeks reach 56 to 65 g of fibre a day, far above the 30 g goal. Someone who eats
  little fibre today should get there slowly.
- The sentences and food labels were written or checked by the author of the parser.
- The barcode reader has only seen drawn codes and a simulated camera, not a phone in a shop.
- The coach's weekly note was tried on 26 made-up weeks, the same ones its checker was tuned on. In a blind
  comparison with the earlier coach it won 6 of 6 times, but on only 3 weeks, and the judge was another AI.
- Other apps were judged from their public pages, not by using them side by side. The two
  MacroFactor pages are written by that company about itself and a rival.

## What would settle it

A four-week trial from 4 January 2027, with a week of logging only as the starting point. Its rules,
fixed before the first day, are in [trial.md](trial.md):

1. **Eating better:** the food-guide score of weeks 3 and 4 against week 1.
2. **Usable:** at least 5 complete days a week, with under 5 minutes of logging a day.
3. **Accurate:** the learned target needs four more weeks to be judged fairly, so it is only reported.
4. **Against a rival:** the same 20 meals logged here and in one paid app, comparing time and
   error on weighed food.

This page first said "food-guide lines met in week 4 against week 1". Tried on made-up people, that
rule said "better" for 38% of those who had changed nothing, so it was replaced.

If 2 fails, the app is not good enough yet, whatever the tables above say. If 1 is not shown, that is
no proof either way.
