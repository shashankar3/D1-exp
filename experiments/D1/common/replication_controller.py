


























from __future__ import annotations

from typing import Any
from time import perf_counter

from experiments.D1 import config

from experiments.D1.common.system_builder import (
    build_replication_system,
    get_replication_ground_truth,
)

from experiments.D1.common.timing_monitoring_mode import (
    start_timing_monitoring_validation,
)






def _normalise_transition(
    value: Any,
) -> tuple[str, str] | None:


    if value is None:
        return None

    if isinstance(value, (tuple, list)) and len(value) == 2:
        return str(value[0]), str(value[1])

    return None


def _get_target_history(
    system,
    applied_only: bool = False,
) -> list[dict]:






    receiver = system.digital_twin.event_receiver

    method_name = (
        "get_cusum_applied_history"
        if applied_only
        else "get_timing_monitoring_history"
    )
    method = getattr(receiver, method_name, None)
    if not callable(method):
        raise RuntimeError(
            f"EventReceiver does not expose {method_name}()."
        )

    history = method()
    target = tuple(config.TARGET_TRANSITION)

    return [
        record
        for record in history
        if (
            _normalise_transition(record.get("transition")) == target
            and bool(record.get("drift_eligible", False))
            and (
                not applied_only
                or bool(record.get("cusum_applied", False))
            )
        )
    ]


def _get_injector_job_ids(system) -> set[Any]:


    return {
        record["job_id"]
        for record in system.drift_injector.get_affected_records()
        if record.get("job_id") is not None
    }


def _get_affected_target_records(system) -> list[dict]:





    affected_job_ids = _get_injector_job_ids(system)

    if not affected_job_ids:
        return []

    return [
        record
        for record in _get_target_history(system)
        if record.get("job_id") in affected_job_ids
    ]


def _get_evaluation_target_records(
    system,
    baseline_record_count: int,
    has_drift: bool,
) -> list[dict]:











    if has_drift:


        applied_history = _get_target_history(
            system, applied_only=True
        )
        return applied_history[baseline_record_count:]

    history = _get_target_history(system)

    return history[baseline_record_count:]





def _get_excluded_target_history(system) -> list[dict]:

    receiver = system.digital_twin.event_receiver
    method = getattr(receiver, "get_cusum_excluded_history", None)
    if not callable(method):
        raise RuntimeError(
            "EventReceiver does not expose get_cusum_excluded_history(); "
            "cannot produce a complete excluded-residual audit."
        )
    target = tuple(config.TARGET_TRANSITION)
    return [
        record for record in method()
        if _normalise_transition(record.get("transition")) == target
    ]




def _run_until(
    system,
    condition,
    phase_name: str,
) -> dict[str, Any]:





    env = system.env
    receiver = system.digital_twin.event_receiver

    phase_started = perf_counter()
    condition_check_wall_seconds = 0.0
    simulation_step_wall_seconds = 0.0
    condition_check_count = 0
    simulation_step_count = 0

    starting_event_count = int(
        getattr(receiver, "received_events", 0)
    )

    check_started = perf_counter()
    condition_met = bool(condition())
    condition_check_wall_seconds += perf_counter() - check_started
    condition_check_count += 1

    while not condition_met:

        if env.now >= config.MAX_SIMULATION_TIME:
            break

        if env.peek() == float("inf"):
            break

        current_event_count = int(
            getattr(receiver, "received_events", 0)
        )

        processed_events = (
            current_event_count - starting_event_count
        )

        if processed_events >= config.MAX_PROCESSED_EVENTS:
            break

        step_started = perf_counter()
        env.step()
        simulation_step_wall_seconds += perf_counter() - step_started
        simulation_step_count += 1

        check_started = perf_counter()
        condition_met = bool(condition())
        condition_check_wall_seconds += perf_counter() - check_started
        condition_check_count += 1

    final_event_count = int(
        getattr(receiver, "received_events", 0)
    )

    processed_events = (
        final_event_count - starting_event_count
    )

    return {
        "phase": phase_name,
        "simulation_time": float(env.now),
        "wall_clock_seconds": perf_counter() - phase_started,
        "condition_check_wall_seconds": condition_check_wall_seconds,
        "simulation_step_wall_seconds": simulation_step_wall_seconds,
        "condition_check_count": condition_check_count,
        "simulation_step_count": simulation_step_count,
        "condition_met": condition_met,
        "processed_events": processed_events,
        "event_limit_reached": (
            processed_events >= config.MAX_PROCESSED_EVENTS
        ),
        "simulation_time_limit_reached": (
            env.now >= config.MAX_SIMULATION_TIME
        ),
        "event_queue_exhausted": (
            env.peek() == float("inf")
        ),
    }






