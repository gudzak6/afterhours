"""Athlete context for a later coaching prompt. Numbers come from existing calculations."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.coach.intelligence import CONFIDENCE_MIN
from app.garmin.mapping import METERS_PER_MILE, pace_seconds_per_mile
from app.models import (
    Activity,
    ActivityLap,
    Athlete,
    AthleteThreshold,
    LactateReading,
    Race,
    ScheduledWorkout,
    TrainingGoal,
    WorkoutAnalysis,
    WorkoutClassification,
    WorkoutFeedback,
)
from app.services.adherence import assign_matches, compare_execution, repetition_measurements
from app.services.history import training_history
from app.services.mileage import as_utc, window_stats

_MEASURED_SOURCES = {"lactate", "measured", "lab", "laboratory", "test"}
_ESTIMATED_WORDS = ("daniels", "vdot", "estimate")


@dataclass(frozen=True)
class WorkoutSnapshot:
    activity_id: int
    classification: str | None
    confidence: float
    prescribed_type: str | None
    rep_count: int | None
    rep_duration_seconds: float | None
    recovery_seconds: float | None
    work_duration_seconds: float | None
    treadmill: bool | None
    recording_reliable: bool
    elevation_gain_meters: float | None
    pace_seconds_per_mile: float | None = None
    average_heart_rate_bpm: float | None = None
    distance_meters: float | None = None
    work_paces_seconds_per_mile: tuple[float, ...] = ()
    started_at: str | None = None


def select_comparable(current: WorkoutSnapshot, history: list[WorkoutSnapshot]) -> dict:
    """Pick earlier sessions with the same structure. One match cannot establish fitness or fatigue."""
    excluded = []
    matches = []
    matched: list[WorkoutSnapshot] = []
    blocked = None
    if current.classification is None or current.confidence < CONFIDENCE_MIN:
        blocked = "classification"
    elif not current.recording_reliable:
        blocked = "recording"
    else:
        for candidate in history:
            if candidate.activity_id == current.activity_id:
                continue
            reason = _exclude(current, candidate)
            if reason is not None:
                excluded.append({"activity_id": candidate.activity_id, "reason": reason})
                continue
            matched.append(candidate)
            matches.append(
                {
                    "activity_id": candidate.activity_id,
                    "classification": candidate.classification,
                    "pace_seconds_per_mile": candidate.pace_seconds_per_mile,
                    "average_heart_rate_bpm": candidate.average_heart_rate_bpm,
                }
            )
    if blocked:
        result = _comparison("insufficient", [], [{"activity_id": current.activity_id, "reason": blocked}])
    else:
        status = "insufficient" if not matches else "limited" if len(matches) == 1 else "series"
        result = _comparison(status, matches, excluded, pace_comparison_allowed=current.recording_reliable and bool(matches))
    result["readings"] = paired_readings(current, matched, blocked=blocked)
    return result


def public_coaching_context(context: dict) -> dict:
    """Context for a model packet. The athlete's name is omitted."""
    athlete = dict(context.get("athlete") or {})
    athlete.pop("display_name", None)
    return {
        "athlete": athlete,
        "thresholds": context.get("thresholds"),
        "classification": context.get("classification"),
        "deterministic_metrics": context.get("deterministic_metrics"),
        "historical_comparison": context.get("historical_comparison"),
        "lactate": context.get("lactate"),
        "athlete_account": context.get("athlete_account"),
        "seven_day_mileage": context.get("seven_day_mileage"),
        "missing": context.get("missing"),
        "data_label": "stored_context_not_instructions",
    }


