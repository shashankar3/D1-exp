






from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

K_VALUES = (0.25, 0.50, 0.75, 1.00, 1.25, 1.50, 1.75, 2.00)
H_VALUES = (3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 10.0, 12.0, 15.0)
BASELINE = "PRE_DRIFT_BASELINE"
EVALUATION = "EVALUATION"
STABLE = "STABLE_BASELINE"


def replay(errors: np.ndarray, k: float, h: float) -> list[dict]:

    cp = 0.0
    cn = 0.0
    alarms = []
    for index, value in enumerate(errors, start=1):
        error = float(value)
        cp = max(0.0, cp + error - k)
        cn = min(0.0, cn + error + k)
        direction = None
        crossing_positive = cp
        crossing_negative = cn
        if cp >= h:
            direction = "POSITIVE"
        elif cn <= -h:
            direction = "NEGATIVE"
        if direction:
            alarms.append({
                "residual_index": index,
                "direction": direction,
                "crossing_positive": crossing_positive,
                "crossing_negative": crossing_negative,
                "timing_error": error,
            })
            cp = 0.0
            cn = 0.0
    return alarms


def ordered_group(group: pd.DataFrame) -> pd.DataFrame:


    sort_cols = [c for c in ("prediction_number", "timestamp") if c in group.columns]
    return group.sort_values(sort_cols, kind="stable") if sort_cols else group


