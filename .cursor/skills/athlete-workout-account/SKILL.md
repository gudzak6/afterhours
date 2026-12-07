---
name: athlete-workout-account
description: Maintain the athlete's own account of a completed workout. Use when changing What I actually did, treadmill corrections, athlete_overrides, or Athlete's account on the coach activity page.
---

# Athlete workout account

On the athlete run page, "What I actually did." The athlete describes the session when the recording is wrong, such as a treadmill whose pace or splits are off.

## Behavior

- Store only facts the athlete stated: a short summary, optional distance, duration, heart rate, and the splits they named.
- Save that account in `athlete_overrides`. Show it to the coach as "Athlete's account."
- Keep the account across a later Garmin sync. Leave the original recording in place.
- This is separate from the assistant chat, which answers questions and does not change the plan.

## Leave alone

- Do not invent a pace, split, or heart rate the athlete did not state.
- Do not regenerate the detailed analysis or rebuild interval detection.
- The dashboard week is Monday–Sunday. `week_start` stays Sunday.
- A plan save sends the whole workout. An athlete reschedule changes `scheduled_date` only.
- Dated spreadsheets keep their dates. SQLite and Supabase stay separate.

## Verify

Save an account that names a distance and a split. Confirm the coach activity page shows it, the original file fields remain, and a simulated overwrite still restores the corrected distance.