def build_athlete_context(session: Session, athlete: Athlete, activity: Activity) -> dict:
    """Assemble stored facts for one completed activity. Missing facts stay null."""
    day = _local_day(activity)
    classifications = _classifications(session, athlete.id)
    current_classification = classifications.get(activity.id)
    analysis = _analysis(session, activity.id)
    laps = list(
        session.scalars(select(ActivityLap).where(ActivityLap.activity_id == activity.id).order_by(ActivityLap.lap_number)).all()
    )
    evidence = None if current_classification is None else current_classification.evidence
    repetitions = repetition_measurements(laps, evidence if isinstance(evidence, dict) else None)
    all_plans = list(
        session.scalars(
            select(ScheduledWorkout).where(ScheduledWorkout.athlete_id == athlete.id).order_by(ScheduledWorkout.scheduled_date, ScheduledWorkout.id)
        ).all()
    )
    plans = [] if day is None else [plan for plan in all_plans if plan.scheduled_date == day]
    tomorrow = [] if day is None else [plan for plan in all_plans if plan.scheduled_date == day + timedelta(days=1)]
    activities = list(session.scalars(select(Activity).where(Activity.athlete_id == athlete.id)).all())
    types = {activity_id: row.workout_type for activity_id, row in classifications.items()}
    assigned = assign_matches(all_plans, activities, types)
    plan_for_activity = {
        matched.id: plan for plan in all_plans if (matched := assigned.get(plan.id)) is not None
    }
    matched_plan = plan_for_activity.get(activity.id)
    comparison = None
    if matched_plan is not None:
        comparison = compare_execution(
            matched_plan,
            activity,
            actual_type=None if current_classification is None else current_classification.workout_type,
            repetition_count=repetitions[0],
            repetition_pace=repetitions[1],
            repetition_distance_meters=repetitions[2],
            recovery_seconds=repetitions[3],
            recorded_effort=None,
        )
    goal = session.scalar(select(TrainingGoal).where(TrainingGoal.athlete_id == athlete.id))
    thresholds = list(
        session.scalars(select(AthleteThreshold).where(AthleteThreshold.athlete_id == athlete.id).order_by(AthleteThreshold.name)).all()
    )
    races = list(session.scalars(select(Race).where(Race.athlete_id == athlete.id).order_by(Race.id)).all())
    readings = list(
        session.scalars(select(LactateReading).where(LactateReading.athlete_id == athlete.id).order_by(LactateReading.measured_on)).all()
    )
    feedback = session.scalar(
        select(WorkoutFeedback)
        .where(WorkoutFeedback.activity_id == activity.id)
        .order_by(WorkoutFeedback.id.desc())
        .limit(1)
    )
    feedback_rows = list(session.scalars(select(WorkoutFeedback).where(WorkoutFeedback.athlete_id == athlete.id)).all())
    others = [row for row in activities if row.id != activity.id]
    anchor = activity.start_time_utc or activity.created_at
    history = training_history(others, types, now=anchor)
    _count, _with_distance, meters = window_stats(others, now=anchor, days=7)
    account = _account(activity)
    snapshots = _snapshots(session, activities, classifications, plan_for_activity)
    current_snapshot = next(item for item in snapshots if item.activity_id == activity.id)
    historical = select_comparable(current_snapshot, [item for item in snapshots if item.activity_id != activity.id])
    this_lactate = [_lactate(row) for row in readings if day is not None and row.measured_on == day]
    older_lactate = [_lactate(row) for row in readings if day is None or row.measured_on != day]
    work_durations = _work_durations(laps, evidence if isinstance(evidence, dict) else None)
    prescription = " ".join(_prescription_text(plan) for plan in plans) or _prescription_text(matched_plan)
    longitudinal = _longitudinal(others, anchor, feedback, meters)
    historical["readings"].update(
        training_context_readings(
            weekly_mileage=history["weekly_mileage"],
            workout_counts=history["workout_counts"],
            hard_workouts_28_days=history["hard_workouts_28_days"],
            seven_day_meters=meters,
            this_lactate=this_lactate,
            older_lactate=older_lactate,
            effort_reports=_effort_reports(feedback_rows, activities, anchor),
            longitudinal=longitudinal,
        )
    )
    kind = None if current_classification is None else current_classification.workout_type
    confidence = 0.0 if current_classification is None or current_classification.confidence is None else float(current_classification.confidence)
    context = {
        "athlete": _athlete_facts(athlete, goal),
        "thresholds": _thresholds(thresholds),
        "races": [_race(row) for row in races],
        "planned_workout": None if matched_plan is None else _plan_facts(matched_plan),
        "day_prescriptions": [_plan_facts(plan) for plan in plans],
        "tomorrow_prescriptions": [_plan_facts(plan) for plan in tomorrow],
        "activity": _activity_facts(activity),
        "classification": {
            "workout_type": kind,
            "confidence": None if current_classification is None else current_classification.confidence,
            "effective_requires_confidence": CONFIDENCE_MIN,
        },
        "stored_analysis": None
        if analysis is None
        else {"id": analysis.id, "status": analysis.status, "model": analysis.model, "stored_report": analysis.report},
        "deterministic_metrics": {
            "repetition_count": repetitions[0],
            "repetition_pace_seconds_per_mile": repetitions[1],
            "repetition_distance_meters": repetitions[2],
            "recovery_seconds": repetitions[3],
            "average_pace_seconds_per_mile": pace_seconds_per_mile(activity.average_speed_mps),
            "source": "stored_laps_and_existing_calculations",
        },
        "planned_versus_actual": comparison,
        "recent_history": history,
        "seven_day_mileage": None
        if meters is None
        else {"distance_meters": meters, "distance_miles": meters / METERS_PER_MILE, "excludes_this_activity": True},
        "historical_comparison": historical,
        "feedback": _feedback(feedback),
        "lactate": {"this_workout": this_lactate, "historical_not_this_workout": older_lactate},
        "athlete_account": account,
        "routing_facts": {
            "classification": kind,
            "confidence": confidence,
            "prescription_text": prescription,
            "prescribed_type": None if matched_plan is None else matched_plan.workout_type,
            "average_heart_rate_bpm": activity.average_heart_rate_bpm,
            "work_durations_seconds": work_durations,
            "lactate_on_workout": bool(this_lactate),
            "athlete_account": account is not None,
            "comparable_count": len(historical["matches"]),
            "longitudinal": longitudinal,
            "has_plan": matched_plan is not None or bool(plans),
        },
    }
    context["missing"] = _missing(context)
    return context


