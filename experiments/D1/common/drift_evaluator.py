




































from __future__ import annotations

from collections import defaultdict
from math import sqrt
from statistics import mean, median, stdev
from typing import Any

from scipy.stats import t as student_t

from experiments.D1 import config






def _safe_float(value: Any) -> float | None:


    if value is None:
        return None

    try:
        result = float(value)
    except (TypeError, ValueError):
        return None

    if result != result:
        return None

    if result in (
        float("inf"),
        float("-inf"),
    ):
        return None

    return result


def _is_alarm(record: dict) -> bool:


    return bool(
        record.get("drift_detected", False)
    )


def _alarm_direction(record: dict) -> str | None:


    direction = record.get("drift_direction")

    if direction is None:
        return None

    return str(direction).upper()


def _valid_records(
    records: list[dict],
) -> list[dict]:


    return [
        record
        for record in records
        if (
            bool(record.get("drift_eligible", False))
            and bool(record.get("cusum_applied", True))
        )
    ]


def _mean_or_none(
    values: list[float | None],
) -> float | None:


    valid = [
        float(value)
        for value in values
        if value is not None
    ]

    return mean(valid) if valid else None


def _sample_std_or_none(
    values: list[float | None],
) -> float | None:


    valid = [
        float(value)
        for value in values
        if value is not None
    ]

    if len(valid) < 2:
        return None

    return stdev(valid)


def _mean_confidence_interval(
    values: list[float | None],
    confidence: float = 0.95,
) -> dict:





    valid = [
        float(value)
        for value in values
        if value is not None
    ]

    n = len(valid)

    if n == 0:
        return {
            "n": 0,
            "mean": None,
            "std": None,
            "ci95_lower": None,
            "ci95_upper": None,
        }

    sample_mean = mean(valid)

    if n < 2:
        return {
            "n": n,
            "mean": sample_mean,
            "std": None,
            "ci95_lower": None,
            "ci95_upper": None,
        }

    sample_std = stdev(valid)

    standard_error = (
        sample_std / sqrt(n)
    )

    alpha = 1.0 - confidence

    critical_value = float(
        student_t.ppf(
            1.0 - alpha / 2.0,
            df=n - 1,
        )
    )

    margin = critical_value * standard_error

    return {
        "n": n,
        "mean": sample_mean,
        "std": sample_std,
        "ci95_lower": sample_mean - margin,
        "ci95_upper": sample_mean + margin,
    }


def _proportion_confidence_interval(
    values: list[bool | int | float],
    confidence: float = 0.95,
) -> dict:









    numeric_values = [
        float(bool(value))
        for value in values
    ]

    return _mean_confidence_interval(
        numeric_values,
        confidence=confidence,
    )






