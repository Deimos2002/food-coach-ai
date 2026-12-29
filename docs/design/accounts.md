# Accounts for people you invite: plan

Status: approved on 2026-12-29. Nothing is built yet.

Building starts after the trial, on 1 February 2027 at the earliest and once its result is measured
([trial.md](../trial.md)). The app stays frozen until then.

## What you asked for

- Other people can use the app, and each person's data stays private.
- Only people you invite can join: ten seats, yours included.
- Each person has their own AI coach limit of 2 € a month.

It is done when an invited person can log for a week without seeing anything of yours, you see nothing of
theirs, and your own log is exactly what it was before.

## What changes on screen

| Who | What they see |
|---|---|
| You | The same app and the same sign-in. Me gets a "People" page: invite, who has joined, last used, remove |
| Someone you invite | Your link, Microsoft sign-in, one page that asks their agreement, then an empty app with their own goal, food rules and allergies |
| Everyone | A "Sign out" button in Me (there is none today), their own export, their own "delete my data" |

Shared by everyone: the food catalogue, the recipes and the food guide's texts. Private to each person:
meals, days, weights, profile, food rules, allergies, saved meals, corrections to a food's figures, foods
they typed in or scanned, coach reviews, and which food-guide goals they have confirmed.

## How the data is kept apart

Today no row says whose it is: the app assumes one person. Three ways to change that:

| Way | For | Against |
|---|---|---|
| **The database refuses other people's rows (chosen)** | One rule per table, and a forgotten filter in the code cannot leak | The database must be told who is asking, every time |
| A filter in every query | Nothing new to learn | About 20 files touch this data. One miss shows someone else's meals |
| A separate app and database for each person | Strongest separation | Ten updates instead of one, ten backups, more cost |

Each of the 14 personal tables, and each food somebody added, gets the number of the person who owns it.
At the start of every request the app tells the database who is asking, and PostgreSQL's row rules hide
the rest. If the app forgets to say who is asking, the query fails and shows nothing.

### Tried on a throwaway copy

The app's code ran for two made-up people on a copy of the test database (27,160 foods, 68 logged days),
with five statements adjusted on the way. The copy is deleted and none of that code is kept.

| Check | Result |
|---|---|
| The second person's full export, before they log anything | Empty |
| The second person edits, deletes or adds to the first person's meals by number | "Not found" |
| Both log the same day, weight, profile and food rules | Each keeps their own |
| The second person deletes all their data | The first person's export is identical before and after |
| A food typed in by one person | The other can neither find it nor open it |
| Search speed | Middle value 43 ms with the rules on foods, 46 ms without |
| Code that had to change | Five "add or update" statements, which assumed one row per day or per app |

Not tried: writing a real AI review, scanning a barcode, and signing in with a second Microsoft account.
From reading the code, coach reviews, corrections to a food's figures, the monthly AI limit and the
confirmed food-guide goals also assume one person. Parts 1, 3 and 4 change them.

The copy also showed one real danger. "Delete my data" writes a number in a ledger, so that restoring an
old backup deletes that data again. The ledger does not say who asked. With two people, one person's
deletion followed by a restore erased all 271 of the other person's meals. The ledger must name the
account, and part 1 fixes that before anyone joins.

## How people sign in

| Way | For | Against |
|---|---|---|
| **Microsoft account (chosen)** | Your sign-in does not change and your data stays linked to it. Free, no passwords for the app to keep | Your guests need a Microsoft account. It is free and works with any email address |
| Microsoft's customer sign-in, with a code by email | Any email address, no account to create | People report [a new code every day](https://learn.microsoft.com/en-us/answers/questions/2080983/refresh-tokens-expire-after-12-hours-using-microso), and [a Microsoft moderator says it cannot be extended](https://learn.microsoft.com/en-us/answers/questions/5859191/clarification-on-refresh-token-lifetime-for-extern). Too much for an app opened several times a day |
| Passwords kept by the app | No other company involved | The app would have to protect passwords and reset them. Not worth the risk |

