---
name: coaches-review
description: Maintain Coach's Review. Use when changing GET /api/coach/review, the per-athlete paragraph, its cache, waiting states, or the coaching-assessment tooltip.
---

# Coach's Review

`GET /api/coach/review`. One paragraph per athlete per day, about 90–130 words, from the stored analysis, the planned-versus-actual comparison, and tomorrow's planned workout.

## Behavior

- No activity: "Awaiting completed activity. Coach's Review will be available once the workout is recorded." Do not call Gemini.
- Activity without a stored analysis: "The activity is recorded. Coach's Review will be available once the detailed analysis is stored." Do not call Gemini.
- Cache a ready paragraph. Do not regenerate it on an ordinary page load. Do not auto-edit the plan.
- Tooltip: "AI-generated coaching assessment based on the athlete's planned workout, completed activity, and recent training."

## Leave alone

- Do not regenerate the detailed analysis, re-parse FIT files, or rebuild interval detection.
- The dashboard week is Monday–Sunday. `week_start` stays Sunday. Plan weeks are Monday-first.
- A plan save sends the whole workout. An athlete reschedule changes `scheduled_date` only.
- Dated spreadsheets keep their dates. Athlete overrides survive a Garmin refresh. SQLite and Supabase stay separate.

## Verify

Request a day with no activity, a day with an activity and no analysis, and a day with a stored analysis. Confirm the second load of the ready day is cached and the plan is unchanged.