def estimate_drift_magnitude(
    replication: dict,
) -> dict:





























    scenario = replication.get("scenario", {})

    drift_fraction = _safe_float(
        scenario.get("drift_fraction")
    )

    if drift_fraction is None or drift_fraction == 0.0:
        return {
            "magnitude_estimation_available": False,
            "estimated_drift_percent": None,
            "true_drift_percent": (
                abs(drift_fraction) * 100.0
                if drift_fraction is not None
                else None
            ),
            "absolute_magnitude_error_percent": None,
            "signed_magnitude_error_percent": None,
            "matched_workers": 0,
            "baseline_duration_count": 0,
            "post_drift_duration_count": 0,
            "worker_estimates": [],
        }

    activation_time = _safe_float(
        replication.get("activation_time")
    )

    if activation_time is None:
        return {
            "magnitude_estimation_available": False,
            "estimated_drift_percent": None,
            "true_drift_percent": abs(drift_fraction) * 100.0,
            "absolute_magnitude_error_percent": None,
            "signed_magnitude_error_percent": None,
            "matched_workers": 0,
            "baseline_duration_count": 0,
            "post_drift_duration_count": 0,
            "worker_estimates": [],
        }

    duration_records = replication.get(
        "processing_duration_ground_truth",
        [],
    )

    baseline_by_worker: dict[str, list[float]] = defaultdict(list)

    post_by_worker: dict[str, list[float]] = defaultdict(list)

    for record in duration_records:

        worker_id = record.get("worker_id")

        if worker_id is None:
            continue

        worker_key = str(worker_id)

        timestamp = _safe_float(
            record.get("timestamp")
        )

        if timestamp is None:
            continue

        original_duration = _safe_float(
            record.get("original_duration")
        )

        transformed_duration = _safe_float(
            record.get("transformed_duration")
        )

        if (
            original_duration is None
            or transformed_duration is None
            or original_duration <= 0
            or transformed_duration <= 0
        ):
            continue

        drift_active = bool(
            record.get("drift_active", False)
        )

        if (
            timestamp < activation_time
            and not drift_active
        ):
            baseline_by_worker[worker_key].append(
                original_duration
            )

        elif (
            timestamp >= activation_time
            and drift_active
        ):
            post_by_worker[worker_key].append(
                transformed_duration
            )

    worker_estimates = []

    weighted_estimate_sum = 0.0
    total_weight = 0

    for worker_key in sorted(
        set(baseline_by_worker)
        & set(post_by_worker)
    ):

        baseline_values = baseline_by_worker[worker_key]
        post_values = post_by_worker[worker_key]

        if not baseline_values or not post_values:
            continue

        baseline_mean = mean(baseline_values)
        post_mean = mean(post_values)

        if baseline_mean <= 0:
            continue

        estimated_change = (
            post_mean / baseline_mean - 1.0
        ) * 100.0




        weight = min(
            len(baseline_values),
            len(post_values),
        )

        weighted_estimate_sum += (
            estimated_change * weight
        )

        total_weight += weight

        worker_estimates.append({
            "worker_id": worker_key,
            "baseline_count": len(baseline_values),
            "post_drift_count": len(post_values),
            "baseline_mean_duration": baseline_mean,
            "post_drift_mean_duration": post_mean,
            "estimated_drift_percent": estimated_change,
            "weight": weight,
        })

    if total_weight == 0:
        estimated_drift_percent = None
    else:
        estimated_drift_percent = (
            weighted_estimate_sum / total_weight
        )

    true_drift_percent = (
        drift_fraction * 100.0
    )

    if estimated_drift_percent is None:
        absolute_error = None
        signed_error = None
    else:


        signed_error = (
            estimated_drift_percent - true_drift_percent
        )


        absolute_error = abs(
            abs(estimated_drift_percent)
            - abs(true_drift_percent)
        )

    return {
        "magnitude_estimation_available": (
            estimated_drift_percent is not None
        ),
        "estimated_drift_percent": estimated_drift_percent,
        "true_drift_percent": true_drift_percent,
        "absolute_magnitude_error_percent": absolute_error,
        "signed_magnitude_error_percent": signed_error,
        "matched_workers": len(worker_estimates),
        "baseline_duration_count": sum(
            len(values)
            for values in baseline_by_worker.values()
        ),
        "post_drift_duration_count": sum(
            len(values)
            for values in post_by_worker.values()
        ),
        "worker_estimates": worker_estimates,
    }






