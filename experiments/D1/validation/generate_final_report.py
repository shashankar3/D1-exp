

















from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from experiments.D1 import config


DEFAULT_VALIDATION_ROOT = Path(config.OUTPUT_DIR) / "validation"
DEFAULT_CALIBRATION_DIR = Path(config.OUTPUT_DIR) / "calibration"

REPORT_DIR_NAME = "report"
REPORT_FILENAME = "D1_validation_final_report.md"

SCENARIO_ORDER = [
    "POSITIVE_DRIFT_10",
    "POSITIVE_DRIFT_20",
    "POSITIVE_DRIFT_40",
    "NEGATIVE_DRIFT_10",
    "NEGATIVE_DRIFT_20",
    "NEGATIVE_DRIFT_40",
    "STABLE_BASELINE",
]

PLOT_FILES = [
    ("Detection index vs. drift magnitude", "validation_detection_index_vs_drift_magnitude.png"),
    ("Detection rate vs. drift magnitude", "validation_detection_rate_vs_drift_magnitude.png"),
    ("Detection-delay distributions and misses", "validation_detection_delay_distributions_and_misses.png"),
    ("Precision comparison", "validation_precision_comparison.png"),
    ("Stable-condition false-alarm comparison", "validation_stable_false_alarm_comparison.png"),
    ("Repeated-alarm comparison", "validation_repeated_alarm_comparison.png"),
    ("Stable CUSUM trace", "validation_cusum_trace_stable_baseline_rep_000.png"),
    ("Positive-drift CUSUM trace (+20%)", "validation_cusum_trace_positive_drift_20_rep_000.png"),
    ("Negative-drift CUSUM trace (-20%)", "validation_cusum_trace_negative_drift_20_rep_000.png"),
    ("Exploratory K/H calibration sensitivity", "validation_kh_calibration_sensitivity.png"),
]


def _read_csv(path: Path, required: set[str] | None = None) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"Required report input is missing: {path}")
    frame = pd.read_csv(path)
    if required:
        missing = required - set(frame.columns)
        if missing:
            raise ValueError(
                f"{path.name} is missing required columns: {sorted(missing)}"
            )
    return frame


def _fmt(value: Any, digits: int = 2) -> str:
    if value is None or pd.isna(value):
        return "—"
    return f"{float(value):.{digits}f}"


def _fmt_pct(value: Any, digits: int = 1) -> str:
    if value is None or pd.isna(value):
        return "—"
    return f"{100.0 * float(value):.{digits}f}%"


def _fmt_ci(mean: Any, lower: Any, upper: Any, digits: int = 2) -> str:
    if any(pd.isna(v) for v in (mean, lower, upper)):
        return _fmt(mean, digits)
    return (
        f"{float(mean):.{digits}f} "
        f"[{float(lower):.{digits}f}, {float(upper):.{digits}f}]"
    )


def _scenario_label(scenario_id: str) -> str:
    value = str(scenario_id).upper()
    if value.startswith("POSITIVE_DRIFT_"):
        return "+" + value.rsplit("_", 1)[-1] + "%"
    if value.startswith("NEGATIVE_DRIFT_"):
        return "−" + value.rsplit("_", 1)[-1] + "%"
    return "Stable"


def _candidate_sort_key(candidate_id: str) -> tuple[int, str]:
    value = str(candidate_id)
    if value.startswith("C1"):
        return (1, value)
    if value.startswith("C2"):
        return (2, value)
    if value.startswith("C3"):
        return (3, value)
    return (99, value)


def _markdown_table(headers: list[str], rows: list[list[Any]]) -> str:
    def clean(value: Any) -> str:
        text = str(value)
        return text.replace("|", r"\|").replace("\n", " ")

    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    lines.extend(
        "| " + " | ".join(clean(value) for value in row) + " |"
        for row in rows
    )
    return "\n".join(lines)


def _load_manifest(validation_root: Path) -> dict[str, Any]:
    candidates = [
        validation_root / "audit" / "validation_manifest.json",
        validation_root / "validation_manifest.json",
    ]
    for path in candidates:
        if path.exists():
            with path.open("r", encoding="utf-8") as handle:
                return json.load(handle)
    return {}


