---
name: plan-import
description: Maintain training-plan spreadsheet import. Use when changing plan upload, month tabs, calendar dates, week-number sheets, or POST /api/athletes/{id}/plan/program.
---

# Plan import

Plans page. `POST /api/athletes/{id}/plan/program`.

## Behavior

- A workbook may have several month tabs. Use the mileage tab whose dates cover today. Keep those dates.
- Delete existing workouts from the first of those dates onward, then insert only sessions that have miles or a title. Blank later weeks stay blank.
- An empty title with miles is Easy. Cell notes become the prescription.
- Strip spreadsheet comment stamps (`======`, `ID#…`, author timestamps, `_Assigned to …_`) and keep the workout text.
- A single undated week-number sheet still shifts so the first workout lands on the chosen start date.

## Leave alone

- The dashboard week is Monday–Sunday. `week_start` stays Sunday. Plan weeks are Monday-first.
- A plan save sends the whole workout. An athlete reschedule changes `scheduled_date` only.
- Do not regenerate stored analysis or rebuild interval detection.
- Athlete overrides survive a Garmin refresh. SQLite and Supabase stay separate. Do not invent workouts for empty rows.

## Verify

Import a multi-tab dated workbook and confirm only the current tab's real dates replace workouts from the first of those dates. Confirm a one-sheet week-number file still shifts to the selected start.