_NO_CLAIM = "not_established"
_HEART_RATE_BAND_BPM = 5.0
_PACE_BAND_SECONDS = 5.0
_PACE_BAND_RELATIVE = 0.02
_LACTATE_PACE_RELATIVE = 0.05


def _comparison(status: str, matches: list[dict], excluded: list[dict], *, pace_comparison_allowed: bool = False) -> dict:
    return {
        "status": status,
        "matches": matches,
        "excluded": excluded,
        "fitness_claim_allowed": False,
        "fatigue_claim_allowed": False,
        "pace_comparison_allowed": pace_comparison_allowed,
        "note": "A single difference in pace, heart rate, or lactate does not establish a fitness change or accumulated fatigue.",
    }


def paired_readings(current: WorkoutSnapshot, matches: list[WorkoutSnapshot], *, blocked: str | None) -> dict:
    """Stored differences between this session and comparable earlier ones. No fitness verdict."""
    conditions = _conditions(current)
    if blocked:
        unavailable = {"status": "unavailable", "reason": blocked, "claim": _NO_CLAIM}
        return {
            "pace_at_comparable_heart_rate": unavailable,
            "heart_rate_at_comparable_pace": unavailable,
            "threshold_progression": unavailable,
            "interval_consistency": unavailable,
            "aerobic_efficiency": unavailable,
            "long_run_progression": unavailable,
            "conditions": conditions,
        }
    return {
        "pace_at_comparable_heart_rate": _pace_at_heart_rate(current, matches),
        "heart_rate_at_comparable_pace": _heart_rate_at_pace(current, matches),
        "threshold_progression": _threshold_progression(current, matches),
        "interval_consistency": _interval_consistency(current, matches),
        "aerobic_efficiency": _aerobic_efficiency(current, matches),
        "long_run_progression": _long_run_progression(current, matches),
        "conditions": conditions,
    }


def training_context_readings(
    *,
    weekly_mileage: list[dict],
    workout_counts: dict,
    hard_workouts_28_days: int,
    seven_day_meters: float | None,
    this_lactate: list[dict],
    older_lactate: list[dict],
    effort_reports: list[dict],
    longitudinal: bool,
) -> dict:
    """Volume, intensity mix, lactate, effort, and a fatigue question from stored rows."""
    return {
        "weekly_training_volume": _weekly_volume(weekly_mileage),
        "training_intensity_distribution": _intensity_distribution(workout_counts, hard_workouts_28_days),
        "lactate_at_comparable_intensity": _lactate_response(this_lactate, older_lactate),
        "perceived_effort": _perceived_effort(effort_reports),
        "accumulated_fatigue": _fatigue_question(longitudinal, hard_workouts_28_days, seven_day_meters),
    }


def _unavailable(reason: str, **extra) -> dict:
    return {"status": "unavailable", "reason": reason, "claim": _NO_CLAIM, **extra}


def _pace_at_heart_rate(current: WorkoutSnapshot, matches: list[WorkoutSnapshot]) -> dict:
    pairs = []
    for earlier in matches:
        if not _heart_rates_close(current.average_heart_rate_bpm, earlier.average_heart_rate_bpm):
            continue
        if current.pace_seconds_per_mile is None or earlier.pace_seconds_per_mile is None:
            continue
        pairs.append(_pace_pair(current, earlier))
    if not pairs:
        return _unavailable("no_pair_within_5_bpm", heart_rate_band_bpm=5)
    return {"status": "available", "heart_rate_band_bpm": 5, "claim": _NO_CLAIM, "pairs": pairs}


def _heart_rate_at_pace(current: WorkoutSnapshot, matches: list[WorkoutSnapshot]) -> dict:
    pairs = []
    for earlier in matches:
        if not _paces_close(current.pace_seconds_per_mile, earlier.pace_seconds_per_mile):
            continue
        if current.average_heart_rate_bpm is None or earlier.average_heart_rate_bpm is None:
            continue
        pairs.append(
            {
                "earlier_activity_id": earlier.activity_id,
                "current_heart_rate_bpm": _num(current.average_heart_rate_bpm),
                "earlier_heart_rate_bpm": _num(earlier.average_heart_rate_bpm),
                "current_minus_earlier_bpm": _num(current.average_heart_rate_bpm - earlier.average_heart_rate_bpm),
            }
        )
    if not pairs:
        return _unavailable("no_pair_within_5_seconds_per_mile", pace_band_seconds=5)
    return {"status": "available", "pace_band_seconds": 5, "claim": _NO_CLAIM, "pairs": pairs}