**One difference from what you picked.** You chose "add someone's email and only they can join".
Microsoft says [never to decide access from the email in a sign-in](https://learn.microsoft.com/en-us/entra/identity-platform/optional-claims-reference),
because it can be wrong or change. So you type a name, the app gives you a link that works once and for
seven days, and you send it yourself. The first person to sign in through it takes the seat, and
the People page shows you who that was. After that the app recognises the account's permanent number, never
its email.

## Privacy

Weights and allergies can count as health data, and a food rule can reveal a religion. The plan treats all
of it as sensitive. This is my reading of the French regulator's public pages, not legal
advice.

- **Agreement.** A page of its own, before anything is saved, says what is kept, where and for how long,
  and that the weekly summary goes to an AI model hosted in the EU. The CNIL asks for
  [an agreement about health data itself, not a box for general terms](https://cnil.fr/fr/applications-mobiles-en-sante-et-protection-des-donnees-personnelles-les-questions-se-poser).
  The AI coach is a separate choice, off until they turn it on. Adults only.
- **You and their data.** The app never shows you another person's log. You run the database, so you could
  technically open it. The page says so plainly.
- **Leaving.** Anyone can export and delete their data at once. Backups keep it up to 14 more days, and a
  restore deletes it again. If you remove someone, their access stops at once and their data is deleted
  30 days later, so a mistake can be undone.
- **Unused accounts.** The CNIL says wellbeing data should not outlive an inactive account. After
  12 months without use the nightly job deletes it. The People page warns you 30 days before.
- **Written risk assessment.** I told you this was only for open sign-up. The CNIL asks for one when
  [two of its nine criteria](https://cnil.fr/sites/cnil/files/atoms/files/infographie_aipd.pdf) apply and
  recommends it when in doubt. Sensitive data is one, and scoring what people eat may be a second. I write
  it, about two pages, and you read it before the first invitation.
- **Certified health hosting.** The same CNIL page says a wellbeing app does not need it when the data is
  not collected for prevention, diagnosis or care. The app must stay clear of medical promises.

## Cost

| What | Today | With ten people |
|---|---|---|
| AI coach | At most 2 € a month | At most 20 € a month. One review has cost under 0.004 € in tests, so expect cents |
| Sign-in | Free | Free |
| Database storage | About 140 MB | About 11 MB more a year for each person who logs daily. The [free plan](https://neon.com/docs/introduction/plans) stops at 1 GB |
| Database running time | Free | The free plan gives about 400 hours a month. Ten people opening the app eight times a day for three minutes, never together, would use about 320 |

If the running time ran out, the app would stop until the next month or until you pay. The paid plan
would be about 11 $ for the same 400 hours. I would start with two or three guests and look at the real
figure.

## The five parts

Each part is tested, and I stop after each one. Nothing goes online without your yes.

1. **Owners.** Back up, give every row an owner, make all of today's data yours, switch the row rules on,
   put the account in the deletion ledger. You notice nothing. The app is offline for a few minutes.
2. **Joining.** Sign-in for other Microsoft accounts, invitation links, the People page, Sign out.
3. **Agreement and rights.** The agreement page, export and deletion per person, food-guide goals
   confirmed per person, the 30-day and 12-month deletions.
4. **Coach limit.** 2 € a month each, counted separately. When one person reaches it, only their AI advice
   stops; the calculated advice carries on.
5. **Proof and opening.** The risk assessment, the README and evidence page corrected (both say "one
   user"), then a second account of yours or one guest for a week before the others.

Time: about three to four hours of my work in all, and about 30 minutes of yours (approvals, reading the
agreement page and the risk assessment, the second account).

## How we know it is safe

- Every address of the app is called as one person with another person's numbers. It must show nothing of
  theirs and change nothing. A new address without this test fails the suite.
- A personal table without an owner and a row rule fails the suite.
- These tests connect with the same restricted database account as the live app. An administrator account
  ignores row rules, so testing with one would prove nothing. The live app refuses to start with such an
  account.
- After part 1, your export must be identical to the one taken just before.
- Restoring a backup after one person's deletion must leave the others untouched.

## Risks

| Risk | What I do about it |
|---|---|
| The organisation that owns the Microsoft directory may refuse to open the sign-in to outside accounts | Checked first in part 2. If refused, the app is registered again elsewhere and your data is linked to the new sign-in |
| Going back to the old version after part 1 needs the backup | Backup taken and test-restored just before. Nobody else has joined at that point |
| A guest's work or school account may need approval from its administrator | The invitation says to use a personal Microsoft account |
| The trial's measuring script reads one person's log | The trial is measured before part 1 |

## Not included

Open sign-up, sharing meals or plates between people, family accounts, emails sent by the app, payments,
and a French version of the screens. Your guests would read the app in English.
