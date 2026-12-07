---
name: training-week
description: Maintain the coach Athletes Training Week. Use when changing the dashboard week, planned or completed cards, See details, the Zones hover, prescriptions, or the awaiting-activity copy.
---

# Training week

Coach home at `/`. One accordion per athlete for the selected day.

## Behavior

- The displayed week is Monday through Sunday. The API field `week_start` stays Sunday. Do not rename it.
- Planned card shows the title, mileage, and the written prescription. Completed card links to the activity and says "See details."
- Pace zones are a Zones hover beside Planned. They do not occupy a block on the page.
- No recording: "Awaiting completed activity. Coach's Review will be available once the workout is recorded."

## Leave alone

- Do not regenerate a stored analysis, re-parse FIT files, or rebuild interval detection.
- A plan save sends the whole workout. An athlete reschedule changes `scheduled_date` only.
- Dated spreadsheets keep their dates. Undated week-number sheets start on the date the coach picks.
- Athlete overrides survive a Garmin refresh. SQLite and Supabase are separate databases.

## Verify

Open the coach week, expand an athlete, and confirm the prescription, the Zones hover, and See details on a completed run. Check Monday and Sunday.
