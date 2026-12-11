












from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from experiments.D1 import config






def _json_safe(value: Any) -> Any:







    if value is None:
        return None

    if isinstance(value, Path):
        return str(value)

    if isinstance(value, dict):
        return {
            str(key): _json_safe(item)
            for key, item in value.items()
        }

    if isinstance(value, (list, tuple)):
        return [
            _json_safe(item)
            for item in value
        ]

    if isinstance(value, set):
        return [
            _json_safe(item)
            for item in sorted(value, key=str)
        ]

    if isinstance(value, np.ndarray):
        return _json_safe(value.tolist())

    if isinstance(value, np.generic):
        return _json_safe(value.item())

    if isinstance(value, float):
        if not math.isfinite(value):
            return None
        return value

    if isinstance(value, (str, int, bool)):
        return value

    if hasattr(value, "isoformat"):
        try:
            return value.isoformat()
        except Exception:
            pass

    if hasattr(value, "name"):
        return str(value.name)

    return str(value)


def _write_json(
    data: Any,
    filepath: Path,
) -> None:


    filepath.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with filepath.open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            _json_safe(data),
            file,
            indent=4,
            allow_nan=False,
        )


def _flatten_record(
    record: dict,
) -> dict:







    flattened = {}

    for key, value in record.items():
        if isinstance(value, (dict, list, tuple, set)):
            flattened[key] = json.dumps(
                _json_safe(value),
                allow_nan=False,
            )
        else:
            flattened[key] = _json_safe(value)

    return flattened


def _write_csv(
    rows: list[dict] | pd.DataFrame,
    filepath: Path,
) -> None:


    filepath.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    if isinstance(rows, pd.DataFrame):
        dataframe = rows.copy()
    else:
        dataframe = pd.DataFrame(
            [
                _flatten_record(row)
                if isinstance(row, dict)
                else {"value": _json_safe(row)}
                for row in rows
            ]
        )

    dataframe.to_csv(
        filepath,
        index=False,
    )


def _timestamp_utc() -> str:
    return datetime.now(
        timezone.utc
    ).isoformat()


def _get_scenario_id(
    replication: dict,
) -> str:
    scenario = replication.get("scenario") or {}

    return str(
        replication.get(
            "scenario_id",
            scenario.get("scenario_id", "UNKNOWN"),
        )
    )


def _get_replication_directory(
    replication: dict,
) -> Path:
    scenario_id = _get_scenario_id(replication)

    replication_index = int(
        replication.get("replication_index", 0)
    )

    return (
        config.RAW_DIR
        / scenario_id
        / f"replication_{replication_index:03d}"
    )






def save_replication_outputs(
    replication: dict,
    replication_metrics: dict,
) -> dict[str, str]:







    return {
        "status": "DEFERRED_TO_EXPERIMENT_LEVEL_EXPORT",
        "scenario_id": _get_scenario_id(replication),
        "replication_index": str(replication.get("replication_index", "")),
    }






