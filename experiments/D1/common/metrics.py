









from __future__ import annotations

import argparse
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd
from scipy.stats import t as student_t


PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_VALIDATION_ROOT = (
    PROJECT_ROOT / "experiments" / "D1" / "results" / "validation"
)

REPLICATION_FILE = "validation_candidate_replication_metrics.csv"
ALARM_FILE = "validation_candidate_alarm_records.csv"
AUDIT_FILE = "validation_replication_audit.csv"


def _numeric(values: Iterable[object]) -> pd.Series:
    return pd.to_numeric(
        pd.Series(values),
        errors="coerce",
    ).dropna()


def mean_ci(
    values: Iterable[object],
    confidence: float = 0.95,
) -> dict[str, float | int]:


    series = _numeric(values)
    n = int(series.size)

    if n == 0:
        return {
            "n": 0,
            "mean": np.nan,
            "sd": np.nan,
            "ci95_lower": np.nan,
            "ci95_upper": np.nan,
        }

    mean = float(series.mean())

    if n == 1:
        return {
            "n": 1,
            "mean": mean,
            "sd": np.nan,
            "ci95_lower": np.nan,
            "ci95_upper": np.nan,
        }

    sd = float(series.std(ddof=1))

    margin = float(
        student_t.ppf(
            (1 + confidence) / 2,
            n - 1,
        )
        * sd
        / np.sqrt(n)
    )

    return {
        "n": n,
        "mean": mean,
        "sd": sd,
        "ci95_lower": mean - margin,
        "ci95_upper": mean + margin,
    }


def proportion_ci(
    successes: int,
    total: int,
    confidence: float = 0.95,
) -> dict[str, float | int]:


    successes = int(successes)
    total = int(total)

    if total <= 0:
        return {
            "successes": successes,
            "total": total,
            "proportion": np.nan,
            "ci95_lower": np.nan,
            "ci95_upper": np.nan,
        }

    from scipy.stats import norm

    p = successes / total
    z = float(norm.ppf((1 + confidence) / 2))

    denom = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denom

    half = (
        z
        * np.sqrt(
            (p * (1 - p) / total)
            + (z * z / (4 * total * total))
        )
        / denom
    )

    return {
        "successes": successes,
        "total": total,
        "proportion": p,
        "ci95_lower": max(0.0, float(centre - half)),
        "ci95_upper": min(1.0, float(centre + half)),
    }


def _expected_direction(
    drift_fraction: float,
) -> str | None:

    if drift_fraction > 0:
        return "POSITIVE"

    if drift_fraction < 0:
        return "NEGATIVE"

    return None


