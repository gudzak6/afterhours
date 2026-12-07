---
name: activity-detail
description: Maintain the coach activity page. Use when changing activity details, detected workouts, stored analysis, Generate analysis, or the link from a completed training-week card.
---

# Activity detail

Coach activity page shows the recording, the detected workout, and the stored analysis. Completed cards on the training week open this page.

## Behavior

- "Generate analysis" writes a report from the stored file and the intervals already detected.
- Do not invent splits, heart rate, pace, or lactate that were not stored.
- Keep the original recording distinct from an athlete-reported correction.
- See details on the training week opens `/activities/{garmin_activity_id}?athlete={athlete_id}`.

## Leave alone

- Do not rebuild interval detection or re-parse FIT unless the user explicitly generates an analysis.
- The dashboard week is Monday–Sunday. `week_start` stays Sunday.
- A plan save sends the whole workout. An athlete reschedule changes `scheduled_date` only.
- Dated spreadsheets keep their dates. Athlete overrides survive a Garmin refresh. SQLite and Supabase stay separate.

## Verify

Open a completed run from the training week and confirm distance, pace, and the detected workout. Generate analysis only when asked, and confirm the recording itself is unchanged.