def _get_target_detector(system):


    manager = system.digital_twin.adaptation_manager

    target = tuple(config.TARGET_TRANSITION)

    detector = getattr(
        manager,
        "drift_detectors",
        {},
    ).get(target)

    if detector is None:
        raise RuntimeError(
            f"No CUSUM detector is configured for {target}."
        )

    return detector


def _get_detector_status(system) -> dict[str, Any]:


    detector = _get_target_detector(system)

    return {
        "reference_value": getattr(
            detector,
            "reference_value",
            None,
        ),
        "threshold": getattr(
            detector,
            "threshold",
            None,
        ),
        "positive_cusum": getattr(
            detector,
            "positive_cusum",
            None,
        ),
        "negative_cusum": getattr(
            detector,
            "negative_cusum",
            None,
        ),
        "observed_errors": getattr(
            detector,
            "observed_errors",
            None,
        ),
        "detected_drifts": getattr(
            detector,
            "detected_drifts",
            None,
        ),
    }


def _reset_target_cusum_at_phase_boundary(system) -> dict:








    detector = _get_target_detector(system)

    reference_value = float(
        detector.reference_value
    )

    threshold = float(
        detector.threshold
    )

    if not hasattr(detector, "reset"):
        raise RuntimeError(
            "The target CUSUM detector does not expose reset()."
        )

    detector.reset()


    detector.reference_value = reference_value
    detector.threshold = threshold

    return {
        "reset": True,
        "reference_value": reference_value,
        "threshold": threshold,
        "positive_cusum_after_reset": getattr(
            detector,
            "positive_cusum",
            None,
        ),
        "negative_cusum_after_reset": getattr(
            detector,
            "negative_cusum",
            None,
        ),
    }


def _get_event_audit(system) -> dict[str, Any]:


    receiver = system.digital_twin.event_receiver

    if hasattr(receiver, "get_event_audit_summary"):
        return receiver.get_event_audit_summary()

    return {
        "received_events": getattr(
            receiver,
            "received_events",
            None,
        ),
        "state_transition_events": getattr(
            receiver,
            "state_transition_events",
            None,
        ),
        "actual_state_transitions": getattr(
            receiver,
            "actual_state_transitions",
            None,
        ),
        "correct_state_predictions": getattr(
            receiver,
            "correct_state_predictions",
            None,
        ),
        "incorrect_state_predictions": getattr(
            receiver,
            "incorrect_state_predictions",
            None,
        ),
        "drift_eligible_predictions": getattr(
            receiver,
            "drift_eligible_predictions",
            None,
        ),
    }


def _extract_alarm_records(
    records: list[dict],
) -> list[dict]:


    return [
        record
        for record in records
        if bool(
            record.get("drift_detected", False)
        )
    ]