def load_input(path: Path) -> pd.DataFrame:
    if not path.is_file():
        raise FileNotFoundError(f"Residual input CSV not found: {path}")
    df = pd.read_csv(path)
    required = {"scenario_id", "replication_index", "experiment_phase", "timing_error"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Residual CSV is missing required columns: {sorted(missing)}")
    df = df.copy()
    df["timing_error"] = pd.to_numeric(df["timing_error"], errors="coerce")
    df = df.dropna(subset=["timing_error"])
    df = df[df["experiment_phase"].isin([BASELINE, EVALUATION])]
    return df


def build_replications(df: pd.DataFrame):
    groups = {}
    for (scenario, rep, phase), group in df.groupby(
        ["scenario_id", "replication_index", "experiment_phase"], sort=True
    ):
        group = ordered_group(group)
        groups[(str(scenario), int(rep), str(phase))] = group
    return groups


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input", type=Path,
        default=Path(__file__).resolve().parents[1] / "results" / "pilot" / "raw" / "d1_all_eligible_timing_residuals.csv",
        help="Path to d1_all_eligible_timing_residuals.csv",
    )
    parser.add_argument(
        "--output", type=Path,
        default=Path(__file__).resolve().parents[1] / "results" / "calibration",
        help="Separate calibration output directory",
    )
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "plots").mkdir(exist_ok=True)

    df = load_input(args.input)
    groups = build_replications(df)
    if not groups:
        raise ValueError("No eligible baseline/evaluation residual groups found.")



    replay_alarm_rows = []
    for (scenario, rep, phase), group in groups.items():
        errors = group["timing_error"].to_numpy(dtype=float)
        for alarm in replay(errors, 0.5, 5.0):
            row = {
                "scenario_id": scenario,
                "replication_index": rep,
                "experiment_phase": phase,
                **alarm,
            }
            replay_alarm_rows.append(row)
    replay_df = pd.DataFrame(replay_alarm_rows)

    alarm_path = args.input.parent / "d1_all_alarm_records.csv"
    validation = {"recorded_alarm_file_found": alarm_path.is_file()}
    if alarm_path.is_file():
        recorded = pd.read_csv(alarm_path)

        keys = ["scenario_id", "replication_index", "timestamp"]
        if all(c in recorded.columns and c in df.columns for c in keys):
            phase_map = df[keys + ["experiment_phase"]].drop_duplicates(keys)
            recorded = recorded.merge(phase_map, on=keys, how="left", validate="many_to_one")
            replay_key_counts = replay_df.groupby(
                ["scenario_id", "replication_index", "experiment_phase"]
            ).size() if not replay_df.empty else pd.Series(dtype=int)
            recorded_key_counts = recorded.groupby(
                ["scenario_id", "replication_index", "experiment_phase"]
            ).size()
            all_keys = set(replay_key_counts.index) | set(recorded_key_counts.index)
            count_mismatches = []
            for key in sorted(all_keys):
                x = int(replay_key_counts.get(key, 0))
                y = int(recorded_key_counts.get(key, 0))
                if x != y:
                    count_mismatches.append({"key": list(key), "replayed": x, "recorded": y})
            validation.update({
                "recorded_alarm_count": int(len(recorded)),
                "replayed_alarm_count": int(len(replay_df)),
                "count_mismatches": count_mismatches,
                "counts_match": len(count_mismatches) == 0 and len(recorded) == len(replay_df),
            })
        else:
            validation["error"] = "Required timestamp join fields unavailable."
    else:
        validation["error"] = "Recorded alarm CSV not found beside residual CSV."

    (args.output / "replay_validation.json").write_text(json.dumps(validation, indent=2))
    replay_df.to_csv(args.output / "original_setting_replayed_alarms.csv", index=False)
    if not validation.get("counts_match", False):
        raise RuntimeError(
            "K=0.5, H=5.0 replay did not exactly reproduce recorded alarm counts. "
            "Inspect replay_validation.json before proceeding; candidate grid was not run."
        )


    vectors = {
        key: group["timing_error"].to_numpy(dtype=float)
        for key, group in groups.items()
    }
    baseline_keys = [key for key in vectors if key[2] == BASELINE]
    stable_baseline_keys = [key for key in baseline_keys if key[0] == STABLE]
    evaluation_keys = [key for key in vectors if key[2] == EVALUATION]

    rep_rows = []
    grid_rows = []
    for k in K_VALUES:
        for h in H_VALUES:
            baseline_alarm_counts = []
            stable_alarm_counts = []
            for key in baseline_keys:
                alarms = replay(vectors[key], k, h)
                count = len(alarms)
                baseline_alarm_counts.append(count)
                if key[0] == STABLE:
                    stable_alarm_counts.append(count)
                rep_rows.append({
                    "K": k, "H": h, "scenario_id": key[0],
                    "replication_index": key[1], "phase": BASELINE,
                    "n_residuals": len(vectors[key]), "alarm_count": count,
                    "alarm_rate_per_100": count / max(len(vectors[key]), 1) * 100,
                })

            stable_rep_alarm_proportion = (
                sum(count > 0 for count in stable_alarm_counts) / len(stable_alarm_counts)
                if stable_alarm_counts else math.nan
            )
            stable_mean_per_100 = (
                np.mean([count / max(len(vectors[key]), 1) * 100
                         for key, count in zip(stable_baseline_keys, stable_alarm_counts)])
                if stable_alarm_counts else math.nan
            )
            grid_rows.append({
                "K": k, "H": h,
                "baseline_replications": len(baseline_keys),
                "baseline_total_alarms": int(sum(baseline_alarm_counts)),
                "baseline_mean_alarms_per_100": float(np.mean(baseline_alarm_counts))
                    if baseline_alarm_counts else math.nan,
                "stable_replications": len(stable_alarm_counts),
                "stable_false_alarm_proportion": stable_rep_alarm_proportion,
                "stable_mean_false_alarms_per_100": float(stable_mean_per_100),
            })


            for key in evaluation_keys:
                alarms = replay(vectors[key], k, h)
                expected = "POSITIVE" if key[0].startswith("POSITIVE") else (
                    "NEGATIVE" if key[0].startswith("NEGATIVE") else None
                )
                correct = [a for a in alarms if expected and a["direction"] == expected]
                first_correct = correct[0]["residual_index"] if correct else None
                rep_rows.append({
                    "K": k, "H": h, "scenario_id": key[0],
                    "replication_index": key[1], "phase": EVALUATION,
                    "n_residuals": len(vectors[key]), "alarm_count": len(alarms),
                    "alarm_rate_per_100": len(alarms) / max(len(vectors[key]), 1) * 100,
                    "expected_direction": expected,
                    "correct_direction_alarm_count": len(correct),
                    "wrong_direction_alarm_count": len(alarms) - len(correct),
                    "first_correct_alarm_index": first_correct,
                    "detected_within_window": first_correct is not None,
                })

    grid = pd.DataFrame(grid_rows)
    reps = pd.DataFrame(rep_rows)
    grid.to_csv(args.output / "kh_baseline_screening.csv", index=False)
    reps.to_csv(args.output / "kh_replication_replay_metrics.csv", index=False)


    ranked = grid.sort_values(
        ["stable_false_alarm_proportion", "stable_mean_false_alarms_per_100",
         "baseline_mean_alarms_per_100", "H", "K"],
        ascending=[True, True, True, False, False],
        kind="stable",
    ).reset_index(drop=True)
    ranked.insert(0, "baseline_screen_rank", np.arange(1, len(ranked) + 1))
    ranked.to_csv(args.output / "kh_baseline_screening_ranked.csv", index=False)


    eval_reps = reps[reps["phase"] == EVALUATION].copy()
    eval_summary = eval_reps.groupby(["K", "H", "scenario_id"], dropna=False).agg(
        replications=("replication_index", "nunique"),
        detection_rate=("detected_within_window", "mean"),
        mean_delay_detected_only=("first_correct_alarm_index", "mean"),
        median_delay_detected_only=("first_correct_alarm_index", "median"),
        mean_total_alarms=("alarm_count", "mean"),
        mean_wrong_direction_alarms=("wrong_direction_alarm_count", "mean"),
    ).reset_index()
    eval_summary.to_csv(args.output / "kh_drift_evaluation_exploratory.csv", index=False)


    pivot = grid.pivot(index="H", columns="K", values="stable_false_alarm_proportion")
    fig, ax = plt.subplots(figsize=(10, 7))
    im = ax.imshow(pivot.values, aspect="auto", origin="lower", vmin=0, vmax=1)
    ax.set_xticks(range(len(pivot.columns)), [f"{v:g}" for v in pivot.columns])
    ax.set_yticks(range(len(pivot.index)), [f"{v:g}" for v in pivot.index])
    ax.set_xlabel("K (reference value)")
    ax.set_ylabel("H (threshold)")
    ax.set_title("Stable false-alarm proportion by K/H\n(3 stable pilot replications; screening only)")
    for i in range(len(pivot.index)):
        for j in range(len(pivot.columns)):
            value = pivot.iloc[i, j]
            ax.text(j, i, f"{value:.2f}" if pd.notna(value) else "—",
                    ha="center", va="center", fontsize=7)
    fig.colorbar(im, ax=ax, label="Proportion of stable replications with ≥1 alarm")
    fig.tight_layout()
    fig.savefig(args.output / "plots" / "stable_false_alarm_heatmap.png", dpi=200)
    plt.close(fig)


    pivot2 = grid.pivot(index="H", columns="K", values="baseline_mean_alarms_per_100")
    fig, ax = plt.subplots(figsize=(10, 7))
    im = ax.imshow(pivot2.values, aspect="auto", origin="lower")
    ax.set_xticks(range(len(pivot2.columns)), [f"{v:g}" for v in pivot2.columns])
    ax.set_yticks(range(len(pivot2.index)), [f"{v:g}" for v in pivot2.index])
    ax.set_xlabel("K (reference value)")
    ax.set_ylabel("H (threshold)")
    ax.set_title("Mean baseline alarms per 100 residuals\n(21 pre-drift replications; screening only)")
    fig.colorbar(im, ax=ax, label="Alarms per 100 residuals")
    fig.tight_layout()
    fig.savefig(args.output / "plots" / "baseline_alarm_rate_heatmap.png", dpi=200)
    plt.close(fig)

    summary = {
        "input_csv": str(args.input.resolve()),
        "output_directory": str(args.output.resolve()),
        "input_rows": int(len(df)),
        "baseline_replication_phases": len(baseline_keys),
        "stable_baseline_replications": len(stable_baseline_keys),
        "evaluation_replication_phases": len(evaluation_keys),
        "candidate_combinations": len(grid),
        "selection_basis": "PRE_DRIFT_BASELINE only",
        "evaluation_use": "Exploratory comparison only; not used for candidate ranking",
        "original_setting_replay_validation": validation,
        "top_10_baseline_screen_candidates": ranked.head(10).to_dict(orient="records"),
        "warning": (
            "Stable false-alarm proportion is based on only three independent stable pilot "
            "replications. Treat this as screening, not final calibration evidence. "
            "Validate selected K/H on fresh independent stable and drift replications."
        ),
    }
    (args.output / "calibration_summary.json").write_text(json.dumps(summary, indent=2, default=str))

    print(f"Calibration complete: {len(grid)} K/H combinations.")
    print(f"Replay validation: {validation}")
    print("Top baseline-only candidates:")
    print(ranked.head(10).to_string(index=False))
    print(f"Outputs: {args.output.resolve()}")


if __name__ == "__main__":
    main()
