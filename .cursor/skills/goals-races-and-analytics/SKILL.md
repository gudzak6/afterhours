---
name: goals-races-and-analytics
description: Maintain athlete goals, race results, lactate readings, and analytics. Use when changing race PRs, VDOT estimates, planned versus actual, or lactate entries.
---

# Goals, races, and analytics

The athlete can save a goal race, a result, and lactate readings. Analytics shows planned versus actual and race-time estimates from the best stored result.

## Behavior

- Estimates use the best stored race or effort. Name the result they came from and mark paces as provisional until a lactate test.
- Heart-rate guidance stays hidden until a max heart rate is saved. Do not guess it.
- Lactate is stored only when the athlete entered a measurement. Do not infer lactate from heart rate.
- Do not claim fitness change from one non-comparable workout.

## Leave alone

- The dashboard week is Monday–Sunday. `week_start` stays Sunday. Plan weeks are Monday-first.
- A plan save sends the whole workout. An athlete reschedule changes `scheduled_date` only.
- Dated spreadsheets keep their dates. Do not regenerate stored analysis or auto-edit the plan.
- Athlete overrides survive a Garmin refresh. SQLite and Supabase stay separate.

## Verify

Save a race result and confirm the estimate names that result. Remove the max heart rate case and confirm heart-rate guidance stays hidden. Confirm a lactate row is absent until one is entered.