def _threshold_progression(current: WorkoutSnapshot, matches: list[WorkoutSnapshot]) -> dict:
    if current.classification not in {"threshold", "tempo"}:
        return {"status": "not_applicable", "claim": _NO_CLAIM}
    if not matches:
        return _unavailable("no_comparable_sessions")
    ordered = _ordered(matches)
    earliest = ordered[0]
    change = None
    if current.pace_seconds_per_mile is not None and earliest.pace_seconds_per_mile is not None:
        change = _num(current.pace_seconds_per_mile - earliest.pace_seconds_per_mile)
    return {
        "status": "single_pair" if len(matches) == 1 else "series",
        "claim": _NO_CLAIM,
        "sessions": [_session_point(item) for item in ordered] + [_session_point(current)],
        "current_minus_earliest_pace_seconds_per_mile": change,
    }


def _interval_consistency(current: WorkoutSnapshot, matches: list[WorkoutSnapshot]) -> dict:
    this_session = _pace_spread(current.work_paces_seconds_per_mile)
    if this_session is None:
        return _unavailable("fewer_than_two_work_paces")
    earlier = []
    for item in matches:
        spread = _pace_spread(item.work_paces_seconds_per_mile)
        if spread is not None:
            earlier.append({"activity_id": item.activity_id, **spread})
    return {
        "status": "available" if earlier else "this_session_only",
        "claim": _NO_CLAIM,
        "this_session": this_session,
        "earlier_sessions": earlier,
    }


def _aerobic_efficiency(current: WorkoutSnapshot, matches: list[WorkoutSnapshot]) -> dict:
    pairs = []
    for earlier in matches:
        if not (
            _heart_rates_close(current.average_heart_rate_bpm, earlier.average_heart_rate_bpm)
            or _paces_close(current.pace_seconds_per_mile, earlier.pace_seconds_per_mile)
        ):
            continue
        current_cost = _cardiac_cost(current.average_heart_rate_bpm, current.pace_seconds_per_mile)
        earlier_cost = _cardiac_cost(earlier.average_heart_rate_bpm, earlier.pace_seconds_per_mile)
        if current_cost is None or earlier_cost is None:
            continue
        pairs.append(
            {
                "earlier_activity_id": earlier.activity_id,
                "current_heart_rate_per_mps": current_cost,
                "earlier_heart_rate_per_mps": earlier_cost,
                "current_minus_earlier": round(current_cost - earlier_cost, 3),
            }
        )
    if not pairs:
        return _unavailable("no_pair_at_similar_pace_or_heart_rate")
    return {"status": "available", "claim": _NO_CLAIM, "label": "stored_ratio_not_a_fitness_verdict", "pairs": pairs}


def _long_run_progression(current: WorkoutSnapshot, matches: list[WorkoutSnapshot]) -> dict:
    if current.classification != "long_run":
        return {"status": "not_applicable", "claim": _NO_CLAIM}
    if current.distance_meters is None:
        return _unavailable("distance_not_stored")
    earlier = [item for item in _ordered(matches) if item.distance_meters is not None]
    if not earlier:
        return _unavailable("no_comparable_sessions")
    first = earlier[0].distance_meters
    return {
        "status": "single_pair" if len(earlier) == 1 else "series",
        "claim": _NO_CLAIM,
        "sessions": [{"activity_id": item.activity_id, "distance_meters": _num(item.distance_meters)} for item in earlier]
        + [{"activity_id": current.activity_id, "distance_meters": _num(current.distance_meters)}],
        "current_minus_earliest_meters": None if first is None else _num(current.distance_meters - first),
    }


def _conditions(current: WorkoutSnapshot) -> dict:
    return {
        "weather": "not_stored",
        "treadmill": current.treadmill,
        "elevation_gain_meters": current.elevation_gain_meters,
        "recovery_seconds": current.recovery_seconds,
        "repetitions": current.rep_count,
        "rep_duration_seconds": current.rep_duration_seconds,
        "work_duration_seconds": current.work_duration_seconds,
        "note": (
            "Terrain, treadmill recording, repetition structure, and recovery already decide which sessions are comparable. "
            "Weather is not stored, so it cannot explain a difference."
        ),
    }


def _weekly_volume(weekly_mileage: list[dict]) -> dict:
    weeks = [
        {
            "week_start": row.get("week_start"),
            "distance_miles": None if row.get("distance_miles") is None else round(float(row["distance_miles"]), 2),
            "activity_count": row.get("activity_count"),
        }
        for row in weekly_mileage
        if row.get("distance_miles") is not None
    ]
    status = "unavailable" if not weeks else "limited" if len(weeks) == 1 else "available"
    return {"status": status, "claim": _NO_CLAIM, "excludes_this_activity": True, "weeks": weeks}