def run_replication(
    scenario,
    scenario_index: int,
    replication_index: int,
    base_seed: int | None = None,
) -> dict[str, Any]:

















    replication_started = perf_counter()
    has_drift = bool(scenario.has_drift)





    system = build_replication_system(
        scenario=scenario,
        scenario_index=scenario_index,
        replication_index=replication_index,
        base_seed=base_seed,
    )

    env = system.env
    digital_twin = system.digital_twin

    phase_summaries: list[dict] = []





    training_started = perf_counter()
    digital_twin.start_training()

    env.run(
        until=config.TRAINING_TIME
    )
    training_wall_seconds = perf_counter() - training_started

    training_summary = {
        "phase": "TRAINING",
        "simulation_time": float(env.now),
        "training_time": config.TRAINING_TIME,
        "wall_clock_seconds": training_wall_seconds,
        "observed_events": int(
            getattr(
                digital_twin.event_receiver,
                "received_events",
                0,
            )
        ),
    }

    phase_summaries.append(training_summary)





    start_timing_monitoring_validation(
        digital_twin=digital_twin,
        reference_value=config.CUSUM_REFERENCE_VALUE,
        threshold=config.CUSUM_THRESHOLD,
        target_transition=config.TARGET_TRANSITION,
    )





    pre_drift_summary = _run_until(
        system=system,
        condition=lambda: (
            len(_get_target_history(system))
            >= config.PRE_DRIFT_ELIGIBLE_OBSERVATIONS
        ),
        phase_name="PRE_EVALUATION_STABLE_BASELINE",
    )

    complete_history_at_boundary = _get_target_history(
        system
    )

    pre_drift_target_records = (
        complete_history_at_boundary[
            :config.PRE_DRIFT_ELIGIBLE_OBSERVATIONS
        ]
    )

    phase_summaries.append(pre_drift_summary)

    pre_drift_complete = (
        len(pre_drift_target_records)
        >= config.PRE_DRIFT_ELIGIBLE_OBSERVATIONS
    )

    if not pre_drift_complete:

        complete_history = _get_target_history(system)

        all_alarms = _extract_alarm_records(
            complete_history
        )

        return {
            "status": "INCOMPLETE_PRE_DRIFT",
            "replication_wall_clock_seconds": perf_counter() - replication_started,

            "scenario": scenario.to_dict(),
            "scenario_id": scenario.scenario_id,
            "replication_index": replication_index,

            "seed_map": system.seed_map,

            "training": training_summary,
            "phases": phase_summaries,

            "activation_time": None,
            "evaluation_start_time": None,

            "pre_drift_observations": len(
                pre_drift_target_records
            ),
            "post_drift_observations": 0,

            "pre_drift_records": pre_drift_target_records,
            "post_drift_records": [],

            "first_affected_record": None,
            "affected_job_ids": [],

            "target_cusum_history": complete_history,
            "target_cusum_applied_history": _get_target_history(
                system, applied_only=True
            ),
            "excluded_target_records": _get_excluded_target_history(
                system
            ),
            "target_monitoring_audit": (
                digital_twin.event_receiver.get_timing_monitoring_history()
            ),

            "all_alarms": all_alarms,
            "post_drift_alarms": [],
            "alarms": all_alarms,

            "detected": False,

            "first_post_drift_alarm": None,
            "detection_delay_observations": None,
            "detection_delay_simulation_time": None,

            "cusum_phase_reset": None,

            "injector_status": (
                system.drift_injector.get_status()
            ),

            "detector_status": _get_detector_status(system),

            "event_audit": _get_event_audit(system),

            "ground_truth": get_replication_ground_truth(system),

            "processing_duration_ground_truth": (
                system.drift_injector.get_records()
            ),
        }







    cusum_phase_reset = (
        _reset_target_cusum_at_phase_boundary(system)
        if config.RESET_CUSUM_AT_EVALUATION_START
        else {
            "reset": False,
            "reference_value": config.CUSUM_REFERENCE_VALUE,
            "threshold": config.CUSUM_THRESHOLD,
        }
    )

    evaluation_start_time = float(env.now)





    activation_time = None

    if has_drift:

        activation_time = float(env.now)

        system.drift_injector.activate(
            timestamp=activation_time
        )





        receiver = digital_twin.event_receiver
        set_filter = getattr(
            receiver,
            "set_timing_cusum_job_filter",
            None,
        )
        if not callable(set_filter):
            raise RuntimeError(
                "Current EventReceiver does not expose "
                "set_timing_cusum_job_filter()."
            )
        set_filter(
            lambda job_id: job_id in _get_injector_job_ids(system)
        )









    baseline_record_count = len(
        pre_drift_target_records
    )

    post_drift_summary = _run_until(
        system=system,
        condition=lambda: (
            len(
                _get_evaluation_target_records(
                    system=system,
                    baseline_record_count=baseline_record_count,
                    has_drift=has_drift,
                )
            )
            >= config.POST_DRIFT_ELIGIBLE_OBSERVATIONS
        ),
        phase_name=(
            "POST_DRIFT_EVALUATION"
            if has_drift
            else "STABLE_EVALUATION"
        ),
    )

    evaluation_records_all = (
        _get_evaluation_target_records(
            system=system,
            baseline_record_count=baseline_record_count,
            has_drift=has_drift,
        )
    )




    post_drift_target_records = (
        evaluation_records_all[
            :config.POST_DRIFT_ELIGIBLE_OBSERVATIONS
        ]
    )

    phase_summaries.append(post_drift_summary)





    complete_target_history = _get_target_history(
        system
    )

    affected_job_ids = _get_injector_job_ids(
        system
    )

    all_alarms = _extract_alarm_records(
        complete_target_history
    )

    evaluation_alarms = _extract_alarm_records(
        post_drift_target_records
    )

    first_affected_record = (
        post_drift_target_records[0]
        if has_drift and post_drift_target_records
        else None
    )


    expected_direction = scenario.drift_direction

    first_correct_alarm = None

    if has_drift:

        for record in evaluation_alarms:

            alarm_direction = str(
                record.get("drift_direction", "")
            ).upper()

            if alarm_direction == expected_direction:
                first_correct_alarm = record
                break



    detection_delay_observations = None
    detection_delay_simulation_time = None

    if first_correct_alarm is not None:

        detection_delay_observations = next(
            (
                index + 1
                for index, record in enumerate(
                    post_drift_target_records
                )
                if record is first_correct_alarm
            ),
            None,
        )

        if detection_delay_observations is not None:

            detection_delay_simulation_time = (
                float(first_correct_alarm["timestamp"])
                - float(post_drift_target_records[0]["timestamp"])
            )





    evaluation_complete = (
        len(post_drift_target_records)
        >= config.POST_DRIFT_ELIGIBLE_OBSERVATIONS
    )

    status = (
        "COMPLETED"
        if evaluation_complete
        else "INCOMPLETE_POST_DRIFT"
    )

    return {
        "status": status,
        "replication_wall_clock_seconds": perf_counter() - replication_started,

        "scenario": scenario.to_dict(),
        "scenario_id": scenario.scenario_id,
        "replication_index": replication_index,

        "seed_map": system.seed_map,

        "training": training_summary,
        "phases": phase_summaries,

        "activation_time": activation_time,
        "evaluation_start_time": evaluation_start_time,

        "pre_drift_observations": len(
            pre_drift_target_records
        ),

        "post_drift_observations": len(
            post_drift_target_records
        ),

        "pre_drift_records": pre_drift_target_records,
        "post_drift_records": post_drift_target_records,

        "target_cusum_history": complete_target_history,

        "target_cusum_applied_history": _get_target_history(
            system, applied_only=True
        ),
        "excluded_target_records": _get_excluded_target_history(
            system
        ),
        "target_monitoring_audit": (
            digital_twin.event_receiver.get_timing_monitoring_history()
        ),

        "affected_job_ids": sorted(
            affected_job_ids,
            key=str,
        ),

        "first_affected_record": first_affected_record,

        "all_alarms": all_alarms,


        "post_drift_alarms": evaluation_alarms,


        "alarms": all_alarms,

        "detected": first_correct_alarm is not None,

        "first_post_drift_alarm": first_correct_alarm,

        "detection_delay_observations": (
            detection_delay_observations
        ),

        "detection_delay_simulation_time": (
            detection_delay_simulation_time
        ),

        "cusum_phase_reset": cusum_phase_reset,
        "cusum_job_filter_installed": bool(has_drift),

        "injector_status": (
            system.drift_injector.get_status()
        ),

        "detector_status": _get_detector_status(system),

        "event_audit": _get_event_audit(system),

        "ground_truth": get_replication_ground_truth(system),

        "processing_duration_ground_truth": (
            system.drift_injector.get_records()
        ),
    }