def save_experiment_outputs(
    replications: list[dict],
    replication_metrics: list[dict],
    aggregated_metrics: list[dict],
    sensitivity_results: list[dict] | None = None,
) -> dict[str, str]:


    config.create_output_directories()

    raw_dir = Path(config.RAW_DIR)
    aggregated_dir = Path(config.AGGREGATED_DIR)
    audit_dir = Path(config.AUDIT_DIR)


    replication_metrics_path = aggregated_dir / "d1_replication_metrics.csv"
    aggregated_metrics_path = aggregated_dir / "d1_scenario_aggregated_metrics.csv"
    _write_csv(replication_metrics, replication_metrics_path)
    _write_csv(aggregated_metrics, aggregated_metrics_path)


    execution_rows = []
    target_transition = tuple(config.TARGET_TRANSITION)

    for replication in replications:
        event_audit = replication.get("event_audit") or {}
        monitoring_records = replication.get("target_monitoring_audit") or []





        excluded_target_records = [
            record
            for record in (replication.get("excluded_target_records") or [])
            if tuple(record.get("transition") or ()) == target_transition
            and record.get("exclusion_reason") == "JOB_NOT_DRIFT_AFFECTED"
        ]

        if not excluded_target_records:
            excluded_target_records = [
                record
                for record in monitoring_records
                if (
                    tuple(record.get("transition") or ()) == target_transition
                    and record.get("exclusion_reason") == "JOB_NOT_DRIFT_AFFECTED"
                    and not bool(record.get("cusum_applied", False))
                )
            ]

        training = replication.get("training") or {}
        phase_summaries = replication.get("phases") or []
        replication_wall_seconds = replication.get(
            "replication_wall_clock_seconds"
        )

        execution_rows.append({
            "scenario_id": _get_scenario_id(replication),
            "replication_index": replication.get("replication_index"),
            "status": replication.get("status"),
            "activation_time": replication.get("activation_time"),
            "evaluation_start_time": replication.get("evaluation_start_time"),
            "pre_drift_eligible_observations": len(replication.get("pre_drift_records", [])),
            "evaluation_eligible_observations": len(replication.get("post_drift_records", [])),
            "target_monitoring_record_count": len(monitoring_records),
            "target_cusum_history_count": len(replication.get("target_cusum_history", [])),
            "excluded_target_record_count": len(excluded_target_records),
            "affected_job_count": len(replication.get("affected_job_ids", [])),
            "training_wall_clock_seconds": training.get("wall_clock_seconds"),
            "replication_wall_clock_seconds": replication_wall_seconds,
            "phase_wall_clock_seconds": json.dumps(
                [
                    {
                        "phase": phase.get("phase"),
                        "wall_clock_seconds": phase.get("wall_clock_seconds"),
                        "simulation_time": phase.get("simulation_time"),
                    }
                    for phase in phase_summaries
                ],
                allow_nan=False,
            ),
            "event_audit_excluded_by_job_filter": event_audit.get(
                "cusum_observations_excluded_by_job_filter"
            ),
            "event_audit_cusum_observations_applied": event_audit.get(
                "cusum_observations_applied"
            ),
            "seed_map": replication.get("seed_map", {}),
            "event_audit": event_audit,
        })
    execution_path = aggregated_dir / "d1_replication_execution_audit.csv"
    _write_csv(execution_rows, execution_path)


    residual_rows = []
    for replication in replications:
        base = {
            "scenario_id": _get_scenario_id(replication),
            "replication_index": replication.get("replication_index"),
        }
        for phase, key in (
            ("PRE_DRIFT_BASELINE", "pre_drift_records"),
            ("EVALUATION", "post_drift_records"),
        ):
            for record in replication.get(key, []) or []:
                residual_rows.append({**base, "experiment_phase": phase, **record})
    residual_path = raw_dir / "d1_all_eligible_timing_residuals.csv"
    _write_csv(residual_rows, residual_path)


    cusum_rows = []
    for replication in replications:
        base = {
            "scenario_id": _get_scenario_id(replication),
            "replication_index": replication.get("replication_index"),
        }
        history = replication.get("target_cusum_applied_history")
        if history is None:
            history = [
                row for row in replication.get("target_cusum_history", [])
                if row.get("cusum_applied", False)
            ]
        for index, record in enumerate(history or [], start=1):
            cusum_rows.append({**base, "eligible_observation_index": index, **record})
    cusum_path = raw_dir / "d1_all_target_cusum_history.csv"
    _write_csv(cusum_rows, cusum_path)


    monitoring_rows = []
    for replication in replications:
        base = {
            "scenario_id": _get_scenario_id(replication),
            "replication_index": replication.get("replication_index"),
        }
        for record in replication.get("target_monitoring_audit", []) or []:
            monitoring_rows.append({**base, **record})
    monitoring_path = raw_dir / "d1_all_timing_monitoring_audit.csv"
    _write_csv(monitoring_rows, monitoring_path)





    excluded_rows = []
    target_transition = tuple(config.TARGET_TRANSITION)

    for replication in replications:
        base = {
            "scenario_id": _get_scenario_id(replication),
            "replication_index": replication.get("replication_index"),
        }

        candidates = [
            record
            for record in (replication.get("excluded_target_records") or [])
            if (
                tuple(record.get("transition") or ()) == target_transition
                and record.get("exclusion_reason") == "JOB_NOT_DRIFT_AFFECTED"
            )
        ]

        if not candidates:
            candidates = [
                record
                for record in (replication.get("target_monitoring_audit") or [])
                if (
                    tuple(record.get("transition") or ()) == target_transition
                    and record.get("exclusion_reason") == "JOB_NOT_DRIFT_AFFECTED"
                    and not bool(record.get("cusum_applied", False))
                )
            ]

        for record in candidates:
            excluded_rows.append({**base, **record})
    excluded_path = raw_dir / "d1_all_excluded_target_residuals.csv"
    _write_csv(excluded_rows, excluded_path)


    alarm_rows = []
    for replication in replications:
        base = {
            "scenario_id": _get_scenario_id(replication),
            "replication_index": replication.get("replication_index"),
        }
        alarms = replication.get("all_alarms")
        if alarms is None:
            alarms = [r for r in replication.get("target_cusum_history", []) if r.get("drift_detected")]
        for alarm in alarms or []:
            alarm_rows.append({**base, **alarm})
    alarm_path = raw_dir / "d1_all_alarm_records.csv"
    _write_csv(alarm_rows, alarm_path)


    duration_rows = []
    for replication in replications:
        base = {
            "scenario_id": _get_scenario_id(replication),
            "replication_index": replication.get("replication_index"),
        }
        for record in replication.get("processing_duration_ground_truth", []) or []:
            duration_rows.append({**base, **record})
    duration_path = raw_dir / "d1_all_processing_duration_ground_truth.csv"
    _write_csv(duration_rows, duration_path)



    replication_audit = []
    scenario_configurations = {}
    for replication in replications:
        scenario_id = _get_scenario_id(replication)
        scenario_configurations.setdefault(scenario_id, replication.get("scenario", {}))
        replication_audit.append({
            "scenario_id": scenario_id,
            "replication_index": replication.get("replication_index"),
            "status": replication.get("status"),
            "scenario": replication.get("scenario"),
            "seed_map": replication.get("seed_map"),
            "training": replication.get("training"),
            "phases": replication.get("phases"),
            "activation_time": replication.get("activation_time"),
            "evaluation_start_time": replication.get("evaluation_start_time"),
            "affected_job_ids": replication.get("affected_job_ids"),
            "first_affected_record": replication.get("first_affected_record"),
            "cusum_phase_reset": replication.get("cusum_phase_reset"),
            "cusum_job_filter_installed": replication.get("cusum_job_filter_installed"),
            "injector_status": replication.get("injector_status"),
            "detector_status": replication.get("detector_status"),
            "event_audit": replication.get("event_audit"),
            "ground_truth": replication.get("ground_truth"),
        })
    replication_audit_path = audit_dir / "d1_replication_audit.json"
    _write_json(replication_audit, replication_audit_path)

    scenario_configuration_path = audit_dir / "d1_executed_scenario_configurations.json"
    _write_json(scenario_configurations, scenario_configuration_path)




    planned_scenarios_path = audit_dir / "d1_scenario_configurations.csv"

    sensitivity_path = None
    if sensitivity_results is not None:
        sensitivity_path = aggregated_dir / "d1_cusum_sensitivity_results.csv"
        _write_csv(sensitivity_results, sensitivity_path)

    completed_count = sum(str(r.get("status", "")).upper() == "COMPLETED" for r in replications)
    incomplete_count = sum(str(r.get("status", "")).upper() != "COMPLETED" for r in replications)
    executed_scenarios = sorted({_get_scenario_id(r) for r in replications})
    expected_scenarios = int(getattr(config, "EXPECTED_SCENARIO_COUNT", 7))
    run_type = str(getattr(config, "CURRENT_RUN_TYPE", "MAIN EXPERIMENT"))
    actual_replications_per_scenario = int(
        getattr(config, "CURRENT_REPLICATIONS_PER_SCENARIO", getattr(config, "NUM_REPLICATIONS", 20))
    )
    expected_runs = int(
        getattr(config, "CURRENT_EXPECTED_RUNS", expected_scenarios * actual_replications_per_scenario)
    )

    manifest = {
        "experiment_name": config.EXPERIMENT_NAME,
        "experiment_version": config.EXPERIMENT_VERSION,
        "generated_at_utc": _timestamp_utc(),
        "design": {
            "expected_scenario_count": expected_scenarios,
            "executed_scenario_count": len(executed_scenarios),
            "run_type": run_type,
            "expected_runs_for_this_execution": expected_runs,
            "replications_per_scenario_for_this_execution": actual_replications_per_scenario,
            "training_time": config.TRAINING_TIME,
            "pre_drift_eligible_observations": config.PRE_DRIFT_ELIGIBLE_OBSERVATIONS,
            "evaluation_eligible_observations": config.POST_DRIFT_ELIGIBLE_OBSERVATIONS,
            "target_transition": config.TARGET_TRANSITION,
            "detection_delay_unit": "ELIGIBLE_RESIDUAL_OBSERVATIONS (one-based)",
        },
        "execution": {
            "executed_replications": len(replications),
            "completed_replications": completed_count,
            "incomplete_replications": incomplete_count,
            "expected_runs_for_this_execution": expected_runs,
            "execution_matches_expected_run_count": len(replications) == expected_runs,
        },
        "configuration": {
            "base_random_seed": config.BASE_RANDOM_SEED,
            "seed_offsets": getattr(config, "SEED_OFFSETS", None),
            "cusum_reference_value": config.CUSUM_REFERENCE_VALUE,
            "cusum_threshold": config.CUSUM_THRESHOLD,
            "drift_magnitudes": getattr(config, "DRIFT_MAGNITUDES", None),
            "drift_directions": getattr(config, "DRIFT_DIRECTIONS", None),
            "failure_probability": config.FAILURE_PROBABILITY,
            "gradual_drift_per_job": config.DRIFT_PER_JOB,
            "online_learning_enabled": getattr(config, "ENABLE_ONLINE_LEARNING", None),
            "sliding_window_enabled": getattr(config, "ENABLE_SLIDING_WINDOW", None),
            "adaptation_enabled": getattr(config, "ENABLE_ADAPTATION", None),
            "transition_drift_detector_enabled": getattr(config, "ENABLE_TRANSITION_DRIFT_DETECTOR", None),
            "timing_cusum_enabled": getattr(config, "ENABLE_TIMING_CUSUM", None),
        },
        "audit_totals": {
            "target_monitoring_records": sum(
                len(r.get("target_monitoring_audit") or [])
                for r in replications
            ),
            "target_cusum_history_records": sum(
                len(r.get("target_cusum_history") or [])
                for r in replications
            ),
            "excluded_target_transition_records": len(excluded_rows),
            "eligible_timing_residual_records": len(residual_rows),
            "alarm_records": len(alarm_rows),
            "processing_duration_ground_truth_records": len(duration_rows),
        },
        "scenario_ids": executed_scenarios,
        "output_files": {
            "replication_metrics": str(replication_metrics_path),
            "scenario_aggregated_metrics": str(aggregated_metrics_path),
            "execution_audit": str(execution_path),
            "eligible_timing_residuals": str(residual_path),
            "target_cusum_history": str(cusum_path),
            "full_monitoring_audit": str(monitoring_path),
            "excluded_target_residuals": str(excluded_path),
            "alarm_records": str(alarm_path),
            "processing_duration_ground_truth": str(duration_path),
            "replication_audit": str(replication_audit_path),
            "scenario_configurations": str(scenario_configuration_path),
            "sensitivity_results": str(sensitivity_path) if sensitivity_path else None,
        },
    }
    manifest_path = audit_dir / "d1_run_manifest.json"
    _write_json(manifest, manifest_path)

    output_paths = {
        "replication_metrics": str(replication_metrics_path),
        "aggregated_metrics": str(aggregated_metrics_path),
        "execution_audit": str(execution_path),
        "eligible_timing_residuals": str(residual_path),
        "target_cusum_history": str(cusum_path),
        "full_monitoring_audit": str(monitoring_path),
        "excluded_target_residuals": str(excluded_path),
        "alarm_records": str(alarm_path),
        "processing_duration_ground_truth": str(duration_path),
        "replication_audit": str(replication_audit_path),
        "scenario_configurations": str(scenario_configuration_path),
        "run_manifest": str(manifest_path),
    }
    if sensitivity_path is not None:
        output_paths["sensitivity_results"] = str(sensitivity_path)
    return output_paths






def save_scenario_configuration(scenarios: list) -> str:


    config.create_output_directories()
    rows = [scenario.to_dict() for scenario in scenarios]
    filepath = Path(config.AUDIT_DIR) / "d1_scenario_configurations.csv"
    _write_csv(rows, filepath)
    return str(filepath)
