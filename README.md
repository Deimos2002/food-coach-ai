# Food Coach

A food journal for eating well in France. Log a meal in a few seconds, see what the day still needs, and
get one small step a week from an AI coach. Code works out every number and checks every answer; the AI only
writes the sentences.

![Four phone screens: today's plate, a search for "croissant lidl", the weekly coach, and three months of trends](docs/img/app.png)

*The app with made-up meals. The coach's note is a real answer from the model.*

**[See an earlier version of the coach](https://deimos2002.github.io/food-coach-ai/)**
in your browser: pick a sample week, then see what the AI answered and what the checker said. No account needed.
For a new answer, [open the live coach](https://foodcoach-demo.ashyisland-fb3eded8.italynorth.azurecontainerapps.io). It sleeps when nobody uses it, so the
first page can take up to a minute.
The app itself is private, built for one person.

## What it does

### Log a meal in seconds

- Search 67,893 products sold in French shops and 3,484 plain foods. Typos and accents do not matter.
- Name the shop and its products come first: "croissant lidl", "lait aldi". It knows 11 shops.
- Scan a barcode, or type "2 oeufs, 100 g de pain".
- Reuse your saved meals, 73 everyday dishes and 74 fast-food items.

### Know what to eat next

- Today is a plate that fills up as you log, with one sentence on what is missing.
- Three ideas for the next meal, picked from what the day and the week still lack. Tap one to see it on
  your plate before you eat it.
- Your week is compared with the French food guide: fruit and vegetables, beans, fish, whole grains, nuts,
  meat and sugary drinks.
- When a product is too sugary or too salty, the app looks for a better one, at your shop first.

### Follow your own rules

- Halal, no pork, no alcohol and the 14 EU allergens. A food the app cannot check is never suggested.
- The calorie target learns from your weight and your meals.

### Get one small step a week

- The coach picks one change at one meal, such as water in place of juice at two lunches.
- Say you will try it, and the next note looks in your log to see if it happened. If not, the step gets smaller.
- If an answer gets its facts wrong twice, you get no advice and the reason.

### Trust what it says

- A missing value is never counted as zero. When the data cannot settle a question, the app says so.
- Each comparison shows the numbers it rests on, and trends mark the weeks where a value was missing.
- You can export everything, or delete it. Restoring an old backup does not bring deleted data back.

It installs on a phone from the browser, in light or dark.

## Does it work?

| What was measured | Result |
|---|---|
| Searches with the right food first, from the right shop when one is named | 98 of 100, 60 of them used for tuning |
| Coach notes shown after the checks | 26 of 26 made-up weeks, 24 at the first try |
| Time and cost of a note | 1.4 s and €0.0005 |
| Planted errors caught by the earlier coach's checker | 20 of 20 |
| Error of the calorie target, on simulated people | about 130 kcal after four weeks, against about 300 for a formula |
| Sugary products with a better one to offer | 22%, against 2% when only the same brand and name counted |

The searches and the coach notes were run by hand on 30 December 2026. Nobody has shown yet that using the app makes someone eat better. A four-week trial in January 2027 will test
that, with [rules written before it starts](docs/trial.md). How it compares with other apps, including where
they are better, is in [docs/evidence.md](docs/evidence.md).

## Run it locally

You need Python 3.12+, Node 22+ and Docker.

```bash
docker compose up -d db
cd backend
python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
python -m alembic upgrade head
```

Then load the food data, start the local sign-in, the API and the web app:
[docs/dev-setup.md](docs/dev-setup.md) has each command.

You can replay the earlier coach's recorded answers through its checker without a database, an account or a
paid call:

```bash
cd backend
export COACH_PRICE_IN_PER_1K=0.001 COACH_PRICE_OUT_PER_1K=0.001    # any price above zero
python -m app.coach.eval --split test --source llm --replay
```

## Limits

- One user. The API accepts a single Microsoft account; [accounts for invited people](docs/design/accounts.md)
  are planned.
- No photo logging and no vitamins or minerals.
- The app reads labels, it does not certify them. For a serious allergy, always read the packaging.
- An allergy check looks for words in names and ingredients lists. A food whose name does not rule the allergen
  out is "not sure", never "fine".
- Calorie and protein targets are for healthy adults. The app gives none under 18, none to lose weight when the
  weight is already low, and never less than 1,200 kcal (women) or 1,500 kcal (men) to lose weight. These limits
  are the app's own cautious choice: no nutrition professional has reviewed them.
- The checker looks for patterns and prefers to refuse, so it sometimes rejects a correct answer. After two
  refusals, the app says the same things in its own plain words.
- The coach gives general food advice, not medical advice.

## More to read

| Page | What is in it |
|---|---|
| [docs/evidence.md](docs/evidence.md) | What was measured, and the comparison with other apps |
| [docs/dev-setup.md](docs/dev-setup.md) | Running everything on your computer |
| [docs/deploy.md](docs/deploy.md) | Deployment, backups, restore |
| [docs/setup-azure-openai.md](docs/setup-azure-openai.md) | Connecting the model |
| [docs/design/](docs/design/) | The French rules, the look of the app, the accounts plan |
| [backend/evals/coach/README.md](backend/evals/coach/README.md) | Tests of the weekly note |
| [docs/evals/](docs/evals/README.md) | The earlier coach, which the playground runs, and all its measurements |

## Architecture

FastAPI, PostgreSQL, a React web app, Azure OpenAI and Azure Container Apps. Two rules explain most of the
design:

1. **An unknown value is never zero.** The app claims only what the log can prove.
2. **Code decides, the model writes.** Every number and every choice comes from code. The model turns them
   into sentences, and code checks those sentences before anyone sees them.

```mermaid
flowchart LR
    P["Phone or browser<br/>React web app"] -->|"Entra ID token"| A["API<br/>FastAPI, Container Apps"]
    A --> D[("PostgreSQL<br/>catalogue + journal")]
    A -->|"one choice, no identity"| M["Azure OpenAI<br/>gpt-4.1-mini, EU"]
    A -->|"unknown barcode"| O["Open Food Facts"]
    J["Jobs<br/>migrate, import,<br/>backup, restore"] --> D
    J --> B[("Backups, 14 days")]
    A --> L[("Deletion ledger<br/>outside the database")]
    J --> L
```

### Where the code lives

```
backend/app/
  api/          HTTP routes and token checks
  services/     use cases and transactions: logging, search, swaps, trends, privacy
  domain/       the rules: quantities, targets, food guide, food rules, coach choice and checks
  coach/        fact sheet, weekly note, model client, budget, evaluation
  importers/    Ciqual, Open Food Facts, French shops, dishes and fast food
  db/           tables, catalogue releases, the limited database role
backend/prompts/      the coach's prompts, one file per version
backend/migrations/   Alembic
backend/scripts/      backup, restore, smoke test, local sign-in
web/src/              React 19 + TypeScript: features/, ui/, lib/
infra/                Bicep files
```

`domain/` does no input or output: no database, no network, no clock. Its
rules can be tested on their own. The layers above fetch the data, call the rules and save the result.

### Unknown values

A nutrient value is a range, `[lower, upper]`, held in `Decimal`. A known zero is `[0, 0]`. A trace has no
upper end, and an unknown value has no range at all. Sums carry this all the way up, so each claim uses the
end that can support it ([`domain/claims.py`](backend/app/domain/claims.py)):

- "Over the limit" uses the lower end only. It holds even if every unknown turns out to be zero.
- "Within the limit" needs a day marked complete, every value known and a finite upper end.
- Anything else is "can't tell yet", with the foods that are missing a value.

The [French food guide](backend/app/domain/food_guide.py) works the same way. A food whose group is unknown
counts in the upper end, so the app says "1 of 2 so far" where a simpler sum would say "goal missed".

Sugar follows [ANSES](https://www.anses.fr/fr/content/sucres-dans-lalimentation): 100 g a day without milk
sugar. Each product stores the share of its sugar that comes from milk, also as a range.

### The catalogue

Four sources end in the same tables: the French food table Ciqual, a filtered export of Open Food Facts,
recipes for common dishes, and fast-food menus.

- Every import creates a **release**, and one pointer says which release is live. Search and logging read
  through that pointer, so a half-finished import is never visible.
- A product keeps its earlier versions. When a new import changes one of its values by more than 20%, the
  new version waits for a review and the old one stays live.
- A logged food stores a **copy of its nutrients**. Later corrections to the catalogue do not rewrite last month.

Sources, filters and licences: [`SOURCES.md`](backend/catalogue_data/SOURCES.md) and
[`SUPERMARKET.md`](backend/catalogue_data/SUPERMARKET.md).

### Search

Search runs in PostgreSQL, with a trigram index and no extra service
([`services/search.py`](backend/app/services/search.py)).

1. A shop in the query is set apart: "lait aldi" becomes the food "lait" and the shop Aldi. A shop is
   recognised by its name, its own brands (Milbona is Lidl) or the store tags.
2. Every remaining word must start a word of the product. If almost nothing matches, the spelling is
   corrected with words the catalogue itself uses.
3. The 2,000 most promising matches get a full score: how close the name is, whether it starts with the food,
   whether you often eat it, and whether it is a plain food.
4. A packet known to be another kind of food loses points. "Lait" is dairy, so milk comes before a chocolate
   called "Lait alpin".

### The weekly coach

```mermaid
sequenceDiagram
    participant App
    participant Code as Code (rules)
    participant Model as gpt-4.1-mini (EU)
    App->>Code: What should change this week?
    Code->>Code: compare three weeks with the guide and the targets
    Code->>Code: choose one step, apply food rules, follow up on the last step
    Note over Code: no call with fewer than 3 complete days, no budget left,<br/>or a model outside the EU
    Code->>Model: the chosen step and its numbers, nothing else
    Model-->>Code: a few sentences
    Code->>Code: check numbers, foods, claims and tone
    opt a check fails
        Code->>Model: one retry, with the errors
        Model-->>Code: new sentences
    end
    Code-->>App: the note, or no note and why
```

- **Choosing** ([`domain/coach_brief.py`](backend/app/domain/coach_brief.py)). The largest gap against its own
  target wins. The step is small on purpose: some meals of the week, never all of them. A step that did not
  happen comes back smaller, then makes room for another subject. "Not for me" keeps a subject away for
  eight weeks.
- **Writing** ([`coach/note.py`](backend/app/coach/note.py)). The question is about 1,000 tokens long. The
  model never sees the whole log, your name or your food rules. The app itself writes the sentences that compare
  the log with a target.
- **Checking.** The answer is refused if it has a number that was not given, a food from elsewhere, a health
  claim, blame, or a wrong account of last week. If only the style is clumsy after the retry, the note is
  still shown.
- **Paying.** [`coach/budget.py`](backend/app/coach/budget.py) reserves the worst case before the call and
  settles the real cost after it. A lock per week and a placeholder row make sure that two taps cause one
  call, and no transaction stays open while the model answers.

The public playground runs the coach's earlier version, which searched WHO documents and wrote longer reviews.
Its design and measurements are in [docs/evals/](docs/evals/README.md).

### Keeping the data safe

- **Sign-in.** The API checks the token's issuer, audience, tenant, scope and user id, and accepts one user.
- **Repeated requests.** Adding a food needs an `Idempotency-Key`, so a retry on a bad connection does not log
  it twice.
- **Deletion that survives a restore.** Deleting your data raises a generation number and adds a line to a
  ledger kept outside the database. Writes from an older generation get a 409, and the restore script replays
  the ledger, so an old backup cannot bring the data back.
- **Least privilege.** The app has its own limited database role. Migrations and jobs use another.

### Deployment

- [`infra/shared.bicep`](infra/shared.bicep) is the set-up in use: the app and its jobs in a Container Apps
  environment shared with other projects, with PostgreSQL hosted by Neon.
- [`infra/main.bicep`](infra/main.bicep) is a larger one, with a private network, its own database server and
  alerts. It is written but has never been run.
- Each commit on `main` publishes an image, and deployments name it by digest, so going back means naming the
  previous one. Secrets live in Key Vault.
- A job backs up the database every night and keeps 14 days. In the shared set-up nothing sends an alert when
  a backup fails.
- On every pull request, CI runs the backend tests on PostgreSQL 18, the web tests, type checks, linting, an
  image build and a replay of the earlier coach's recorded answers, which costs nothing.

### Trade-offs

| Choice | What it gives | What it costs |
|---|---|---|
| Rules pick the advice | Every number can be traced and tested | Advice only on subjects someone wrote a rule for |
| No ready-made text when the AI fails | Nobody reads a canned tip as advice for them | Some weeks have no note |
| Search inside PostgreSQL | One service to run and pay for | Ranking is written and tuned by hand |
| Ranges in place of single numbers | No false "within your limit" | More "can't tell yet" |
| No photo logging | No calorie guesses from a picture | Slower than a photo |
| One allowed account | Nothing to get wrong between users | Inviting people needs real accounts first |

## License

The code is under the [MIT License](LICENSE). The files in `backend/catalogue_data/` are third-party data and
keep their own terms. The shop products come from Open Food Facts, under the
[Open Database License](https://opendatacommons.org/licenses/odbl/); the others are listed in
[`SOURCES.md`](backend/catalogue_data/SOURCES.md) and [`SUPERMARKET.md`](backend/catalogue_data/SUPERMARKET.md).
