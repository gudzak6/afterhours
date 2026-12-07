---
name: training-plan-and-zones
description: Maintain the athlete Training Plan and Training Zones tabs. Use when changing plan drag-and-drop, mileage, VDOT zones, Easy Aerobic, Lower Threshold, or Upper Threshold.
---

# Training plan and zones

Athlete page tabs: Overview, Activities, Training Plan, Training Zones.

## Behavior

- The coach can drag a workout on the plan and it saves immediately. Send the whole workout, not only the title and date.
- Zones are Daniels-style ranges from the best stored race or effort: Easy Aerobic, Lower Threshold, Upper Threshold. Mark them as estimates until a lactate test exists.
- The same ranges appear on the training week only behind the Zones hover.
- Heart-rate zones are not guessed. They stay hidden until a max heart rate is saved.

## Leave alone

- The dashboard week is Monday–Sunday. `week_start` stays Sunday. Plan weeks are Monday-first.
- An athlete reschedule changes `scheduled_date` only.
- Dated spreadsheets keep their dates. Undated sheets start on the coach-selected date.
- Do not regenerate stored analysis. Athlete overrides survive a Garmin refresh. SQLite and Supabase stay separate.

## Verify

Open Training Plan and move a workout. Open Training Zones and confirm the three ranges and the result they came from. Confirm the week still shows zones only on hover.