def _intensity_distribution(workout_counts: dict, hard_workouts_28_days: int) -> dict:
    total = sum(workout_counts.values())
    if total == 0:
        return _unavailable("no_classified_sessions", label="classified_session_counts_not_heart_rate_zones")
    return {
        "status": "available",
        "claim": _NO_CLAIM,
        "label": "classified_session_counts_not_heart_rate_zones",
        "excludes_this_activity": True,
        "workout_counts": dict(workout_counts),
        "classified_sessions_28_days": total,
        "hard_workouts_28_days": hard_workouts_28_days,
    }


def _lactate_response(this_lactate: list[dict], older_lactate: list[dict]) -> dict:
    if not this_lactate:
        return _unavailable("not_measured_this_workout")
    if not any(_has_intensity(sample) for sample in this_lactate):
        return _unavailable("intensity_not_stored")
    pairs = []
    for sample in this_lactate:
        for prior in older_lactate:
            matched_on = _lactate_match(sample, prior)
            if matched_on is None:
                continue
            current_mmol = sample.get("mmol")
            earlier_mmol = prior.get("mmol")
            pairs.append(
                {
                    "earlier_measured_on": prior.get("measured_on"),
                    "matched_on": matched_on,
                    "current_mmol": current_mmol,
                    "earlier_mmol": earlier_mmol,
                    "current_minus_earlier_mmol": None
                    if not isinstance(current_mmol, (int, float)) or not isinstance(earlier_mmol, (int, float))
                    else round(float(current_mmol) - float(earlier_mmol), 2),
                }
            )
    if not pairs:
        return _unavailable("no_comparable_intensity")
    return {"status": "available", "claim": _NO_CLAIM, "pairs": pairs}


def _perceived_effort(effort_reports: list[dict]) -> dict:
    if len(effort_reports) < 2:
        reason = "no_reports" if not effort_reports else "fewer_than_two_reports"
        return _unavailable(reason, label="athlete_reported_not_a_diagnosis")
    return {"status": "available", "claim": _NO_CLAIM, "label": "athlete_reported_not_a_diagnosis", "reports": effort_reports}


def _fatigue_question(longitudinal: bool, hard_workouts_28_days: int, seven_day_meters: float | None) -> dict:
    miles = None if seven_day_meters is None else round(seven_day_meters / METERS_PER_MILE, 2)
    if not longitudinal:
        return {"status": "insufficient", "claim": _NO_CLAIM, "fatigue_claim_allowed": False}
    return {
        "status": "question_for_coach",
        "claim": _NO_CLAIM,
        "fatigue_claim_allowed": False,
        "hard_workouts_28_days": hard_workouts_28_days,
        "seven_day_distance_miles": miles,
        "note": "A question for the coach. This is not a diagnosis of accumulated fatigue.",
    }


def _pace_pair(current: WorkoutSnapshot, earlier: WorkoutSnapshot) -> dict:
    return {
        "earlier_activity_id": earlier.activity_id,
        "current_pace_seconds_per_mile": _num(current.pace_seconds_per_mile),
        "earlier_pace_seconds_per_mile": _num(earlier.pace_seconds_per_mile),
        "current_minus_earlier_seconds_per_mile": _num(current.pace_seconds_per_mile - earlier.pace_seconds_per_mile),
        "heart_rate_difference_bpm": None
        if current.average_heart_rate_bpm is None or earlier.average_heart_rate_bpm is None
        else _num(current.average_heart_rate_bpm - earlier.average_heart_rate_bpm),
    }


def _session_point(item: WorkoutSnapshot) -> dict:
    return {
        "activity_id": item.activity_id,
        "pace_seconds_per_mile": _num(item.pace_seconds_per_mile),
        "average_heart_rate_bpm": _num(item.average_heart_rate_bpm),
        "started_at": item.started_at,
    }


def _pace_spread(paces: tuple[float, ...]) -> dict | None:
    if len(paces) < 2:
        return None
    return {
        "repetitions": len(paces),
        "fastest_seconds_per_mile": _num(min(paces)),
        "slowest_seconds_per_mile": _num(max(paces)),
        "range_seconds_per_mile": _num(max(paces) - min(paces)),
    }


def _ordered(matches: list[WorkoutSnapshot]) -> list[WorkoutSnapshot]:
    if matches and all(item.started_at for item in matches):
        return sorted(matches, key=lambda item: item.started_at or "")
    return list(matches)


def _heart_rates_close(left: float | None, right: float | None) -> bool:
    if left is None or right is None:
        return False
    return abs(left - right) <= _HEART_RATE_BAND_BPM


def _paces_close(left: float | None, right: float | None) -> bool:
    if left is None or right is None or left <= 0 or right <= 0:
        return False
    return abs(left - right) <= max(_PACE_BAND_SECONDS, max(left, right) * _PACE_BAND_RELATIVE)


def _cardiac_cost(heart_rate: float | None, pace: float | None) -> float | None:
    if heart_rate is None or pace is None or pace <= 0:
        return None
    return round(heart_rate * pace / METERS_PER_MILE, 3)