def _validate_consistency(
    classifications: pd.DataFrame,
    candidate_metrics: pd.DataFrame,
    scenario_metrics: pd.DataFrame,
    audit: pd.DataFrame,
) -> None:
    completed = audit[
        audit["status"].astype(str).str.upper().eq("COMPLETED")
    ]
    if len(completed) != 140:
        raise ValueError(
            f"Expected 140 completed replications in audit; found {len(completed)}."
        )

    if classifications.empty or candidate_metrics.empty or scenario_metrics.empty:
        raise ValueError("One or more generated analysis tables are empty.")

    expected_candidates = {"C1_K1_H4", "C2_K075_H5", "C3_K05_H7"}
    actual_candidates = set(candidate_metrics["candidate_id"].astype(str))
    if actual_candidates != expected_candidates:
        raise ValueError(
            "Candidate IDs differ from the locked D1 validation design. "
            f"Expected {sorted(expected_candidates)}, found {sorted(actual_candidates)}."
        )

    counts = classifications.groupby("candidate_id").size()
    if not (counts == 140).all():
        raise ValueError(
            "Each candidate should have 140 replication classifications; "
            f"found {counts.to_dict()}."
        )


def _build_candidate_table(candidate_metrics: pd.DataFrame) -> str:
    rows = []
    ordered = candidate_metrics.sort_values(
        "candidate_id",
        key=lambda series: series.map(
            lambda value: _candidate_sort_key(str(value))
        ),
    )

    for row in ordered.to_dict("records"):
        rows.append([
            row["candidate_id"],
            f"K={_fmt(row['K'], 2)}, H={_fmt(row['H'], 0)}",
            f"{int(row['TP'])}/{int(row['FP'])}/{int(row['TN'])}/{int(row['FN'])}",
            _fmt_ci(
                row["precision"],
                row["precision_ci95_lower"],
                row["precision_ci95_upper"],
                3,
            ),
            _fmt_pct(row["recall_detection_rate"]),
            _fmt_ci(
                row["stable_false_alarm_proportion"],
                row["stable_false_alarm_ci95_lower"],
                row["stable_false_alarm_ci95_upper"],
                3,
            ),
            _fmt_ci(
                row["mean_stable_false_alarms_per_100_observations"],
                row["stable_false_alarms_per_100_ci95_lower"],
                row["stable_false_alarms_per_100_ci95_upper"],
                2,
            ),
            str(int(row["total_repeated_alarms_after_first_correct"])),
        ])

    return _markdown_table(
        [
            "Candidate",
            "CUSUM settings",
            "TP / FP / TN / FN",
            "Precision (95% Wilson CI)",
            "Detection rate",
            "Stable false-alarm proportion (95% CI)",
            "Stable alarms / 100 observations (95% CI)",
            "Repeated alarms",
        ],
        rows,
    )


def _build_condition_table(scenario_metrics: pd.DataFrame) -> str:
    rows = []
    data = scenario_metrics.copy()
    data["candidate_order"] = data["candidate_id"].map(
        lambda value: _candidate_sort_key(str(value))[0]
    )
    data["scenario_order"] = data["scenario_id"].map(
        {scenario: index for index, scenario in enumerate(SCENARIO_ORDER)}
    )
    data = data.sort_values(["scenario_order", "candidate_order"])

    for row in data.to_dict("records"):
        if row["drift_direction"] == "STABLE":
            detection = "—"
            delay = "—"
            misses = "—"
        else:
            detection = (
                f"{_fmt_pct(row['detection_rate'])} "
                f"[{_fmt_pct(row['detection_rate_ci95_lower'])}, "
                f"{_fmt_pct(row['detection_rate_ci95_upper'])}]"
            )
            delay = _fmt_ci(
                row["mean_detection_index_successes_only"],
                row["detection_index_ci95_lower"],
                row["detection_index_ci95_upper"],
                2,
            )
            misses = str(int(row["misses"]))

        rows.append([
            row["candidate_id"],
            _scenario_label(row["scenario_id"]),
            str(int(row["replications"])),
            detection,
            delay,
            misses,
        ])

    return _markdown_table(
        [
            "Candidate",
            "Condition",
            "Replications",
            "Detection rate (95% Wilson CI)",
            "Mean evaluation index (95% Student-t CI)",
            "Misses",
        ],
        rows,
    )