def evaluate_replication(
    replication: dict,
) -> dict:
























    scenario = replication.get("scenario", {})

    scenario_id = scenario.get(
        "scenario_id",
        replication.get("scenario_id", "UNKNOWN"),
    )

    drift_fraction = float(
        scenario.get("drift_fraction", 0.0)
    )

    has_drift = drift_fraction != 0.0

    expected_direction = (
        "POSITIVE" if drift_fraction > 0
        else "NEGATIVE" if drift_fraction < 0
        else "NONE"
    )

    status = replication.get(
        "status",
        "UNKNOWN",
    )

    evaluation_complete = (
        status == "COMPLETED"
        and len(
            _valid_records(
                replication.get("post_drift_records", [])
            )
        ) >= config.POST_DRIFT_ELIGIBLE_OBSERVATIONS
    )

    pre_records = _valid_records(
        replication.get("pre_drift_records", [])
    )

    evaluation_records = _valid_records(
        replication.get("post_drift_records", [])
    )





    baseline_alarms = [
        record
        for record in pre_records
        if _is_alarm(record)
    ]





    evaluation_alarms = [
        record
        for record in evaluation_records
        if _is_alarm(record)
    ]

    correct_alarms = []
    wrong_direction_alarms = []

    if has_drift:

        correct_alarms = [
            record
            for record in evaluation_alarms
            if (
                _alarm_direction(record)
                == expected_direction
            )
        ]

        wrong_direction_alarms = [
            record
            for record in evaluation_alarms
            if (
                _alarm_direction(record)
                != expected_direction
            )
        ]

        first_correct_alarm = (
            correct_alarms[0]
            if correct_alarms
            else None
        )

    else:



        wrong_direction_alarms = list(
            evaluation_alarms
        )

        first_correct_alarm = None





    if not has_drift or not evaluation_complete:

        detected = None if has_drift else False
        missed = None

        detection_delay_observations = None
        detection_delay_simulation_time = None

    else:

        detected = first_correct_alarm is not None
        missed = not detected

        if detected:

            detection_delay_observations = next(
                (
                    index + 1
                    for index, record in enumerate(
                        evaluation_records
                    )
                    if record is first_correct_alarm
                ),
                None,
            )

            first_evaluation_timestamp = _safe_float(
                evaluation_records[0].get("timestamp")
            )

            alarm_timestamp = _safe_float(
                first_correct_alarm.get("timestamp")
            )

            if (
                first_evaluation_timestamp is not None
                and alarm_timestamp is not None
            ):
                detection_delay_simulation_time = (
                    alarm_timestamp
                    - first_evaluation_timestamp
                )
            else:
                detection_delay_simulation_time = None

        else:

            detection_delay_observations = None
            detection_delay_simulation_time = None





    if has_drift:




        false_alarm_records = []
        false_alarm_observation_count = None
        false_alarm_count = None
        false_alarm_replication = None
        false_alarms_per_100 = None

    else:



        false_alarm_records = evaluation_alarms
        false_alarm_observation_count = len(
            evaluation_records
        )
        false_alarm_count = len(
            evaluation_alarms
        )

        false_alarm_replication = (
            bool(false_alarm_count > 0)
            if evaluation_complete
            else None
        )

        false_alarms_per_100 = (
            (
                false_alarm_count
                / false_alarm_observation_count
            ) * 100.0
            if (
                evaluation_complete
                and false_alarm_observation_count > 0
            )
            else None
        )

    baseline_false_alarm_count = len(baseline_alarms)

    baseline_false_alarm_observation_count = len(pre_records)

    baseline_false_alarm_replication = (
        bool(baseline_false_alarm_count > 0)
        if len(pre_records) >= config.PRE_DRIFT_ELIGIBLE_OBSERVATIONS
        else None
    )

    baseline_false_alarms_per_100 = (
        (
            baseline_false_alarm_count
            / baseline_false_alarm_observation_count
        ) * 100.0
        if (
            baseline_false_alarm_replication is not None
            and baseline_false_alarm_observation_count > 0
        )
        else None
    )

    drift_baseline_alarm_count = (
        len(baseline_alarms)
        if has_drift
        else 0
    )

    stable_baseline_alarm_count = (
        len(baseline_alarms)
        if not has_drift
        else 0
    )





    if has_drift and evaluation_alarms:

        direction_accuracy = (
            len(correct_alarms)
            / len(evaluation_alarms)
        )

    elif has_drift:
        direction_accuracy = None

    else:
        direction_accuracy = None





    total_alarm_count = (
        len(baseline_alarms)
        + len(evaluation_alarms)
    )

    positive_alarm_count = sum(
        _alarm_direction(record) == "POSITIVE"
        for record in (
            baseline_alarms + evaluation_alarms
        )
    )

    negative_alarm_count = sum(
        _alarm_direction(record) == "NEGATIVE"
        for record in (
            baseline_alarms + evaluation_alarms
        )
    )





    residuals = [
        _safe_float(record.get("timing_error"))
        for record in evaluation_records
    ]

    valid_residuals = [
        value
        for value in residuals
        if value is not None
    ]





    magnitude_metrics = estimate_drift_magnitude(
        replication
    )





    return {
        "scenario_id": scenario_id,
        "scenario_type": scenario.get("scenario_type"),
        "variability_level": scenario.get("variability_level"),

        "drift_fraction": drift_fraction,
        "drift_magnitude_percent": abs(
            drift_fraction
        ) * 100.0,
        "drift_direction": expected_direction,
        "has_drift": has_drift,

        "replication_index": replication.get(
            "replication_index"
        ),

        "status": status,
        "evaluation_complete": evaluation_complete,

        "pre_drift_eligible_observations": len(
            pre_records
        ),
        "post_drift_eligible_observations": len(
            evaluation_records
        ),

        "baseline_false_alarm_count": (
            baseline_false_alarm_count
        ),

        "baseline_false_alarm_observation_count": (
            baseline_false_alarm_observation_count
        ),

        "baseline_false_alarm_replication": (
            baseline_false_alarm_replication
        ),

        "baseline_false_alarms_per_100_observations": (
            baseline_false_alarms_per_100
        ),

        "drift_baseline_alarm_count": (
            drift_baseline_alarm_count
        ),

        "stable_baseline_alarm_count": (
            stable_baseline_alarm_count
        ),

        "false_alarm_count": false_alarm_count,
        "false_alarm_replication": false_alarm_replication,

        "false_alarm_observation_count": (
            false_alarm_observation_count
        ),

        "false_alarms_per_100_observations": (
            false_alarms_per_100
        ),

        "detected": detected,
        "missed": missed,

        "detection_delay_observations": (
            detection_delay_observations
        ),

        "detection_delay_simulation_time": (
            detection_delay_simulation_time
        ),

        "correct_direction_alarm_count": len(
            correct_alarms
        ),

        "wrong_direction_alarm_count": len(
            wrong_direction_alarms
        ),

        "evaluation_alarm_count": len(
            evaluation_alarms
        ),

        "repeated_alarm_count": (
            max(0, len(correct_alarms) - 1)
            if has_drift
            else 0
        ),

        "post_drift_alarm_count": len(
            evaluation_alarms
        ),

        "total_alarm_count": total_alarm_count,

        "direction_accuracy": direction_accuracy,

        "positive_alarm_count": positive_alarm_count,
        "negative_alarm_count": negative_alarm_count,

        "mean_post_drift_residual": (
            mean(valid_residuals)
            if valid_residuals
            else None
        ),

        "median_post_drift_residual": (
            median(valid_residuals)
            if valid_residuals
            else None
        ),

        "std_post_drift_residual": (
            stdev(valid_residuals)
            if len(valid_residuals) >= 2
            else None
        ),

        **magnitude_metrics,

        "activation_time": replication.get(
            "activation_time"
        ),

        "evaluation_start_time": replication.get(
            "evaluation_start_time"
        ),

        "injector_status": replication.get(
            "injector_status"
        ),

        "detector_status": replication.get(
            "detector_status"
        ),

        "event_audit": replication.get(
            "event_audit"
        ),
    }






