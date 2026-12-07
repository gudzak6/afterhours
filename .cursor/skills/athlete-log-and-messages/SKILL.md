---
name: athlete-log-and-messages
description: Maintain athlete logging, feedback, and messages. Use when changing manual runs, workout corrections, RPE, comments, or the athlete-coach message thread.
---

# Athlete log and messages

The athlete can log a run by hand, correct name, distance, duration, heart rate, and notes, leave RPE and a comment, and write notes on a workout.

## Behavior

- Messages are one thread between the athlete and the coach.
- A reschedule notification is one message in that thread. Label a coach author with the coach display name.
- Manual corrections are stored on the activity and kept when Garmin syncs again.
- Feedback stores RPE, fatigue, soreness, and a comment. Do not infer those when they are absent.

## Leave alone

- The assistant chat does not change the plan.
- The dashboard week is Monday–Sunday. `week_start` stays Sunday. Plan weeks are Monday-first.
- A plan save sends the whole workout. An athlete reschedule changes `scheduled_date` only.
- Dated spreadsheets keep their dates. Do not regenerate stored analysis. SQLite and Supabase stay separate.

## Verify

Log or edit a run, save feedback, and post a note. Confirm the thread shows the new message and a later sync does not drop the correction.