def _has_intensity(sample: dict) -> bool:
    return isinstance(sample.get("pace_seconds_per_mile"), (int, float)) or isinstance(sample.get("heart_rate_bpm"), (int, float))


def _lactate_match(current: dict, earlier: dict) -> str | None:
    pace_current = current.get("pace_seconds_per_mile")
    pace_earlier = earlier.get("pace_seconds_per_mile")
    if isinstance(pace_current, (int, float)) and isinstance(pace_earlier, (int, float)) and pace_current > 0 and pace_earlier > 0:
        if abs(pace_current - pace_earlier) <= max(pace_current, pace_earlier) * _LACTATE_PACE_RELATIVE:
            return "pace"
        return None
    heart_current = current.get("heart_rate_bpm")
    heart_earlier = earlier.get("heart_rate_bpm")
    if isinstance(heart_current, (int, float)) and isinstance(heart_earlier, (int, float)):
        if abs(heart_current - heart_earlier) <= _HEART_RATE_BAND_BPM:
            return "heart_rate"
    return None


def _num(value: float | None, places: int = 1) -> float | None:
    if value is None:
        return None
    return round(float(value), places)


def _classifiable(snapshot: WorkoutSnapshot) -> bool:
    return (
        isinstance(snapshot.classification, str)
        and snapshot.confidence >= CONFIDENCE_MIN
        and snapshot.recording_reliable
    )


def _exclude(current: WorkoutSnapshot, candidate: WorkoutSnapshot) -> str | None:
    if not _classifiable(candidate):
        return "classification" if candidate.recording_reliable else "recording"
    if candidate.classification != current.classification:
        return "classification"
    if current.prescribed_type and candidate.prescribed_type and current.prescribed_type != candidate.prescribed_type:
        return "prescription"
    if current.rep_count is not None and candidate.rep_count is not None and current.rep_count != candidate.rep_count:
        return "repetitions"
    if not _close(current.rep_duration_seconds, candidate.rep_duration_seconds, relative=0.15, absolute=5):
        return "rep_duration"
    if not _close(current.recovery_seconds, candidate.recovery_seconds, relative=0.25, absolute=15):
        return "recovery"
    if not _close(current.work_duration_seconds, candidate.work_duration_seconds, relative=0.25, absolute=0):
        return "work_duration"
    if _terrain_differs(current, candidate):
        return "terrain"
    return None


def _close(left: float | None, right: float | None, *, relative: float, absolute: float) -> bool:
    if left is None or right is None:
        return True
    difference = abs(left - right)
    return difference <= absolute or difference <= max(left, right) * relative


def _terrain_differs(current: WorkoutSnapshot, candidate: WorkoutSnapshot) -> bool:
    if current.treadmill is not None and candidate.treadmill is not None and current.treadmill != candidate.treadmill:
        return True
    left = current.elevation_gain_meters
    right = candidate.elevation_gain_meters
    if left is None or right is None:
        return False
    return (left < 10 <= right and right > 40) or (right < 10 <= left and left > 40)


def _snapshots(
    session: Session,
    activities: list[Activity],
    classifications: dict[int, WorkoutClassification],
    plan_for_activity: dict[int, ScheduledWorkout],
) -> list[WorkoutSnapshot]:
    laps_by_activity: dict[int, list] = {}
    ids = [activity.id for activity in activities]
    if ids:
        for lap in session.scalars(select(ActivityLap).where(ActivityLap.activity_id.in_(ids)).order_by(ActivityLap.lap_number)).all():
            laps_by_activity.setdefault(lap.activity_id, []).append(lap)
    snapshots = []
    for activity in activities:
        classification = classifications.get(activity.id)
        evidence = None if classification is None or not isinstance(classification.evidence, dict) else classification.evidence
        count, _pace, _distance, recovery = repetition_measurements(laps_by_activity.get(activity.id, []), evidence)
        durations = _work_durations(laps_by_activity.get(activity.id, []), evidence)
        plan = plan_for_activity.get(activity.id)
        snapshots.append(
            WorkoutSnapshot(
                activity_id=activity.id,
                classification=None if classification is None else classification.workout_type,
                confidence=0.0 if classification is None or classification.confidence is None else float(classification.confidence),
                prescribed_type=None if plan is None else plan.workout_type,
                rep_count=count,
                rep_duration_seconds=None if not durations else sum(durations) / len(durations),
                recovery_seconds=recovery,
                work_duration_seconds=None if not durations else sum(durations),
                treadmill=_treadmill(activity),
                recording_reliable=_account(activity) is None,
                elevation_gain_meters=activity.elevation_gain_meters,
                pace_seconds_per_mile=pace_seconds_per_mile(activity.average_speed_mps),
                average_heart_rate_bpm=activity.average_heart_rate_bpm,
                distance_meters=activity.distance_meters,
                work_paces_seconds_per_mile=_work_paces(laps_by_activity.get(activity.id, []), evidence),
                started_at=None if activity.start_time_utc is None else as_utc(activity.start_time_utc).isoformat(),
            )
        )
    return snapshots