def evaluate_all_replications(
    replications: list[dict],
) -> list[dict]:


    return [
        evaluate_replication(replication)
        for replication in replications
    ]






def aggregate_scenario_results(
    replication_metrics: list[dict],
) -> list[dict]:












    groups = defaultdict(list)

    for result in replication_metrics:
        groups[result["scenario_id"]].append(result)

    aggregated = []

    for scenario_id, rows in sorted(
        groups.items()
    ):

        has_drift = bool(
            rows[0]["has_drift"]
        )

        completed_rows = [
            row
            for row in rows
            if row["evaluation_complete"]
        ]

        incomplete_rows = [
            row
            for row in rows
            if not row["evaluation_complete"]
        ]





        detected_rows = [
            row
            for row in completed_rows
            if row["detected"] is True
        ]

        missed_rows = [
            row
            for row in completed_rows
            if row["missed"] is True
        ]

        if has_drift and completed_rows:

            detection_indicators = [
                bool(row["detected"])
                for row in completed_rows
            ]

            miss_indicators = [
                bool(row["missed"])
                for row in completed_rows
            ]

            detection_ci = _proportion_confidence_interval(
                detection_indicators
            )

            miss_ci = _proportion_confidence_interval(
                miss_indicators
            )

            detection_rate = detection_ci["mean"]
            miss_rate = miss_ci["mean"]

        else:

            detection_ci = _proportion_confidence_interval([])
            miss_ci = _proportion_confidence_interval([])

            detection_rate = None
            miss_rate = None








        if not has_drift:
            false_alarm_rows = [
                row
                for row in completed_rows
                if row["false_alarm_replication"] is True
            ]

            false_alarm_indicators = [
                bool(row["false_alarm_replication"])
                for row in completed_rows
            ]

            false_alarm_ci = _proportion_confidence_interval(
                false_alarm_indicators
            )

            false_alarm_proportion = (
                false_alarm_ci["mean"]
                if completed_rows
                else None
            )

            false_alarm_rates = [
                row["false_alarms_per_100_observations"]
                for row in completed_rows
                if row["false_alarms_per_100_observations"] is not None
            ]

            false_alarm_rate_ci = _mean_confidence_interval(
                false_alarm_rates
            )
        else:
            false_alarm_rows = []
            false_alarm_ci = _proportion_confidence_interval([])
            false_alarm_proportion = None
            false_alarm_rate_ci = _mean_confidence_interval([])

        drift_baseline_alarm_total = sum(
            row.get("drift_baseline_alarm_count", 0) or 0
            for row in completed_rows
        )

        stable_baseline_alarm_total = sum(
            row.get("stable_baseline_alarm_count", 0) or 0
            for row in completed_rows
        )

        baseline_alarm_indicators = [
            bool(row["baseline_false_alarm_replication"])
            for row in completed_rows
            if row.get("baseline_false_alarm_replication") is not None
        ]

        baseline_alarm_proportion_ci = (
            _proportion_confidence_interval(
                baseline_alarm_indicators
            )
        )

        baseline_alarm_rates = [
            row["baseline_false_alarms_per_100_observations"]
            for row in completed_rows
            if row.get("baseline_false_alarms_per_100_observations") is not None
        ]

        baseline_alarm_rate_ci = _mean_confidence_interval(
            baseline_alarm_rates
        )

        total_baseline_false_alarms = sum(
            row.get("baseline_false_alarm_count", 0) or 0
            for row in completed_rows
        )





        detection_delays = [
            row["detection_delay_observations"]
            for row in detected_rows
            if row["detection_delay_observations"] is not None
        ]

        detection_delay_ci = _mean_confidence_interval(
            detection_delays
        )

        simulation_time_delays = [
            row["detection_delay_simulation_time"]
            for row in detected_rows
            if row["detection_delay_simulation_time"] is not None
        ]

        detection_time_ci = _mean_confidence_interval(
            simulation_time_delays
        )





        direction_accuracy_values = [
            row["direction_accuracy"]
            for row in completed_rows
            if row["direction_accuracy"] is not None
        ]

        direction_accuracy_ci = _mean_confidence_interval(
            direction_accuracy_values
        )





        magnitude_rows = [
            row
            for row in completed_rows
            if (
                has_drift
                and row.get(
                    "magnitude_estimation_available",
                    False,
                )
            )
        ]

        estimated_magnitudes = [
            row["estimated_drift_percent"]
            for row in magnitude_rows
        ]

        absolute_magnitude_errors = [
            row["absolute_magnitude_error_percent"]
            for row in magnitude_rows
        ]

        signed_magnitude_errors = [
            row["signed_magnitude_error_percent"]
            for row in magnitude_rows
        ]

        magnitude_ci = _mean_confidence_interval(
            estimated_magnitudes
        )

        absolute_error_ci = _mean_confidence_interval(
            absolute_magnitude_errors
        )

        signed_error_ci = _mean_confidence_interval(
            signed_magnitude_errors
        )





        total_false_alarms = (
            sum(
                row["false_alarm_count"]
                for row in completed_rows
                if row["false_alarm_count"] is not None
            )
            if not has_drift
            else None
        )

        total_repeated_alarms = sum(
            row.get("repeated_alarm_count", 0) or 0
            for row in completed_rows
        )

        total_evaluation_alarms = sum(
            row["evaluation_alarm_count"]
            for row in completed_rows
        )

        total_wrong_direction_alarms = sum(
            row["wrong_direction_alarm_count"]
            for row in completed_rows
        )

        total_correct_direction_alarms = sum(
            row["correct_direction_alarm_count"]
            for row in completed_rows
        )

        mean_total_alarms = _mean_confidence_interval([
            row["total_alarm_count"]
            for row in completed_rows
        ])





        mean_residual_ci = _mean_confidence_interval([
            row["mean_post_drift_residual"]
            for row in completed_rows
        ])

        median_residuals = [
            row["median_post_drift_residual"]
            for row in completed_rows
            if row["median_post_drift_residual"] is not None
        ]





        aggregate = {
            "scenario_id": scenario_id,
            "scenario_type": rows[0]["scenario_type"],
            "variability_level": rows[0]["variability_level"],

            "drift_fraction": rows[0]["drift_fraction"],
            "drift_magnitude_percent": rows[0][
                "drift_magnitude_percent"
            ],
            "drift_direction": rows[0]["drift_direction"],

            "has_drift": has_drift,

            "replications": len(rows),
            "completed_replications": len(completed_rows),
            "incomplete_replications": len(incomplete_rows),

            "detected_replications": len(detected_rows),
            "missed_replications": len(missed_rows),

            "detection_rate": detection_rate,
            "detection_rate_n": detection_ci["n"],
            "detection_rate_std": detection_ci["std"],
            "detection_rate_ci95_lower": detection_ci["ci95_lower"],
            "detection_rate_ci95_upper": detection_ci["ci95_upper"],

            "miss_rate": miss_rate,
            "miss_rate_n": miss_ci["n"],
            "miss_rate_std": miss_ci["std"],
            "miss_rate_ci95_lower": miss_ci["ci95_lower"],
            "miss_rate_ci95_upper": miss_ci["ci95_upper"],

            "false_alarm_replications": (
                len(false_alarm_rows)
                if not has_drift
                else None
            ),

            "drift_baseline_alarm_total": (
                drift_baseline_alarm_total
            ),

            "stable_baseline_alarm_total": (
                stable_baseline_alarm_total
            ),

            "total_baseline_false_alarms": (
                total_baseline_false_alarms
            ),

            "baseline_false_alarm_replications": (
                baseline_alarm_proportion_ci["n"]
            ),

            "baseline_false_alarm_proportion": (
                baseline_alarm_proportion_ci["mean"]
            ),

            "baseline_false_alarm_proportion_std": (
                baseline_alarm_proportion_ci["std"]
            ),

            "baseline_false_alarm_proportion_ci95_lower": (
                baseline_alarm_proportion_ci["ci95_lower"]
            ),

            "baseline_false_alarm_proportion_ci95_upper": (
                baseline_alarm_proportion_ci["ci95_upper"]
            ),

            "mean_baseline_false_alarms_per_100_observations": (
                baseline_alarm_rate_ci["mean"]
            ),

            "std_baseline_false_alarms_per_100_observations": (
                baseline_alarm_rate_ci["std"]
            ),

            "baseline_false_alarms_per_100_ci95_lower": (
                baseline_alarm_rate_ci["ci95_lower"]
            ),

            "baseline_false_alarms_per_100_ci95_upper": (
                baseline_alarm_rate_ci["ci95_upper"]
            ),

            "false_alarm_proportion": (
                false_alarm_proportion
            ),

            "false_alarm_proportion_n": (
                false_alarm_ci["n"]
            ),

            "false_alarm_proportion_std": (
                false_alarm_ci["std"]
            ),

            "false_alarm_proportion_ci95_lower": (
                false_alarm_ci["ci95_lower"]
            ),

            "false_alarm_proportion_ci95_upper": (
                false_alarm_ci["ci95_upper"]
            ),

            "mean_false_alarms_per_100_observations": (
                false_alarm_rate_ci["mean"]
            ),

            "std_false_alarms_per_100_observations": (
                false_alarm_rate_ci["std"]
            ),

            "false_alarms_per_100_ci95_lower": (
                false_alarm_rate_ci["ci95_lower"]
            ),

            "false_alarms_per_100_ci95_upper": (
                false_alarm_rate_ci["ci95_upper"]
            ),

            "mean_detection_delay_observations": (
                detection_delay_ci["mean"]
            ),

            "median_detection_delay_observations": (
                median(detection_delays)
                if detection_delays
                else None
            ),

            "std_detection_delay_observations": (
                detection_delay_ci["std"]
            ),

            "detection_delay_ci95_lower": (
                detection_delay_ci["ci95_lower"]
            ),

            "detection_delay_ci95_upper": (
                detection_delay_ci["ci95_upper"]
            ),

            "detection_delay_successful_replications": (
                detection_delay_ci["n"]
            ),

            "mean_detection_delay_simulation_time": (
                detection_time_ci["mean"]
            ),

            "std_detection_delay_simulation_time": (
                detection_time_ci["std"]
            ),

            "direction_accuracy": (
                direction_accuracy_ci["mean"]
            ),

            "direction_accuracy_std": (
                direction_accuracy_ci["std"]
            ),

            "direction_accuracy_ci95_lower": (
                direction_accuracy_ci["ci95_lower"]
            ),

            "direction_accuracy_ci95_upper": (
                direction_accuracy_ci["ci95_upper"]
            ),


            "total_false_alarms": total_false_alarms,


            "total_baseline_false_alarms": total_baseline_false_alarms,

            "total_repeated_alarms": total_repeated_alarms,

            "total_evaluation_alarms": (
                total_evaluation_alarms
            ),

            "total_correct_direction_alarms": (
                total_correct_direction_alarms
            ),

            "total_wrong_direction_alarms": (
                total_wrong_direction_alarms
            ),

            "mean_total_alarms": mean_total_alarms["mean"],
            "std_total_alarms": mean_total_alarms["std"],

            "mean_post_drift_residual": (
                mean_residual_ci["mean"]
            ),

            "std_mean_post_drift_residual": (
                mean_residual_ci["std"]
            ),

            "median_post_drift_residual": (
                median(median_residuals)
                if median_residuals
                else None
            ),

            "magnitude_estimation_replications": (
                len(magnitude_rows)
            ),

            "mean_estimated_drift_percent": (
                magnitude_ci["mean"]
            ),

            "std_estimated_drift_percent": (
                magnitude_ci["std"]
            ),

            "estimated_drift_ci95_lower": (
                magnitude_ci["ci95_lower"]
            ),

            "estimated_drift_ci95_upper": (
                magnitude_ci["ci95_upper"]
            ),

            "mean_absolute_magnitude_error_percent": (
                absolute_error_ci["mean"]
            ),

            "std_absolute_magnitude_error_percent": (
                absolute_error_ci["std"]
            ),

            "absolute_magnitude_error_ci95_lower": (
                absolute_error_ci["ci95_lower"]
            ),

            "absolute_magnitude_error_ci95_upper": (
                absolute_error_ci["ci95_upper"]
            ),

            "mean_signed_magnitude_error_percent": (
                signed_error_ci["mean"]
            ),

            "std_signed_magnitude_error_percent": (
                signed_error_ci["std"]
            ),

            "signed_magnitude_error_ci95_lower": (
                signed_error_ci["ci95_lower"]
            ),

            "signed_magnitude_error_ci95_upper": (
                signed_error_ci["ci95_upper"]
            ),
        }

        aggregated.append(aggregate)

    return aggregated