def _load_inputs(
    validation_root: Path,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:

    raw = validation_root / "raw"

    paths = {
        "replication": raw / REPLICATION_FILE,
        "alarms": raw / ALARM_FILE,
        "audit": raw / AUDIT_FILE,
    }

    missing = [
        str(path)
        for path in paths.values()
        if not path.exists()
    ]

    if missing:
        raise FileNotFoundError(
            "Missing required validation input(s):\n"
            + "\n".join(missing)
        )

    replication = pd.read_csv(paths["replication"])
    alarms = pd.read_csv(paths["alarms"])
    audit = pd.read_csv(paths["audit"])

    required_rep = {
        "candidate_id",
        "scenario_id",
        "replication_index",
        "drift_fraction",
        "status",
        "evaluation_alarm_count",
        "detection_delay_residuals",
    }

    required_alarm = {
        "candidate_id",
        "scenario_id",
        "replication_index",
        "phase",
        "residual_index",
        "alarm_direction",
    }

    if not required_rep.issubset(replication.columns):
        raise ValueError(
            "Replication metrics missing columns: "
            f"{sorted(required_rep - set(replication.columns))}"
        )

    if not required_alarm.issubset(alarms.columns):
        raise ValueError(
            "Alarm records missing columns: "
            f"{sorted(required_alarm - set(alarms.columns))}"
        )

    return replication, alarms, audit


def build_replication_classifications(
    replication: pd.DataFrame,
    alarms: pd.DataFrame,
) -> pd.DataFrame:





















    data = replication.copy()

    data["drift_fraction"] = (
        pd.to_numeric(data["drift_fraction"], errors="coerce")
        .fillna(0.0)
    )

    data["evaluation_alarm_count"] = (
        pd.to_numeric(
            data["evaluation_alarm_count"],
            errors="coerce",
        )
        .fillna(0)
        .astype(int)
    )

    data["detection_delay_residuals"] = pd.to_numeric(
        data["detection_delay_residuals"],
        errors="coerce",
    )

    eval_alarms = alarms[
        alarms["phase"].astype(str).str.upper().eq("EVALUATION")
    ].copy()

    eval_alarms["residual_index"] = pd.to_numeric(
        eval_alarms["residual_index"],
        errors="coerce",
    )

    alarm_groups = {
        key: group.sort_values("residual_index")
        for key, group in eval_alarms.groupby(
            [
                "candidate_id",
                "scenario_id",
                "replication_index",
            ],
            dropna=False,
        )
    }

    rows = []

    for record in data.to_dict("records"):

        key = (
            record["candidate_id"],
            record["scenario_id"],
            record["replication_index"],
        )

        group = alarm_groups.get(
            key,
            eval_alarms.iloc[0:0],
        )

        directions = [
            str(value).strip().upper()
            for value in group["alarm_direction"].dropna()
        ]

        drift = float(record["drift_fraction"])
        expected = _expected_direction(drift)

        correct = [
            direction
            for direction in directions
            if expected is not None and direction == expected
        ]

        wrong = [
            direction
            for direction in directions
            if expected is not None and direction != expected
        ]

        stable = expected is None

        stable_alarm_count = (
            len(directions)
            if stable
            else 0
        )

        tp = int(bool(correct)) if not stable else 0

        fp = int(
            stable_alarm_count > 0
            or (bool(wrong) and not bool(correct))
        )

        fn = int(not stable and not bool(correct))
        tn = int(stable and stable_alarm_count == 0)

        first_correct_index = None
        repeated_after_first_correct = 0

        if correct:

            first_correct_index = int(
                group[
                    group["alarm_direction"]
                    .astype(str)
                    .str.upper()
                    .eq(expected)
                ]["residual_index"].iloc[0]
            )


            repeated_after_first_correct = int(
                (
                    group["residual_index"]
                    > first_correct_index
                ).sum()
            )

        rows.append({
            **record,

            "expected_alarm_direction": expected or "NONE",

            "evaluation_alarm_count_from_records": len(directions),

            "correct_direction_alarm_count": len(correct),

            "wrong_direction_alarm_count_from_records": len(wrong),

            "first_correct_alarm_index": first_correct_index,

            "stable_replication": stable,

            "TP": tp,
            "FP": fp,
            "FN": fn,
            "TN": tn,

            "repeated_alarms_after_first_correct": (
                repeated_after_first_correct
            ),

            "evaluation_alarm_count_stable": (
                stable_alarm_count
                if stable
                else np.nan
            ),

            "wrong_direction_only": bool(
                not stable and wrong and not correct
            ),
        })

    result = pd.DataFrame(rows)

    if not result.empty:


        mismatch = result[
            result["evaluation_alarm_count"].astype(int)
            != result["evaluation_alarm_count_from_records"].astype(int)
        ]

        if not mismatch.empty:

            sample = mismatch[
                [
                    "candidate_id",
                    "scenario_id",
                    "replication_index",
                    "evaluation_alarm_count",
                    "evaluation_alarm_count_from_records",
                ]
            ].head(10)

            raise ValueError(
                "Alarm-count mismatch between replication metrics "
                "and alarm records:\n"
                + sample.to_string(index=False)
            )

    return result


def _scenario_metrics(
    classified: pd.DataFrame,
) -> pd.DataFrame:

    rows = []

    for (candidate, scenario), group in classified.groupby(
        ["candidate_id", "scenario_id"],
        sort=True,
    ):

        drift = float(
            pd.to_numeric(
                group["drift_fraction"],
                errors="coerce",
            ).iloc[0]
        )

        is_stable = drift == 0.0
        n = len(group)

        detected = int(group["TP"].sum())

        detection = (
            proportion_ci(detected, n)
            if not is_stable
            else proportion_ci(0, 0)
        )

        false_alarm_reps = (
            int(group["FP"].sum())
            if is_stable
            else 0
        )

        false_alarm = (
            proportion_ci(false_alarm_reps, n)
            if is_stable
            else proportion_ci(0, 0)
        )

        delays = mean_ci(
            group.loc[
                group["TP"].eq(1),
                "first_correct_alarm_index",
            ]
        )

        eval_alarms = mean_ci(
            group["evaluation_alarm_count"]
        )

        repeated = mean_ci(
            group["repeated_alarms_after_first_correct"]
        )

        rows.append({

            "candidate_id": candidate,
            "scenario_id": scenario,

            "drift_fraction": drift,
            "drift_magnitude_percent": abs(drift) * 100.0,
            "drift_direction": _expected_direction(drift) or "STABLE",

            "replications": n,

            "detections": (
                detected
                if not is_stable
                else np.nan
            ),

            "detection_rate": detection["proportion"],
            "detection_rate_ci95_lower": detection["ci95_lower"],
            "detection_rate_ci95_upper": detection["ci95_upper"],

            "misses": (
                int(group["FN"].sum())
                if not is_stable
                else np.nan
            ),

            "mean_detection_index_successes_only": delays["mean"],
            "sd_detection_index_successes_only": delays["sd"],
            "detection_index_ci95_lower": delays["ci95_lower"],
            "detection_index_ci95_upper": delays["ci95_upper"],
            "detection_delay_n_successes": delays["n"],

            "stable_false_alarm_replications": (
                false_alarm_reps
                if is_stable
                else np.nan
            ),

            "stable_false_alarm_proportion": false_alarm["proportion"],
            "stable_false_alarm_ci95_lower": false_alarm["ci95_lower"],
            "stable_false_alarm_ci95_upper": false_alarm["ci95_upper"],

            "mean_evaluation_alarms_per_replication": eval_alarms["mean"],
            "sd_evaluation_alarms_per_replication": eval_alarms["sd"],
            "evaluation_alarms_ci95_lower": eval_alarms["ci95_lower"],
            "evaluation_alarms_ci95_upper": eval_alarms["ci95_upper"],

            "mean_repeated_alarms_after_first_correct": repeated["mean"],
            "sd_repeated_alarms_after_first_correct": repeated["sd"],
            "repeated_alarms_ci95_lower": repeated["ci95_lower"],
            "repeated_alarms_ci95_upper": repeated["ci95_upper"],

            "wrong_direction_only_replications": int(
                group["wrong_direction_only"].sum()
            ),
        })

    return pd.DataFrame(rows)


def _candidate_metrics(
    classified: pd.DataFrame,
) -> pd.DataFrame:

    rows = []

    for candidate, group in classified.groupby(
        "candidate_id",
        sort=True,
    ):

        stable = group[group["stable_replication"]]
        drift = group[~group["stable_replication"]]

        tp, fp, fn, tn = (
            int(group[column].sum())
            for column in ("TP", "FP", "FN", "TN")
        )

        precision = proportion_ci(tp, tp + fp)
        recall = proportion_ci(tp, tp + fn)

        stable_far = proportion_ci(
            int(stable["FP"].sum()),
            len(stable),
        )

        delays = mean_ci(
            drift.loc[
                drift["TP"].eq(1),
                "first_correct_alarm_index",
            ]
        )

        stable_alarm_counts = mean_ci(
            stable["evaluation_alarm_count"]
        )

        drift_alarm_counts = mean_ci(
            drift["evaluation_alarm_count"]
        )

        repeated = mean_ci(
            drift["repeated_alarms_after_first_correct"]
        )

        rows.append({

            "candidate_id": candidate,

            "K": float(group["K"].iloc[0]),
            "H": float(group["H"].iloc[0]),

            "replications_total": len(group),
            "stable_replications": len(stable),
            "drift_replications": len(drift),

            "TP": tp,
            "FP": fp,
            "TN": tn,
            "FN": fn,

            "precision": precision["proportion"],
            "precision_ci95_lower": precision["ci95_lower"],
            "precision_ci95_upper": precision["ci95_upper"],

            "recall_detection_rate": recall["proportion"],
            "recall_ci95_lower": recall["ci95_lower"],
            "recall_ci95_upper": recall["ci95_upper"],

            "stable_false_alarm_proportion": stable_far["proportion"],
            "stable_false_alarm_ci95_lower": stable_far["ci95_lower"],
            "stable_false_alarm_ci95_upper": stable_far["ci95_upper"],
            "stable_false_alarm_count": int(stable["FP"].sum()),

            "mean_detection_index_successes_only": delays["mean"],
            "sd_detection_index_successes_only": delays["sd"],
            "detection_index_ci95_lower": delays["ci95_lower"],
            "detection_index_ci95_upper": delays["ci95_upper"],
            "detection_delay_n_successes": delays["n"],




            "mean_stable_false_alarms_per_100_observations": (
                stable_alarm_counts["mean"]
            ),

            "sd_stable_false_alarms_per_100_observations": (
                stable_alarm_counts["sd"]
            ),

            "stable_false_alarms_per_100_ci95_lower": (
                stable_alarm_counts["ci95_lower"]
            ),

            "stable_false_alarms_per_100_ci95_upper": (
                stable_alarm_counts["ci95_upper"]
            ),

            "mean_drift_alarms_per_replication": drift_alarm_counts["mean"],
            "sd_drift_alarms_per_replication": drift_alarm_counts["sd"],
            "drift_alarms_ci95_lower": drift_alarm_counts["ci95_lower"],
            "drift_alarms_ci95_upper": drift_alarm_counts["ci95_upper"],

            "total_repeated_alarms_after_first_correct": int(
                drift["repeated_alarms_after_first_correct"].sum()
            ),

            "mean_repeated_alarms_per_drift_replication": repeated["mean"],
            "sd_repeated_alarms_per_drift_replication": repeated["sd"],
            "repeated_alarms_ci95_lower": repeated["ci95_lower"],
            "repeated_alarms_ci95_upper": repeated["ci95_upper"],

            "wrong_direction_only_replications": int(
                drift["wrong_direction_only"].sum()
            ),

            "total_wrong_direction_alarms": int(
                drift["wrong_direction_alarm_count_from_records"].sum()
            ),
        })

    return pd.DataFrame(rows)


def analyze_validation(
    validation_root: Path = DEFAULT_VALIDATION_ROOT,
) -> dict[str, Path]:


    validation_root = Path(validation_root)

    replication, alarms, audit = _load_inputs(validation_root)

    completed_audit = audit[
        audit["status"].astype(str).str.upper().eq("COMPLETED")
    ]

    if len(completed_audit) != 140:
        raise ValueError(
            "Expected 140 completed validation replications; "
            f"found {len(completed_audit)}."
        )

    classified = build_replication_classifications(
        replication,
        alarms,
    )

    if not classified["status"].astype(str).str.upper().eq("COMPLETED").all():
        raise ValueError(
            "At least one candidate replication is incomplete; "
            "inspect validation outputs before reporting."
        )

    scenario = _scenario_metrics(classified)
    candidate = _candidate_metrics(classified)

    output_dir = validation_root / "aggregated"
    output_dir.mkdir(parents=True, exist_ok=True)

    outputs = {
        "replication_classifications": (
            output_dir / "validation_replication_classifications.csv"
        ),
        "scenario_metrics": (
            output_dir / "validation_scenario_metrics.csv"
        ),
        "candidate_metrics": (
            output_dir / "validation_candidate_metrics_with_ci.csv"
        ),
    }

    classified.to_csv(
        outputs["replication_classifications"],
        index=False,
    )

    scenario.to_csv(
        outputs["scenario_metrics"],
        index=False,
    )

    candidate.to_csv(
        outputs["candidate_metrics"],
        index=False,
    )

    print("D1 validation post-processing completed.")
    print(f"Completed independent replications: {len(completed_audit)}")
    print(f"Candidate settings analysed: {classified['candidate_id'].nunique()}")

    print("\nOutputs:")

    for name, path in outputs.items():
        print(f"  {name}: {path}")

    print("\nCandidate-level classification and performance:")

    display_columns = [
        "candidate_id",
        "TP",
        "FP",
        "TN",
        "FN",
        "precision",
        "precision_ci95_lower",
        "precision_ci95_upper",
        "recall_detection_rate",
        "stable_false_alarm_proportion",
    ]

    print(
        candidate[display_columns].to_string(index=False)
    )

    return outputs


def main() -> int:

    parser = argparse.ArgumentParser(
        description=(
            "Analyse existing D1 validation outputs; "
            "no simulations are run."
        )
    )

    parser.add_argument(
        "--validation-root",
        type=Path,
        default=DEFAULT_VALIDATION_ROOT,
    )

    args = parser.parse_args()

    analyze_validation(args.validation_root)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