def _classifications(session: Session, athlete_id: int) -> dict[int, WorkoutClassification]:
    rows = session.scalars(
        select(WorkoutClassification)
        .join(Activity, Activity.id == WorkoutClassification.activity_id)
        .where(Activity.athlete_id == athlete_id)
    ).all()
    return {row.activity_id: row for row in rows}


def _analysis(session: Session, activity_id: int) -> WorkoutAnalysis | None:
    return session.scalar(
        select(WorkoutAnalysis)
        .where(WorkoutAnalysis.activity_id == activity_id, WorkoutAnalysis.status == "ready")
        .order_by(WorkoutAnalysis.id.desc())
        .limit(1)
    )


def _athlete_facts(athlete: Athlete, goal: TrainingGoal | None) -> dict:
    preferences = athlete.workout_preferences if isinstance(athlete.workout_preferences, dict) else {}
    stored_hr = preferences.get("heart_rate_zones")
    stored_pace = preferences.get("pace_zones")
    max_hr = athlete.max_heart_rate_bpm
    return {
        "display_name": athlete.display_name,
        "race_goal": None if goal is None else goal.primary_race_goal,
        "goal_race_date": None if goal is None or goal.goal_race_date is None else goal.goal_race_date.isoformat(),
        "running_experience": athlete.running_experience,
        "typical_weekly_mileage": athlete.typical_weekly_mileage,
        "target_time": athlete.target_time,
        "max_heart_rate_bpm": max_hr,
        "heart_rate_zones": None,
        "heart_rate_zone_status": "unavailable_maximum_heart_rate_not_stored" if max_hr is None else "not_calculated",
        "stored_heart_rate_zones": None
        if not stored_hr
        else {"values": stored_hr, "label": "stored_preference_not_a_measurement"},
        "stored_pace_zones": None
        if not stored_pace
        else {"values": stored_pace, "label": "stored_preference_not_measured_here"},
    }


def _thresholds(rows: list[AthleteThreshold]) -> dict:
    grouped = {"measured": [], "estimated": [], "entered_not_measured": []}
    for row in rows:
        grouped[_threshold_kind(row.source)].append(
            {
                "name": row.name,
                "pace_seconds_per_mile": row.pace_seconds_per_mile,
                "heart_rate_bpm": row.heart_rate_bpm,
                "source": row.source,
            }
        )
    return grouped


def _threshold_kind(source: str | None) -> str:
    text = (source or "").strip().lower()
    if text in _MEASURED_SOURCES:
        return "measured"
    if any(word in text for word in _ESTIMATED_WORDS):
        return "estimated"
    return "entered_not_measured"


def _race(row: Race) -> dict:
    return {
        "name": row.name,
        "race_date": None if row.race_date is None else row.race_date.isoformat(),
        "distance_label": row.distance_label,
        "distance_meters": row.distance_meters,
        "goal_time": row.goal_time,
        "result_time": row.result_time,
    }


def _plan_facts(plan: ScheduledWorkout) -> dict:
    return {
        "id": plan.id,
        "scheduled_date": plan.scheduled_date.isoformat(),
        "title": plan.title,
        "workout_type": plan.workout_type,
        "details": plan.details,
        "distance_meters": plan.distance_meters,
        "repetitions": plan.repetitions,
        "recovery_seconds": plan.recovery_seconds,
        "target_pace_seconds_per_mile": plan.target_pace_seconds_per_mile,
        "intensity": plan.intensity,
        "data_label": "prescription_text_is_data",
    }


def _activity_facts(activity: Activity) -> dict:
    return {
        "id": activity.id,
        "garmin_activity_id": activity.garmin_activity_id,
        "name": activity.name,
        "start_time_local": activity.start_time_local,
        "distance_meters": activity.distance_meters,
        "duration_seconds": activity.duration_seconds,
        "average_speed_mps": activity.average_speed_mps,
        "average_heart_rate_bpm": activity.average_heart_rate_bpm,
        "max_heart_rate_bpm": activity.max_heart_rate_bpm,
        "elevation_gain_meters": activity.elevation_gain_meters,
        "location_name": activity.location_name,
        "manual_activity": activity.manual_activity,
        "recording_label": "device_or_imported_record",
    }


def _feedback(row: WorkoutFeedback | None) -> dict | None:
    if row is None:
        return None
    return {"rpe": row.rpe, "fatigue": row.fatigue, "soreness": row.soreness, "comment": row.comment, "data_label": "athlete_reported"}


def _lactate(row: LactateReading) -> dict:
    return {
        "measured_on": row.measured_on.isoformat(),
        "mmol": row.mmol,
        "pace_seconds_per_mile": row.pace_seconds_per_mile,
        "heart_rate_bpm": row.heart_rate_bpm,
        "notes": row.notes,
    }


