---
name: roster-and-coach-settings
description: Maintain the roster and coach settings. Use when adding or removing athletes, changing coach name, email, timezone, or the daily coaching email.
---

# Roster and coach settings

The coach can add and remove athletes, open one athlete, and set display name, email, timezone, and whether the daily email is on.

## Behavior

- Removing an athlete removes that athlete's reviews and messages.
- The daily email sends only when the coach turns it on and SMTP is configured. Do not send mail when it is not configured.
- Coach and athlete authorization stay separate. An athlete does not receive another athlete's plan or recordings.
- The public Supabase roster is not the local SQLite roster. Changing one does not change the other.

## Leave alone

- The dashboard week is Monday–Sunday. `week_start` stays Sunday. Plan weeks are Monday-first.
- A plan save sends the whole workout. An athlete reschedule changes `scheduled_date` only.
- Dated spreadsheets keep their dates. Do not regenerate stored analysis.
- Athlete overrides survive a Garmin refresh. Gemini and Garmin credentials stay on the server.

## Verify

Update the coach display name and confirm it appears on coach messages. Confirm delete removes that athlete's reviews. Confirm email stays off when SMTP is unset.