def _build_repeated_alarm_table(candidate_metrics: pd.DataFrame) -> str:
    rows = []
    ordered = candidate_metrics.sort_values(
        "candidate_id",
        key=lambda series: series.map(
            lambda value: _candidate_sort_key(str(value))
        ),
    )
    for row in ordered.to_dict("records"):
        rows.append([
            row["candidate_id"],
            str(int(row["total_repeated_alarms_after_first_correct"])),
            _fmt_ci(
                row["mean_repeated_alarms_per_drift_replication"],
                row["repeated_alarms_ci95_lower"],
                row["repeated_alarms_ci95_upper"],
                2,
            ),
            str(int(row["total_wrong_direction_alarms"])),
        ])
    return _markdown_table(
        [
            "Candidate",
            "Total repeated alarms after first correct alarm",
            "Mean repeated alarms per drift replication (95% Student-t CI)",
            "Wrong-direction alarms",
        ],
        rows,
    )


def _build_calibration_section(calibration_dir: Path) -> str:
    drift_path = calibration_dir / "kh_drift_evaluation_exploratory.csv"
    replay_path = calibration_dir / "kh_replication_replay_metrics.csv"
    summary_path = calibration_dir / "calibration_summary.json"

    if not drift_path.exists() or not replay_path.exists():
        return (
            "Calibration sensitivity outputs were not found in the supplied "
            "calibration directory. The K/H sensitivity figure and detailed "
            "calibration summary are therefore unavailable in this report."
        )

    drift = _read_csv(
        drift_path,
        {"K", "H", "scenario_id", "detection_rate", "mean_delay_detected_only"},
    )
    replay = _read_csv(
        replay_path,
        {"K", "H", "scenario_id", "phase", "alarm_rate_per_100"},
    )

    combinations = drift[["K", "H"]].drop_duplicates()
    stable = replay[
        replay["scenario_id"].astype(str).eq("STABLE_BASELINE")
        & replay["phase"].astype(str).str.upper().eq("EVALUATION")
    ]
    stable_replications = (
        int(stable["replication_index"].nunique())
        if "replication_index" in stable.columns
        else 0
    )

    summary = {}
    if summary_path.exists():
        with summary_path.open("r", encoding="utf-8") as handle:
            summary = json.load(handle)

    selected = [
        ("C1", 1.00, 4.0),
        ("C2", 0.75, 5.0),
        ("C3", 0.50, 7.0),
    ]

    selected_table = _markdown_table(
        ["Validation candidate", "K", "H"],
        [[name, _fmt(k, 2), _fmt(h, 0)] for name, k, h in selected],
    )

    return "\n".join([
        f"- Candidate combinations evaluated in pilot replay: **{len(combinations)}**.",
        f"- Stable pilot replications represented in the replay data: **{stable_replications}**.",
        f"- Candidate selection basis: **{summary.get('selection_basis', 'PRE_DRIFT_BASELINE only')}**.",
        f"- Drift evaluation role: **{summary.get('evaluation_use', 'Exploratory comparison only')}**.",
        "- The K/H sensitivity figure is exploratory pilot evidence, not fresh independent validation.",
        "",
        "Selected settings carried into fresh validation:",
        "",
        selected_table,
    ])


def _build_plot_section(plot_dir: Path) -> str:
    lines = []
    for title, filename in PLOT_FILES:
        path = plot_dir / filename
        if path.exists():
            lines.append(f"### {title}\n\n![{title}](../plots/{filename})")
        else:
            lines.append(f"- **{title}:** not found (`{filename}`)")
    return "\n\n".join(lines)


