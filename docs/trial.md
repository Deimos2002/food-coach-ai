# The four-week trial

Written on 29 December 2026, before the first day, so the rules cannot be bent to fit the result.
It answers one question: **does using this app make its one user eat better?**

It runs from **Monday 4 to Sunday 31 January 2027**. If the week of 4 January is not a normal week,
start on the 11th instead.

## Before the start (15 minutes, by Sunday 3 January)

1. Me, Your targets: weight entered, daily targets shown.
2. Me: food rules right. Me, Advanced: each guideline read at its source and confirmed.
3. Scan one real barcode with the phone.
4. Log one whole day and press "Mark day complete". Only complete days count.

## Every day (under 5 minutes)

1. Log each meal when you eat it.
2. In the evening, press "Mark day complete".
3. Weigh yourself on at least 3 mornings a week. Skip this if weighing bothers you: only check 3 uses it.

| Week | Dates | What to do |
|---|---|---|
| 1 | 4 to 10 Jan | **Only log.** Eat as usual. Ignore the meal ideas and "Your coach" on Today, and do not open Week or Trends |
| 2 | 11 to 17 Jan | Start using the app: look at the meal ideas before you eat, read the week on Sunday |
| 3 and 4 | 18 to 31 Jan | The same. These two weeks are compared with week 1 |

- **Log mixed dishes the same way all month:** by their ingredients, or from the Dishes tab. The food
  guide cannot place a plain "lasagne".
- **Time it** on four days (Wed 13, Sat 16, Wed 27 and Sat 30 January): stopwatch on whenever you
  are logging, then note the day's total.
- **Add fibre slowly.** The ideas are rich in it. Medical advice always comes before the app's ideas.
- **A week with 3 or more days ill, travelling or fasting does not count.** Decide that on its Sunday,
  before looking at any score, and add a week at the end. If it was week 1, start again.
- **The app stays frozen** from 4 to 31 January: no change to the food guide, the ideas, the food groups
  or the search. Only a fault that loses data or blocks logging is repaired, and it is noted here.

## What is measured

| Check | How | It passes if |
|---|---|---|
| 1. Eating better | Food-guide score from 0 to 9, weeks 3 and 4 against week 1, by script | At least 1 point more, and random shuffles of the same days do as well at most 5% of the time |
| 2. Usable | Complete days, by script; time, by stopwatch | At least 5 complete days in each week, and under 5 minutes a day on average over the four timed days |
| 3. Calorie target | Reported only | No pass or fail: see below |
| 4. Against a rival | 20 meals logged in both, the week after | See below |

**The score.** Each of the 9 lines of the French food guide gives 0 to 1 point: the share of the goal
reached, or 1 point for staying under a limit, less the further over. It uses averages per complete
day, so a week with 5 complete days can score as well as one with 7.

**No answer** is given if a week has under 5 complete days, or if the share of foods the guide cannot
place differs by more than 10 points between the two periods.

On Monday 1 February, from `backend/`, with `DATABASE_URL` on the live log (it only reads, and prints
totals, not foods or weights):

```powershell
python -m evals.trial.measure 2027-01-04 2027-01-11 2027-01-18 2027-01-25
```

## Why these rules

The first idea was simpler: "more food-guide lines met in week 4 than in week 1". Tried on 400 made-up
people (`python -m evals.trial.simulate`), it does not work:

| Made-up person | First idea says "better" | This trial says "better" |
|---|---|---|
| Changed nothing | 38% | 5% |
| Went a quarter of the way to the guide | 51% | 28% |
| Went half of the way | 67% | 53% |
| Went three quarters of the way | 86% | 77% |

So a pass means something. **"Not shown" is weaker:** it also happens to about half of the people who
improved moderately. A second logging-only week, or six weeks in all, hardly changed these rates.

The calorie target (check 3) is learned from the same four weeks, so agreeing with them proves nothing.
Another four weeks of logs and weigh-ins would show whether it beats the formula, and that
answer would be right about 84% of the time (a one-off simulation, script not kept).

## Against a rival (1 to 7 February)

The rival is **MacroFactor**: it publishes the strongest proof of the apps checked, and
[says](https://macrofactor.com/macrofactor) its barcodes work well in France. It has a 7-day free trial, then costs
[11.99 € a month in France](https://apps.apple.com/fr/app/id1553503471), and renews by itself unless cancelled at least 24 hours before.
It is not in French.

Log 20 meals in both apps, 3 a day, each in its quickest way (a photo is allowed there):

1. Odd meals here first, even meals there first.
2. Time each one from opening the app to the saved meal.
3. For at least 10 meals where every food has a label: weigh the food, work out the calories from the
   labels, and note how far off each app is.

An app is **faster** if it wins at least 15 of the 20 meals, and **more accurate** if it is closer on at
least 9 of 10 labelled meals. Anything less is a tie: luck alone does that well more than 5% of the time.

## What happens after

| Result | What it means | Next |
|---|---|---|
| 1 and 2 pass | Its user ate better while using it, and it was light enough to keep up | Say so in [evidence.md](evidence.md), and keep going |
| 1 not shown | No proof either way | Look at which lines did not move, improve those ideas, run it again |
| 2 fails | Not good enough yet, whatever check 1 says | Fix the slowest part of logging first |
| The rival wins on time or accuracy | It is better at that | Say so in evidence.md |

Results stay private. Only the verdicts go in this public repository, and only if the user agrees.

## What it cannot show

- **That the app is the cause.** Logging alone changes how people eat, and January is a month of good
  intentions. Seeing the ideas in week 1 can already help, which makes check 1 harder to pass, not easier.
- **That it is the best app on the market.** One rival, one person, one month.
- **Portions.** The score believes what was logged.
