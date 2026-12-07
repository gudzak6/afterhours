---
name: garmin-sync
description: Maintain Garmin import and the personal API key. Use when changing sync, FIT download, GARMIN_PERSONAL_API_KEY, or how athlete corrections survive a refresh.
---

# Garmin sync

Sync imports activities for the lookback window and downloads FIT files when the key can fetch them.

## Behavior

- The key is `GARMIN_PERSONAL_API_KEY` in the API environment. Replacing it means updating that value and restarting the API.
- Status never returns the key. The key is created on Garmin's Personal API token page and is shown only once.
- After a refresh, reapply `athlete_overrides` so corrected distance, duration, heart rate, pace, and the athlete's account remain.
- A missing original file stays missing. Do not invent laps or samples.

## Leave alone

- Do not put the key in frontend code, Netlify, or a commit.
- The dashboard week is Monday–Sunday. `week_start` stays Sunday.
- A plan save sends the whole workout. An athlete reschedule changes `scheduled_date` only.
- Dated spreadsheets keep their dates. SQLite and Supabase stay separate. Do not regenerate analysis during an ordinary sync.

## Verify

Confirm status reports the key as configured without echoing it. Overwrite a corrected distance, reapply overrides, and confirm the correction returns.