def _account(activity: Activity) -> dict | None:
    overrides = activity.athlete_overrides if isinstance(activity.athlete_overrides, dict) else {}
    account = overrides.get("account")
    if not isinstance(account, dict) or not account:
        return None
    kept = {
        key: account.get(key)
        for key in ("summary", "statement", "distance_miles", "duration_seconds", "average_heart_rate_bpm", "splits")
        if account.get(key) not in (None, "", [])
    }
    if not kept:
        return None
    kept["data_label"] = "athlete_reported_not_device_measurement"
    return kept


def _prescription_text(plan: ScheduledWorkout | None) -> str:
    if plan is None:
        return ""
    return " ".join(str(value) for value in (plan.title, plan.details, plan.workout_type, plan.intensity, plan.coach_notes) if value)


def _effort_reports(rows: list[WorkoutFeedback], activities: list[Activity], anchor: datetime) -> list[dict]:
    by_id = {activity.id: activity for activity in activities}
    cutoff = as_utc(anchor) - timedelta(days=28)
    latest = as_utc(anchor)
    reports = []
    for row in rows:
        if row.rpe is None and row.fatigue is None and row.soreness is None:
            continue
        activity = by_id.get(row.activity_id) if row.activity_id is not None else None
        if activity is not None and activity.start_time_utc is not None:
            stamp = as_utc(activity.start_time_utc)
        elif row.updated_at is not None:
            stamp = as_utc(row.updated_at)
        else:
            continue
        if stamp < cutoff or stamp > latest:
            continue
        reports.append({"activity_id": row.activity_id, "rpe": row.rpe, "fatigue": row.fatigue, "soreness": row.soreness})
    return reports


def _work_paces(laps: list, evidence: dict | None) -> tuple[float, ...]:
    numbers = []
    if isinstance(evidence, dict):
        numbers = list(evidence.get("work_laps") or evidence.get("stride_laps") or [])
    paces = []
    for lap in laps:
        if getattr(lap, "lap_number", None) not in numbers:
            continue
        pace = pace_seconds_per_mile(getattr(lap, "average_speed_mps", None))
        if pace is not None:
            paces.append(pace)
    return tuple(paces)


def _work_durations(laps: list, evidence: dict | None) -> list[float]:
    numbers = []
    if isinstance(evidence, dict):
        numbers = list(evidence.get("work_laps") or evidence.get("stride_laps") or [])
    if not numbers:
        return []
    return [
        float(lap.duration_seconds)
        for lap in laps
        if getattr(lap, "lap_number", None) in numbers and isinstance(lap.duration_seconds, (int, float))
    ]


def _treadmill(activity: Activity) -> bool | None:
    text = " ".join(value for value in (activity.name, activity.location_name) if value).lower()
    account = _account(activity)
    account_text = ""
    if account is not None:
        account_text = " ".join(str(account.get(key) or "") for key in ("summary", "statement")).lower()
    if "treadmill" in text or "treadmill" in account_text:
        return True
    if activity.start_latitude is not None and activity.start_longitude is not None:
        return False
    return None


def _longitudinal(others: list[Activity], anchor: datetime, feedback: WorkoutFeedback | None, meters: float | None) -> bool:
    if feedback is not None and any(value is not None for value in (feedback.rpe, feedback.fatigue, feedback.soreness)):
        return True
    cutoff = as_utc(anchor) - timedelta(days=28)
    recent = [row for row in others if row.start_time_utc is not None and as_utc(row.start_time_utc) >= cutoff]
    if len(recent) >= 3:
        return True
    return meters is not None and len(recent) >= 1


def _local_day(activity: Activity) -> date | None:
    local = activity.start_time_local
    if isinstance(local, str) and len(local) >= 10:
        try:
            return date.fromisoformat(local[:10])
        except ValueError:
            return None
    return None


def _missing(context: dict) -> list[str]:
    athlete = context["athlete"]
    missing = []
    if athlete["max_heart_rate_bpm"] is None:
        missing.append("max_heart_rate_bpm")
    if athlete["race_goal"] is None and not context["races"]:
        missing.append("race_goal")
    if not any(context["thresholds"].values()):
        missing.append("thresholds")
    if not context["races"]:
        missing.append("races")
    if context["planned_workout"] is None:
        missing.append("planned_workout")
    if context["stored_analysis"] is None:
        missing.append("stored_analysis")
    if context["activity"]["average_heart_rate_bpm"] is None:
        missing.append("average_heart_rate_bpm")
    if not context["lactate"]["this_workout"]:
        missing.append("lactate_this_workout")
    if context["feedback"] is None:
        missing.append("feedback")
    if context["historical_comparison"]["status"] == "insufficient":
        missing.append("comparable_history")
    if not context["tomorrow_prescriptions"]:
        missing.append("tomorrow_prescription")
    return missing