def generate_report(
    validation_root: Path = DEFAULT_VALIDATION_ROOT,
    calibration_dir: Path = DEFAULT_CALIBRATION_DIR,
) -> Path:
    validation_root = Path(validation_root)
    calibration_dir = Path(calibration_dir)

    aggregated = validation_root / "aggregated"
    raw = validation_root / "raw"
    plot_dir = validation_root / "plots"

    classifications = _read_csv(
        aggregated / "validation_replication_classifications.csv",
        {
            "candidate_id", "scenario_id", "replication_index",
            "drift_fraction", "TP", "FP", "FN", "TN",
            "first_correct_alarm_index",
            "repeated_alarms_after_first_correct",
        },
    )
    scenario_metrics = _read_csv(
        aggregated / "validation_scenario_metrics.csv",
        {
            "candidate_id", "scenario_id", "drift_fraction",
            "drift_direction", "replications", "detection_rate",
            "detection_rate_ci95_lower", "detection_rate_ci95_upper",
            "mean_detection_index_successes_only",
            "detection_index_ci95_lower", "detection_index_ci95_upper",
            "misses",
        },
    )
    candidate_metrics = _read_csv(
        aggregated / "validation_candidate_metrics_with_ci.csv",
        {
            "candidate_id", "K", "H", "TP", "FP", "TN", "FN",
            "precision", "precision_ci95_lower", "precision_ci95_upper",
            "recall_detection_rate", "stable_false_alarm_proportion",
            "stable_false_alarm_ci95_lower", "stable_false_alarm_ci95_upper",
            "mean_stable_false_alarms_per_100_observations",
            "stable_false_alarms_per_100_ci95_lower",
            "stable_false_alarms_per_100_ci95_upper",
            "total_repeated_alarms_after_first_correct",
            "mean_repeated_alarms_per_drift_replication",
            "repeated_alarms_ci95_lower", "repeated_alarms_ci95_upper",
            "total_wrong_direction_alarms",
        },
    )
    audit = _read_csv(
        raw / "validation_replication_audit.csv",
        {"scenario_id", "replication_index", "status", "activation_time"},
    )
    residuals = _read_csv(
        raw / "validation_timing_residuals.csv",
        {"scenario_id", "replication_index", "phase", "residual_index", "timing_error"},
    )

    _validate_consistency(classifications, candidate_metrics, scenario_metrics, audit)

    manifest = _load_manifest(validation_root)
    completed = int(
        audit["status"].astype(str).str.upper().eq("COMPLETED").sum()
    )
    total_residuals = len(residuals)
    candidate_count = candidate_metrics["candidate_id"].nunique()
    condition_count = audit["scenario_id"].nunique()
    reps_per_scenario = (
        audit.groupby("scenario_id")["replication_index"].nunique()
    )

    candidate_table = _build_candidate_table(candidate_metrics)
    condition_table = _build_condition_table(scenario_metrics)
    repeated_table = _build_repeated_alarm_table(candidate_metrics)
    calibration_section = _build_calibration_section(calibration_dir)

    precision_values = candidate_metrics["precision"].dropna()
    stable_far_values = candidate_metrics["stable_false_alarm_proportion"].dropna()
    detection_rates = scenario_metrics[
        scenario_metrics["drift_direction"].astype(str).str.upper() != "STABLE"
    ]["detection_rate"].dropna()

    all_drift_detected = bool((detection_rates == 1.0).all()) if len(detection_rates) else False
    same_precision = (
        precision_values.nunique() == 1 if len(precision_values) else False
    )
    same_stable_far = (
        stable_far_values.nunique() == 1 if len(stable_far_values) else False
    )


    c3 = candidate_metrics[
        candidate_metrics["candidate_id"].astype(str).str.startswith("C3")
    ]
    c1 = candidate_metrics[
        candidate_metrics["candidate_id"].astype(str).str.startswith("C1")
    ]
    repeat_observation = ""
    if not c1.empty and not c3.empty:
        c1_repeats = int(c1.iloc[0]["total_repeated_alarms_after_first_correct"])
        c3_repeats = int(c3.iloc[0]["total_repeated_alarms_after_first_correct"])
        repeat_observation = (
            f"C3 produced {c3_repeats:,} repeated alarms after first correct "
            f"detection, compared with {c1_repeats:,} for C1, in these validation "
            "replications. This is a descriptive comparison, not a significance test."
        )

    precision_observation = (
        "All three candidates have the same replication-level precision in this "
        "dataset."
        if same_precision
        else "Replication-level precision differs between candidates."
    )
    false_alarm_observation = (
        "All three candidates have the same stable-replication false-alarm "
        "proportion in this dataset."
        if same_stable_far
        else "Stable-replication false-alarm proportions differ between candidates."
    )
    detection_observation = (
        "Every candidate detected all drift replications in all six drift "
        "conditions within the 100-residual evaluation window."
        if all_drift_detected
        else "At least one candidate/condition did not achieve a 100% detection rate "
        "within the evaluation window."
    )

    start = manifest.get("started_utc", "Not recorded")
    finish = manifest.get("completed_utc", "Not recorded")
    base_seed = manifest.get("validation_base_seed", "Not recorded")
    planned = manifest.get("planned_simulations", 140)
    failures = manifest.get("failed_or_incomplete_replications", planned - completed)

    report = f"""# D1 — Independent Validation Results

## 1. Executive summary

This report consolidates the existing D1 independent-validation outputs. It is
generated from the saved CSV results and calibration files; **it does not run
simulations or modify the detector**.

- Independent System A/System B replications completed: **{completed}** of **{planned}**.
- Failed or incomplete replications: **{failures}**.
- Experimental conditions: **{condition_count}** (one stable condition and six drift conditions).
- Replications per condition: **{', '.join(f'{name}: {count}' for name, count in reps_per_scenario.items())}**.
- Candidate settings compared offline: **{candidate_count}**.
- Eligible timing residual records: **{total_residuals:,}**.
- Validation base seed: **{base_seed}**.
- Validation execution interval (UTC): **{start} to {finish}**.

### Main observations

- {detection_observation}
- {precision_observation}
- {false_alarm_observation}
- {repeat_observation}

These findings describe the tested scenarios and parameter candidates only.
They do not establish that one candidate is universally optimal.

## 2. Experimental design and analysis basis

The validation dataset contains seven conditions: stable operation, positive
timing drift of 10%, 20%, and 40%, and negative timing drift of 10%, 20%, and
40%. Each condition contains 20 independent replications. Each replication
contains 100 pre-drift baseline residuals and 100 evaluation residuals.

The three candidate settings were replayed against the same saved validation
residual streams:

- C1: K = 1.00, H = 4
- C2: K = 0.75, H = 5
- C3: K = 0.50, H = 7

The simulation collection used the provisional C1 setting; the comparisons
between C1, C2, and C3 were performed offline on the saved residual streams.
The candidate comparisons therefore share the same underlying replications.

The monitored transition was `PROCESSING → IDLE`, and only eligible timing
residuals were included. The evaluation window contains 100 eligible residuals.

## 3. Statistical methods and metric definitions

- Means and standard deviations are calculated across independent replication-level
  observations using the sample standard deviation.
- Confidence intervals for means use two-sided 95% Student-t intervals.
- Confidence intervals for proportions use 95% Wilson score intervals.
- Detection delay is the first correct-direction alarm's **evaluation residual
  index**, calculated for successful detections only. Misses are reported
  separately and are not assigned an artificial delay.
- Detection rate is the proportion of drift replications with at least one
  correct-direction alarm within the evaluation window.
- Stable false-alarm proportion is the proportion of stable replications with
  at least one evaluation alarm.
- Stable false alarms per 100 observations are the mean number of evaluation
  alarms across stable replications, each containing 100 evaluation residuals.
- Repeated alarms are alarms occurring after the first correct-direction alarm
  within a drift replication. They are reported separately and do not increase
  the true-positive count.

### Replication-level precision classification

Each candidate/replication is one classification unit:

- **TP:** A drift replication has at least one correct-direction alarm.
- **FP:** A stable replication has one or more evaluation alarms, or a drift
  replication has wrong-direction alarms but no correct-direction alarm.
- **FN:** A drift replication has no correct-direction alarm.
- **TN:** A stable replication has no evaluation alarm.

Precision is TP / (TP + FP). If a drift replication contains both correct- and
wrong-direction alarms, it is classified as TP; wrong-direction alarms are
also reported separately. Repeated alarms are not counted as additional
classification units.

## 4. Candidate-level validation comparison

{candidate_table}

The precision confidence intervals are Wilson intervals. The false-alarm
proportion confidence intervals are also Wilson intervals. The intervals for
false alarms per 100 observations are Student-t intervals across the 20 stable
replications.

## 5. Detection performance by drift condition

{condition_table}

Detection-delay values are reported as evaluation residual indices, not elapsed
simulation time. The 95% confidence intervals for mean detection indices are
Student-t intervals across successful replications only. Detection-rate
intervals are Wilson intervals across all 20 replications in the condition.

## 6. Repeated and wrong-direction alarms

{repeated_table}

Repeated alarms are operationally relevant because the detector resets its
accumulators after each alarm and may alarm again during the same persistent
drift. They are therefore reported as alarm burden, not additional successful
detections.

## 7. Calibration and K/H sensitivity

{calibration_section}

The K/H sensitivity results originate from the earlier pilot calibration data.
The candidate ranking used pre-drift baseline observations; the drift-condition
replay was exploratory. This heatmap must not be interpreted as a fresh
independent validation of every K/H combination. Only the three selected
candidate settings were compared on the fresh validation residual streams.

## 8. Figures

{_build_plot_section(plot_dir)}

## 9. Interpretation

The validation results should be interpreted across detection performance,
false alarms, precision, and repeated-alarm burden together.

A high detection rate alone is insufficient to establish detector quality:
the stable-condition false-alarm behaviour and repeated alarms also matter.
Likewise, a lower mean detection index should be interpreted alongside the
false-alarm and repeated-alarm results.

The candidate-level results in Section 4 show whether the candidates differ
in the tested validation set. Where their measured precision or stable
false-alarm proportions are identical, those metrics do not distinguish
between them in this dataset. Differences in repeated-alarm counts and
condition-specific detection indices should be discussed without claiming
statistical superiority unless a suitable paired inferential analysis is
performed.

## 10. Scope and limitations

1. **Detection-index interpretation:** The recorded detection index begins at
   the start of the 100-residual evaluation window. It is not the exact number
   of residuals from the first drift-affected processing completion. Drift is
   applied to newly initiated processing episodes, so a completion observed
   shortly after activation may belong to an episode initiated before activation.
2. **No simulation-time delay:** Elapsed simulation-time detection delay was
   intentionally not analysed.
3. **Normal timing variability:** A separate experiment varying normal
   processing-time variability was not conducted.
4. **Monitoring scope:** Only the `PROCESSING → IDLE` transition was monitored.
   A comparison with aggregated monitoring across multiple transitions was
   not conducted.
5. **Precision definition:** Precision is replication-level and uses the
   classification rules in Section 3. It is not alarm-event-level precision.
6. **Repeated alarms:** Repeated alarms are reported separately and are not
   treated as independent true positives.
7. **K/H heatmap:** The 72-combination sensitivity analysis is exploratory
   pilot evidence based on three pilot replications per condition. It is not
   equivalent to fresh validation of all 72 settings.
8. **Candidate comparison:** All three candidates were evaluated on the same
   residual streams. Descriptive differences should not be presented as
   independent-sample differences.

## 11. Reproducibility and source outputs

This report is generated from the following existing outputs:

- `validation_replication_classifications.csv`
- `validation_scenario_metrics.csv`
- `validation_candidate_metrics_with_ci.csv`
- `validation_candidate_replication_metrics.csv`
- `validation_candidate_alarm_records.csv`
- `validation_timing_residuals.csv`
- `validation_replication_audit.csv`
- `validation_manifest.json`
- `kh_drift_evaluation_exploratory.csv`
- `kh_replication_replay_metrics.csv`

No simulation execution is performed by this report generator.
"""

    report_dir = validation_root / REPORT_DIR_NAME
    report_dir.mkdir(parents=True, exist_ok=True)
    output_path = report_dir / REPORT_FILENAME
    output_path.write_text(report, encoding="utf-8")

    print("D1 final validation report generated:")
    print(output_path)
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate the D1 final validation report from existing outputs."
    )
    parser.add_argument(
        "--validation-root",
        type=Path,
        default=DEFAULT_VALIDATION_ROOT,
    )
    parser.add_argument(
        "--calibration-dir",
        type=Path,
        default=DEFAULT_CALIBRATION_DIR,
    )
    args = parser.parse_args()

    generate_report(
        validation_root=args.validation_root,
        calibration_dir=args.calibration_dir,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
