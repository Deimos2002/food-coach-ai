# The plate look: plan

Status: approved on 2026-12-29. All five parts are built.

The target is [plate-look.html](plate-look.html) (open it in a browser; its foods and figures are
made up). The app must match it, apart from the changes listed under "What differs".

![Today, trying a dinner, Week and Trends](../img/plate-look.png)

## Why

The goal is eating better, but the app opens on calories. The add buttons sit more than a screen
down, Today, Progress and Coach repeat the same calorie bars, and the food guide is plain text at
the bottom of Coach.

## The four screens

| Tab | Shows | Replaces |
|---|---|---|
| Today | Seven small plates to change day, one sentence on what is missing, the day's plate, dinner ideas to try on it, goals, meals | Today |
| Week | One sentence on what to plan, the food guide with a drawing per goal, seven plates, coach advice and swaps | Coach |
| Trends | Twelve weeks of the food guide, fibre, sugars, saturated fat and salt, weight, calories burned | Progress |
| Me | Goal, food rules, allergies, shop, saved meals, data | Me |

"What did you eat?" and the scan button stay on screen on all four tabs. They open the Add page,
on the next meal to come, with a switch to another meal. Old addresses
(`/coach`, `/progress`, `/weight`) lead to the new tabs.

## Rules for the plate

Test days hold 22 foods on average and up to 32, where the mock-up had 5 to 12. So:

- Colours: green for fruit and vegetables; ochre for whole grains, pulses and nuts; blue for fish;
  burgundy for what the food guide asks to limit (processed meat, red meat, sweets, salty snacks);
  neutral for the rest.
- A slice is a food, sized by weight. The same food eaten twice is one slice.
- Foods under 4.5% of the plate join one plain slice per colour. The busiest test day goes from 32
  foods to 14 slices; the average is 11.
- A slice carries its name when it fits. Every food is still listed under Meals.
- Drinks, milk and broth stay off the plate. They count in the goals and are listed under Meals.
- The plate is full at 1.5 kg. A lighter day leaves room on it.
- A food whose kind is not known goes in the neutral colour, labelled "Everything else, or not known".
- A weight given as a range is drawn at its middle, and the label shows the range.

![Four real-size test days on the plate](../img/plate-real-days.png)

## What differs from the mock-up

- **Textures** follow the kind of food (leaf, pod, grain, bean, fillet), not each food. The
  catalogue has about 27,000 foods, so two foods can share one.
- **The sentence** only says what the log proves. When a food's fibre is unknown it says "up to
  14 g of fibre to go". A limit that is passed is said first. A past day or week says what was
  reached, not what is left.
- **Coach advice** keeps its button and its rule of three complete days. Until then the week shows
  the ranked foods and swaps, which need no model. On a phone it comes right after the food guide,
  before the seven plates.
- **The coach is on Today too**: one piece of advice, the one being tried or else the first one not
  refused. Before there is any, it says how many complete days are missing.
- **Asking costs nothing while the coach is off.** Without a model or a budget, the question is not
  used up and earlier advice stays on screen.
- **Protein and saturated fat** need a profile. Without one, those rows become "Set your targets".
- **Trends says "up" or "down" only when the logged days prove it**: the first four weeks that have
  complete days against the last four, at least six days each, and a gap that chance rarely gives.
  Otherwise it says "No clear change". A day with a food of unknown value is not compared, and its
  week is an open dot, "at least this much".
- **The goal of each small chart** stands under its name, not on the line, which could run through it.
- **Weight** is logged and corrected on Trends, which the mock-up did not draw. The profile asks for it
  too, because there are no targets without it. A weigh-in left out
  of the trend is only in the table, with the reason.
- **A food rule saves as soon as it is touched.** If that fails, the switch goes back.
- **The shop** puts its swaps first; it hides none. **Saved meals** list their foods, because how
  often each one was eaten is not kept.
- **The Add page** shows the day's plate and goals with the food on it before it is added. A typed
  sentence hides the search lists under it, so the plate stays close on a phone.
- **A product page** reads like a French nutrition label, says its source once, names what is not
  known, and shows what a usual helping does to today. **A new product** starts with Open Food Facts;
  its boxes carry the French words of the pack, and an empty box means not known.
- **Guidelines** are checked on the Advanced page, each beside its quote and source. No screen
  offered this before, so the coach could not quote any.
- **Light or dark** follows the phone, and the switch still overrides it. Today the app always starts dark, and
  saves that as if it had been chosen; the new switch ignores that old value.

## What the server adds

The browser never does the arithmetic, so the server sends these ready to draw. No new table,
no new library, no change to what the model receives.

1. `GET /days/{day}`: `plate` (the slices) and `goals` (six lines: target, lower, upper, left, status).
2. `GET /suggestions`: the same `plate` and `goals` for each idea, as they would be with it added.
3. `GET /week/{iso_week}`: for each food guide line, what each day brought.
4. `GET /coach/today?day=`, new: the newest advice from this week or the last, with the answers given.
5. `GET /trends?weeks=12`, new: per week, the food guide lines and the daily average of fibre,
   sugars, saturated fat and salt over complete days. A week without a complete day is a gap.
   `changes` says which of the four moved, and `since` when.
6. `GET /weights/trend`: each weigh-in beside the trend. `GET /targets`: the margin of the standard
   formula. `GET /saved-meals`: the plate of each meal.

7. `POST /days/{day}/try`, new: the day's plate and goals with some foods added. It logs nothing.
8. Every list of foods (search, recent, saved meals, a read sentence, a dish): the kind of each food,
   and the plate of each dish. `GET /products/{id}`: its kind and English name.

The slicing rule, the goals and the comparison are small pure modules: `domain/plate.py`,
`domain/day_goals.py` and `domain/changes.py`. The daily limits, now repeated in several files, move to one place.

## Order of work

Each part ends with something to look at, and the app works after each one.

| Part | Result | Estimate |
|---|---|---|
| 1. Server figures | The four additions above, tested | 15 min |
| 2. Look and Today | New colours and type, tabs, the bar, the plate, trying a dinner | 25 min |
| 3. Week | Food guide board, seven plates, coach and swaps | 15 min |
| 4. Trends and Me | Twelve weeks, four charts, weight, settings | 15 min |
| 5. Other pages and clean-up | Add, product, profile and saved meals in the new look; old bars and styles deleted | 15 min |

Estimates are agent working time, without review pauses. After part 2 there is a stop to look at
the result before going on.

## How it is checked

- Server tests: slices (merge, small foods, drinks, unknown kind, empty day), goals (unknown
  values, no profile, milk sugar), a dinner idea's figures equal the day's figures once it is
  added, a week with no complete day.
- Web tests: every screen that changes, by keyboard too, plus the existing suites, lint and types.
- By eye against the mock-up: 360, 390, 768 and 1280 px wide, light and dark, on an empty day, a
  usual day and the 32-food day.
- Food colours stay the ones that passed the colour-blind check. Every chart has a text or table form.
- The browser test in `web/e2e` logs a food, completes the day, deletes it and logs a weight.

## Not in this plan

- Hills and Stripes, the two looks not chosen.
- Hosting, and any paid model run.
- Photos of meals.
- New README pictures: offered once the build is approved.
