














from __future__ import annotations

import csv
import json
import logging
import math
import statistics
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


CANDIDATES = (
    {"candidate_id": "C1_K1_H4", "K": 1.00, "H": 4.0},
    {"candidate_id": "C2_K075_H5", "K": 0.75, "H": 5.0},
    {"candidate_id": "C3_K05_H7", "K": 0.50, "H": 7.0},
)

VALIDATION_BASE_SEED = 20261208
REPLICATIONS_PER_SCENARIO = 20
EXPECTED_SCENARIOS = 7
EXPECTED_RUNS = REPLICATIONS_PER_SCENARIO * EXPECTED_SCENARIOS

OUTPUT_ROOT = Path(__file__).resolve().parents[1] / "results" / "validation"
RAW_DIR = OUTPUT_ROOT / "raw"
AGG_DIR = OUTPUT_ROOT / "aggregated"
AUDIT_DIR = OUTPUT_ROOT / "audit"


def log(message: str = "") -> None:
    print(message, flush=True)


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return

    fields: list[str] = []
    seen = set()
    for row in rows:
        for key in row:
            if key not in seen:
                seen.add(key)
                fields.append(key)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def cusum_replay(residuals: list[float], k: float, h: float) -> list[dict]:

    positive = 0.0
    negative = 0.0
    out = []
    for index, error in enumerate(residuals, start=1):
        before_pos, before_neg = positive, negative
        positive = max(0.0, positive + error - k)
        negative = min(0.0, negative + error + k)
        direction = None
        crossing_pos = positive
        crossing_neg = negative
        if positive >= h:
            direction = "POSITIVE"
            positive = 0.0
            negative = 0.0
        elif negative <= -h:
            direction = "NEGATIVE"
            positive = 0.0
            negative = 0.0
        out.append({
            "residual_index": index,
            "timing_error": error,
            "positive_cusum_before": before_pos,
            "negative_cusum_before": before_neg,
            "positive_cusum_crossing": crossing_pos,
            "negative_cusum_crossing": crossing_neg,
            "alarm_direction": direction,
            "positive_cusum_after": positive,
            "negative_cusum_after": negative,
        })
    return out


def safe_float(value: Any) -> float | None:
    try:
        x = float(value)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def main() -> int:
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    AGG_DIR.mkdir(parents=True, exist_ok=True)
    AUDIT_DIR.mkdir(parents=True, exist_ok=True)

    output_txt = OUTPUT_ROOT / "output.txt"
    original_stdout, original_stderr = sys.stdout, sys.stderr
    with output_txt.open("w", encoding="utf-8") as log_file:
        sys.stdout = log_file
        sys.stderr = log_file
        try:
            return _execute_validation()
        except BaseException:
            log("VALIDATION FAILED")
            log(traceback.format_exc())
            raise
        finally:
            sys.stdout = original_stdout
            sys.stderr = original_stderr


