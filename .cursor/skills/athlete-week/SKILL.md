---
name: athlete-week
description: Maintain the athlete week editor. Use when changing athlete calendar versus week mode, drag-and-drop, Save, or the coach message after a reschedule.
---

# Athlete week

Athlete home matches the coach week, Monday through Sunday. Calendar shows the month. Week mode lets the athlete drag workouts within the week.

## Behavior

- Changes stay local until Save.
- Save updates `scheduled_workouts` and changes `scheduled_date` only. Do not rewrite the prescription.
- Save posts one message in the athlete–coach thread. Label a coach author with the coach display name.
- The month grid is shown only in calendar mode.

## Leave alone

- The coach dashboard week is Monday–Sunday. `week_start` stays Sunday. Plan weeks are Monday-first.
- A coach plan drag still saves immediately and sends the whole workout.
- Dated spreadsheets keep their dates. Do not regenerate stored analysis.
- Athlete overrides survive a Garmin refresh. SQLite and Supabase stay separate.

## Verify

Drag a workout to another day, confirm it is unsaved, then Save. Confirm the coach week shows the new date and one message exists. Restore the test move and delete the test message.