def _execute_validation() -> int:
    from experiments.D1 import config
    from experiments.D1.common.scenario_generator import generate_scenarios
    from experiments.D1.common.replication_controller import run_replication

    started = datetime.now(timezone.utc)
    log("=" * 76)
    log("D1 — FRESH INDEPENDENT K/H VALIDATION")
    log(f"Started UTC: {started.isoformat()}")
    log(f"Validation base seed: {VALIDATION_BASE_SEED}")
    log(f"Replications per scenario: {REPLICATIONS_PER_SCENARIO}")
    log(f"Planned simulations: {EXPECTED_RUNS}")
    log("Candidate replay settings:")
    for c in CANDIDATES:
        log(f"  {c['candidate_id']}: K={c['K']}, H={c['H']}")
    log("Simulation collection uses one fixed provisional detector setting;")
    log("all three candidate settings are applied offline to identical residuals.")



    config.CUSUM_REFERENCE_VALUE = CANDIDATES[0]["K"]
    config.CUSUM_THRESHOLD = CANDIDATES[0]["H"]
    config.BASE_RANDOM_SEED = VALIDATION_BASE_SEED

    scenarios = generate_scenarios()
    if len(scenarios) != EXPECTED_SCENARIOS:
        raise RuntimeError(f"Expected {EXPECTED_SCENARIOS} scenarios, got {len(scenarios)}")

    rep_rows: list[dict] = []
    residual_rows: list[dict] = []
    failed_rows: list[dict] = []
    replications = []

    overall = 0
    for scenario_index, scenario in enumerate(scenarios):
        log()
        log(f"SCENARIO {scenario_index + 1}/{len(scenarios)}: {scenario.scenario_id}")
        for rep_index in range(REPLICATIONS_PER_SCENARIO):
            overall += 1
            log(f"Run {overall}/{EXPECTED_RUNS}: {scenario.scenario_id}, replication {rep_index}")
            try:
                result = run_replication(
                    scenario=scenario,
                    scenario_index=scenario_index,
                    replication_index=rep_index,
                    base_seed=VALIDATION_BASE_SEED,
                )
                replications.append(result)
                status = str(result.get("status", "UNKNOWN")).upper()
                pre = result.get("pre_drift_records", []) or []
                ev = result.get("post_drift_records", []) or []
                rep_rows.append({
                    "scenario_id": scenario.scenario_id,
                    "scenario_index": scenario_index,
                    "replication_index": rep_index,
                    "status": status,
                    "drift_fraction": scenario.drift_fraction,
                    "seed_map": json.dumps(result.get("seed_map", {}), sort_keys=True),
                    "pre_drift_observations": len(pre),
                    "evaluation_observations": len(ev),
                    "activation_time": result.get("activation_time"),
                    "evaluation_start_time": result.get("evaluation_start_time"),
                    "runtime_seconds": result.get("replication_wall_clock_seconds"),
                })
                for phase, records in (("PRE_DRIFT_BASELINE", pre), ("EVALUATION", ev)):
                    for idx, record in enumerate(records, start=1):
                        error = safe_float(record.get("timing_error"))
                        if error is None:
                            continue
                        residual_rows.append({
                            "scenario_id": scenario.scenario_id,
                            "scenario_index": scenario_index,
                            "replication_index": rep_index,
                            "drift_fraction": scenario.drift_fraction,
                            "phase": phase,
                            "residual_index": idx,
                            "timestamp": record.get("timestamp"),
                            "job_id": record.get("job_id"),
                            "timing_error": error,
                            "predicted_time": record.get("predicted_time"),
                            "actual_time": record.get("actual_time"),
                            "transition": str(record.get("transition")),
                            "drift_eligible": record.get("drift_eligible"),
                            "seed_map": json.dumps(result.get("seed_map", {}), sort_keys=True),
                        })
                if status != "COMPLETED" or len(pre) != 100 or len(ev) != 100:
                    failed_rows.append({
                        "scenario_id": scenario.scenario_id,
                        "replication_index": rep_index,
                        "status": status,
                        "pre_count": len(pre),
                        "evaluation_count": len(ev),
                        "reason": "Incomplete replication or residual window",
                    })
            except Exception as exc:
                failed_rows.append({
                    "scenario_id": scenario.scenario_id,
                    "replication_index": rep_index,
                    "status": "FAILED",
                    "reason": f"{type(exc).__name__}: {exc}",
                    "traceback": traceback.format_exc(),
                })
                log(f"FAILED: {type(exc).__name__}: {exc}")
                log(traceback.format_exc())


    from pathlib import Path
    write_csv(RAW_DIR / "validation_replication_audit.csv", rep_rows)
    write_csv(RAW_DIR / "validation_timing_residuals.csv", residual_rows)
    write_csv(AUDIT_DIR / "validation_failed_replications.csv", failed_rows)


    grouped: dict[tuple[str, int, str], list[dict]] = {}
    for row in residual_rows:
        key = (row["scenario_id"], int(row["replication_index"]), row["phase"])
        grouped.setdefault(key, []).append(row)
    for values in grouped.values():
        values.sort(key=lambda r: int(r["residual_index"]))

    replay_rows: list[dict] = []
    alarm_rows: list[dict] = []
    for candidate in CANDIDATES:
        k, h = float(candidate["K"]), float(candidate["H"])
        for scenario in scenarios:
            for rep_index in range(REPLICATIONS_PER_SCENARIO):
                baseline = grouped.get((scenario.scenario_id, rep_index, "PRE_DRIFT_BASELINE"), [])
                evaluation = grouped.get((scenario.scenario_id, rep_index, "EVALUATION"), [])
                base_errors = [float(r["timing_error"]) for r in baseline]
                eval_errors = [float(r["timing_error"]) for r in evaluation]
                base_trace = cusum_replay(base_errors, k, h)
                eval_trace = cusum_replay(eval_errors, k, h)

                base_alarms = [a for a in base_trace if a["alarm_direction"]]
                eval_alarms = [a for a in eval_trace if a["alarm_direction"]]
                expected = scenario.drift_direction
                correct = [a for a in eval_alarms if a["alarm_direction"] == expected] if scenario.has_drift else []
                wrong = [a for a in eval_alarms if a["alarm_direction"] != expected] if scenario.has_drift else []
                first_correct = correct[0] if correct else None
                delay = first_correct["residual_index"] if first_correct else None

                replay_rows.append({
                    "candidate_id": candidate["candidate_id"],
                    "K": k,
                    "H": h,
                    "scenario_id": scenario.scenario_id,
                    "replication_index": rep_index,
                    "drift_fraction": scenario.drift_fraction,
                    "status": "COMPLETED" if len(base_errors) == 100 and len(eval_errors) == 100 else "INCOMPLETE",
                    "baseline_residuals": len(base_errors),
                    "evaluation_residuals": len(eval_errors),
                    "baseline_alarm_count": len(base_alarms),
                    "evaluation_alarm_count": len(eval_alarms),
                    "detected_correct_direction": bool(first_correct),
                    "detection_delay_residuals": delay,
                    "missed": bool(scenario.has_drift and not first_correct),
                    "wrong_direction_alarm_count": len(wrong),
                    "stable_false_alarm": bool(not scenario.has_drift and len(eval_alarms) > 0),
                    "stable_evaluation_alarm_count": len(eval_alarms) if not scenario.has_drift else None,
                    "baseline_alarm_count_for_phase": len(base_alarms),
                })

                for phase, trace, source_records in (
                    ("PRE_DRIFT_BASELINE", base_trace, baseline),
                    ("EVALUATION", eval_trace, evaluation),
                ):
                    for alarm in trace:
                        if alarm["alarm_direction"]:
                            source = source_records[alarm["residual_index"] - 1]
                            alarm_rows.append({
                                "candidate_id": candidate["candidate_id"],
                                "K": k,
                                "H": h,
                                "scenario_id": scenario.scenario_id,
                                "replication_index": rep_index,
                                "phase": phase,
                                **alarm,
                                "timestamp": source.get("timestamp"),
                                "drift_fraction": scenario.drift_fraction,
                            })

    write_csv(RAW_DIR / "validation_candidate_replication_metrics.csv", replay_rows)
    write_csv(RAW_DIR / "validation_candidate_alarm_records.csv", alarm_rows)


    summary_rows = []
    for candidate in CANDIDATES:
        cid = candidate["candidate_id"]
        rows = [r for r in replay_rows if r["candidate_id"] == cid and r["status"] == "COMPLETED"]
        stable = [r for r in rows if r["scenario_id"] == config.STABLE_SCENARIO_ID]
        drift = [r for r in rows if float(r["drift_fraction"]) != 0.0]
        successful = [r for r in drift if r["detected_correct_direction"]]
        delays = [float(r["detection_delay_residuals"]) for r in successful]
        summary_rows.append({
            "candidate_id": cid,
            "K": candidate["K"],
            "H": candidate["H"],
            "completed_replications": len(rows),
            "stable_replications": len(stable),
            "stable_false_alarm_replications": sum(bool(r["stable_false_alarm"]) for r in stable),
            "stable_false_alarm_proportion": (
                sum(bool(r["stable_false_alarm"]) for r in stable) / len(stable) if stable else None
            ),
            "stable_mean_evaluation_alarms_per_100": (
                statistics.mean(float(r["stable_evaluation_alarm_count"]) for r in stable) if stable else None
            ),
            "baseline_alarms_across_all_replications": sum(int(r["baseline_alarm_count"]) for r in rows),
            "drift_replications": len(drift),
            "correct_direction_detections": len(successful),
            "drift_detection_rate": len(successful) / len(drift) if drift else None,
            "missed_drift_replications": sum(bool(r["missed"]) for r in drift),
            "mean_detection_delay_successes_only": statistics.mean(delays) if delays else None,
            "median_detection_delay_successes_only": statistics.median(delays) if delays else None,
            "wrong_direction_alarm_count": sum(int(r["wrong_direction_alarm_count"]) for r in drift),
            "repeated_evaluation_alarms_across_drift_reps": sum(max(0, int(r["evaluation_alarm_count"]) - 1) for r in drift),
        })
    write_csv(AGG_DIR / "validation_candidate_summary.csv", summary_rows)

    manifest = {
        "experiment": "D1 independent K/H validation",
        "started_utc": started.isoformat(),
        "completed_utc": datetime.now(timezone.utc).isoformat(),
        "validation_base_seed": VALIDATION_BASE_SEED,
        "planned_simulations": EXPECTED_RUNS,
        "replications_per_scenario": REPLICATIONS_PER_SCENARIO,
        "scenario_count": len(scenarios),
        "candidate_settings": list(CANDIDATES),
        "simulation_detector_setting": {
            "K": config.CUSUM_REFERENCE_VALUE,
            "H": config.CUSUM_THRESHOLD,
            "note": "Provisional only during collection; candidate comparison uses offline replay."
        },
        "completed_replications": sum(r["status"] == "COMPLETED" for r in rep_rows),
        "failed_or_incomplete_replications": len(failed_rows),
        "residual_rows": len(residual_rows),
        "selection_note": "Candidates were selected using the earlier pilot. This fresh dataset is independent validation data.",
    }
    (AUDIT_DIR / "validation_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    log()
    log("=" * 76)
    log("VALIDATION SUMMARY")
    log(f"Planned simulations: {EXPECTED_RUNS}")
    log(f"Completed simulations: {sum(r['status'] == 'COMPLETED' for r in rep_rows)}")
    log(f"Failed/incomplete: {len(failed_rows)}")
    log(f"Eligible residual rows: {len(residual_rows)}")
    log()
    for row in summary_rows:
        log(
            f"{row['candidate_id']} (K={row['K']}, H={row['H']}): "
            f"stable FAR={row['stable_false_alarm_proportion']}, "
            f"drift detection={row['drift_detection_rate']}, "
            f"mean delay={row['mean_detection_delay_successes_only']}, "
            f"wrong-direction alarms={row['wrong_direction_alarm_count']}"
        )
    log(f"Outputs: {OUTPUT_ROOT}")
    log("No main D1 result files were modified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
