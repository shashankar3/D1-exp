















from __future__ import annotations

from pathlib import Path
from inspect import signature
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import t as student_t

from experiments.D1 import config






def _ensure_plot_directory() -> Path:


    plot_dir = getattr(
        config,
        "PLOT_DIR",
        getattr(config, "PLOTS_DIR", None),
    )

    if plot_dir is None:
        raise AttributeError(
            "D1 config must define PLOT_DIR or PLOTS_DIR."
        )

    plot_dir = Path(plot_dir)
    plot_dir.mkdir(parents=True, exist_ok=True)

    return plot_dir


def _save_figure(
    figure,
    filename: str,
) -> str:


    filepath = _ensure_plot_directory() / filename

    figure.tight_layout()

    figure.savefig(
        filepath,
        dpi=getattr(config, "PLOT_DPI", 300),
        bbox_inches="tight",
    )

    plt.close(figure)

    return str(filepath)


def _to_dataframe(
    records: list[dict] | pd.DataFrame | None,
) -> pd.DataFrame:


    if records is None:
        return pd.DataFrame()

    if isinstance(records, pd.DataFrame):
        return records.copy()

    return pd.DataFrame(records)


def _numeric_column(
    dataframe: pd.DataFrame,
    column: str,
) -> pd.Series:


    if column not in dataframe.columns:
        return pd.Series(
            np.nan,
            index=dataframe.index,
            dtype=float,
        )

    return pd.to_numeric(
        dataframe[column],
        errors="coerce",
    )


def _first_available_column(
    dataframe: pd.DataFrame,
    candidates: tuple[str, ...],
) -> str | None:
    for candidate in candidates:
        if candidate in dataframe.columns:
            return candidate

    return None


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value

    if value is None:
        return False

    if isinstance(value, (int, float)):
        return bool(value)

    return str(value).strip().lower() in {
        "true",
        "1",
        "yes",
        "y",
    }


def _scenario_drift_fraction(
    record: dict,
) -> float:


    scenario = record.get("scenario", {})

    value = record.get(
        "drift_fraction",
        scenario.get("drift_fraction", 0.0),
    )

    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _scenario_id(
    record: dict,
) -> str:
    scenario = record.get("scenario", {})

    return str(
        record.get(
            "scenario_id",
            scenario.get("scenario_id", "UNKNOWN"),
        )
    )


def _drift_magnitude_column(
    dataframe: pd.DataFrame,
) -> pd.Series:


    if "drift_magnitude_percent" in dataframe.columns:
        return _numeric_column(
            dataframe,
            "drift_magnitude_percent",
        ).abs()

    if "drift_fraction" in dataframe.columns:
        return (
            _numeric_column(
                dataframe,
                "drift_fraction",
            ).abs()
            * 100.0
        )

    return pd.Series(
        np.nan,
        index=dataframe.index,
        dtype=float,
    )


def _student_t_mean_ci(
    values: pd.Series | list[float],
    confidence: float = 0.95,
) -> tuple[float, float, float, int]:







    series = pd.to_numeric(
        pd.Series(values),
        errors="coerce",
    ).dropna()

    n = len(series)

    if n == 0:
        return np.nan, np.nan, np.nan, 0

    mean = float(series.mean())

    if n == 1:
        return mean, np.nan, np.nan, 1

    standard_deviation = float(series.std(ddof=1))
    standard_error = standard_deviation / np.sqrt(n)

    alpha = 1.0 - confidence
    critical_value = float(
        student_t.ppf(
            1.0 - alpha / 2.0,
            df=n - 1,
        )
    )

    margin = critical_value * standard_error

    return (
        mean,
        mean - margin,
        mean + margin,
        n,
    )


def _normalise_direction(value: Any) -> str:
    direction = str(value or "").strip().upper()

    if "POSITIVE" in direction:
        return "POSITIVE"

    if "NEGATIVE" in direction:
        return "NEGATIVE"

    return direction or "NONE"






def _extract_nested_cusum_value(
    value: Any,
    candidates: tuple[str, ...],
) -> float:







    if isinstance(value, (int, float)):
        return float(value)

    if not isinstance(value, dict):
        return np.nan

    normalised = {
        str(key).strip().lower(): item
        for key, item in value.items()
    }

    for candidate in candidates:
        key = candidate.strip().lower()

        if key in normalised:
            try:
                return float(normalised[key])
            except (TypeError, ValueError):
                continue


    for nested_value in value.values():
        if isinstance(nested_value, dict):
            result = _extract_nested_cusum_value(
                nested_value,
                candidates,
            )

            if not np.isnan(result):
                return result

    return np.nan


def _extract_cusum_series(
    dataframe: pd.DataFrame,
    side: str,
) -> pd.Series:








    if side == "positive":
        direct_candidates = (
            "positive_cusum",
            "cusum_positive",
            "positive_statistic",
            "cusum_positive_after",
            "c_plus",
            "C+",
        )
        nested_candidates = (
            "positive_cusum_at_crossing",
            "positive_cusum",
            "cusum_positive",
            "positive",
            "c_plus",
            "C+",
        )
    else:
        direct_candidates = (
            "negative_cusum",
            "cusum_negative",
            "negative_statistic",
            "cusum_negative_after",
            "c_minus",
            "C-",
        )
        nested_candidates = (
            "negative_cusum_at_crossing",
            "negative_cusum",
            "cusum_negative",
            "negative",
            "c_minus",
            "C-",
        )

    direct_column = _first_available_column(
        dataframe,
        direct_candidates,
    )

    if direct_column is not None:
        values = pd.to_numeric(
            dataframe[direct_column],
            errors="coerce",
        )
    else:
        snapshot_column = _first_available_column(
            dataframe,
            ("cusum_after", "cusum", "cusum_snapshot"),
        )
        if snapshot_column is None:
            return pd.Series(np.nan, index=dataframe.index, dtype=float)
        values = dataframe[snapshot_column].apply(
            lambda value: _extract_nested_cusum_value(
                value,
                nested_candidates,
            )
        )



    alarm_state_column = "cusum_alarm_state"
    if alarm_state_column in dataframe.columns:
        crossing_key = (
            "positive_cusum_at_crossing"
            if side == "positive"
            else "negative_cusum_at_crossing"
        )
        alarm_flags = _extract_alarm_flags(dataframe)
        for index in dataframe.index[alarm_flags]:
            state = dataframe.at[index, alarm_state_column]
            if isinstance(state, dict) and crossing_key in state:
                try:
                    values.loc[index] = float(state[crossing_key])
                except (TypeError, ValueError):
                    pass

    return values


def _extract_alarm_flags(
    dataframe: pd.DataFrame,
) -> pd.Series:


    column = _first_available_column(
        dataframe,
        (
            "alarm",
            "drift_detected",
            "cusum_alarm",
        ),
    )

    if column is None:
        return pd.Series(
            False,
            index=dataframe.index,
            dtype=bool,
        )

    return dataframe[column].apply(_as_bool)


def _extract_alarm_direction(
    row: pd.Series,
) -> str:
    for column in (
        "alarm_direction",
        "drift_direction",
        "direction",
    ):
        if column in row.index:
            direction = _normalise_direction(row[column])

            if direction in {"POSITIVE", "NEGATIVE"}:
                return direction

    return "UNKNOWN"






def plot_cusum_trace(
    history: list[dict] | pd.DataFrame,
    scenario_id: str,
    replication_index: int,
    drift_onset_time: float | None = None,
    title: str | None = None,
) -> str | None:







    dataframe = _to_dataframe(history)
    if dataframe.empty:
        return None


    if "cusum_applied" in dataframe.columns:
        dataframe = dataframe[
            dataframe["cusum_applied"].apply(_as_bool)
        ].copy()
    if dataframe.empty:
        return None

    positive = _extract_cusum_series(dataframe, "positive")
    negative = _extract_cusum_series(dataframe, "negative")
    if positive.isna().all() or negative.isna().all():
        return None

    x = np.arange(1, len(dataframe) + 1)
    residuals = _numeric_column(dataframe, "timing_error")

    time_column = _first_available_column(
        dataframe,
        ("timestamp", "actual_time", "simulation_time"),
    )
    onset_index = None
    if drift_onset_time is not None and time_column is not None:
        timestamps = pd.to_numeric(
            dataframe[time_column], errors="coerce"
        )
        affected = np.flatnonzero(
            timestamps.to_numpy() >= float(drift_onset_time)
        )
        if len(affected):
            onset_index = int(affected[0]) + 1



    reference_value = float(config.CUSUM_REFERENCE_VALUE)
    threshold = float(config.CUSUM_THRESHOLD)
    for column in ("cusum_before", "cusum_after"):
        if column in dataframe.columns:
            for snapshot in dataframe[column]:
                if isinstance(snapshot, dict):
                    try:
                        reference_value = float(snapshot.get(
                            "reference_value", reference_value
                        ))
                        threshold = float(snapshot.get(
                            "threshold", threshold
                        ))
                        break
                    except (TypeError, ValueError):
                        continue

    figure, axes = plt.subplots(
        2, 1, figsize=(12, 8), sharex=True,
        gridspec_kw={"height_ratios": [2, 1]},
    )
    cusum_axis, residual_axis = axes

    cusum_axis.plot(x, positive, label="Positive CUSUM")
    cusum_axis.plot(x, negative, label="Negative CUSUM")
    cusum_axis.axhline(
        threshold, linestyle="--", label=f"Positive threshold (+{threshold:g})"
    )
    cusum_axis.axhline(
        -threshold, linestyle="--", label=f"Negative threshold (-{threshold:g})"
    )

    if onset_index is not None:
        for axis in axes:
            axis.axvline(
                onset_index, linestyle=":", label="Drift activation"
            )

    alarm_flags = _extract_alarm_flags(dataframe)
    if alarm_flags.any():
        alarm_positions = np.flatnonzero(alarm_flags.to_numpy())
        alarm_x = alarm_positions + 1
        alarm_y = []
        for position in alarm_positions:
            direction = _extract_alarm_direction(dataframe.iloc[position])
            alarm_y.append(
                positive.iloc[position]
                if direction == "POSITIVE"
                else negative.iloc[position]
            )
        cusum_axis.scatter(
            alarm_x, alarm_y, marker="x", s=75,
            label="CUSUM alarm (crossing value)", zorder=5,
        )

    cusum_axis.set_ylabel("CUSUM statistic")
    cusum_axis.grid(True, alpha=0.3)
    cusum_axis.legend(loc="best")

    if residuals.notna().any():
        residual_axis.plot(
            x, residuals, marker=".", linewidth=1,
            label="Timing residual",
        )
        residual_axis.axhline(0.0, linestyle="--", linewidth=1)
        residual_axis.set_ylabel("Timing residual")
        residual_axis.legend(loc="best")
    else:
        residual_axis.text(
            0.5, 0.5, "Timing residuals unavailable",
            ha="center", va="center", transform=residual_axis.transAxes,
        )

    residual_axis.set_xlabel(
        "Eligible target-transition residual applied to CUSUM"
    )
    residual_axis.grid(True, alpha=0.3)

    figure.suptitle(
        title or f"CUSUM trace — {scenario_id}, replication {replication_index}"
    )
    return _save_figure(
        figure,
        f"cusum_trace_{scenario_id}_rep_{replication_index:03d}.png",
    )






def plot_detection_delay(
    replication_metrics: list[dict] | pd.DataFrame,
) -> str | None:







    dataframe = _to_dataframe(replication_metrics)

    required = {
        "drift_direction",
        "detected",
        "detection_delay_observations",
    }

    if not required.issubset(dataframe.columns):
        return None

    dataframe = dataframe[
        dataframe["detected"].apply(_as_bool)
    ].copy()

    dataframe["delay"] = _numeric_column(
        dataframe,
        "detection_delay_observations",
    )

    dataframe["magnitude"] = _drift_magnitude_column(
        dataframe
    )

    dataframe = dataframe.dropna(
        subset=["delay", "magnitude"]
    )

    dataframe = dataframe[
        dataframe["magnitude"] > 0
    ]

    if dataframe.empty:
        return None

    figure, axis = plt.subplots(figsize=(9, 6))

    for direction in ("POSITIVE", "NEGATIVE"):
        group = dataframe[
            dataframe["drift_direction"].apply(
                _normalise_direction
            ) == direction
        ]

        if group.empty:
            continue

        rows = []

        for magnitude, magnitude_group in group.groupby(
            "magnitude"
        ):
            mean, lower, upper, count = _student_t_mean_ci(
                magnitude_group["delay"]
            )

            rows.append(
                {
                    "magnitude": float(magnitude),
                    "mean": mean,
                    "lower": lower,
                    "upper": upper,
                    "count": count,
                }
            )

        summary = pd.DataFrame(rows).sort_values(
            "magnitude"
        )

        if summary.empty:
            continue

        yerr = None

        if summary["lower"].notna().all():
            yerr = np.vstack(
                [
                    summary["mean"] - summary["lower"],
                    summary["upper"] - summary["mean"],
                ]
            )

        axis.errorbar(
            summary["magnitude"],
            summary["mean"],
            yerr=yerr,
            marker="o",
            capsize=4,
            label=direction,
        )

    axis.set_title(
        "CUSUM detection delay versus drift magnitude"
    )

    axis.set_xlabel(
        "Absolute processing-time drift magnitude (%)"
    )

    axis.set_ylabel(
        "Detection delay (eligible residuals)"
    )

    axis.grid(True, alpha=0.3)
    axis.legend(title="Drift direction")

    return _save_figure(
        figure,
        "d1_detection_delay_vs_magnitude.png",
    )






def plot_detection_rate(
    aggregated_metrics: list[dict] | pd.DataFrame,
) -> str | None:


    dataframe = _to_dataframe(aggregated_metrics)

    if dataframe.empty:
        return None

    if "detection_rate" not in dataframe.columns:
        return None

    dataframe["magnitude"] = _drift_magnitude_column(
        dataframe
    )

    dataframe["rate"] = _numeric_column(
        dataframe,
        "detection_rate",
    )

    dataframe = dataframe.dropna(
        subset=["magnitude", "rate"]
    )

    dataframe = dataframe[
        dataframe["magnitude"] > 0
    ]

    if dataframe.empty:
        return None

    figure, axis = plt.subplots(figsize=(9, 6))

    for direction in ("POSITIVE", "NEGATIVE"):
        group = dataframe[
            dataframe["drift_direction"].apply(
                _normalise_direction
            ) == direction
        ].sort_values("magnitude")

        if group.empty:
            continue

        lower_column = _first_available_column(
            group,
            ("detection_rate_ci95_lower",),
        )
        upper_column = _first_available_column(
            group,
            ("detection_rate_ci95_upper",),
        )
        if lower_column and upper_column:
            lower = _numeric_column(group, lower_column)
            upper = _numeric_column(group, upper_column)
            valid_ci = lower.notna() & upper.notna()
            if valid_ci.any():
                yerr = np.vstack([
                    (group.loc[valid_ci, "rate"] - lower[valid_ci]).clip(lower=0),
                    (upper[valid_ci] - group.loc[valid_ci, "rate"]).clip(lower=0),
                ])
                axis.errorbar(
                    group.loc[valid_ci, "magnitude"],
                    group.loc[valid_ci, "rate"],
                    yerr=yerr,
                    marker="o",
                    capsize=4,
                    label=direction,
                )
                if (~valid_ci).any():
                    axis.plot(
                        group.loc[~valid_ci, "magnitude"],
                        group.loc[~valid_ci, "rate"],
                        marker="o",
                        linestyle="none",
                    )
                continue

        axis.plot(
            group["magnitude"],
            group["rate"],
            marker="o",
            label=direction,
        )

    axis.set_ylim(0, 1)

    axis.set_title(
        "CUSUM detection rate by drift magnitude"
    )

    axis.set_xlabel(
        "Absolute processing-time drift magnitude (%)"
    )

    axis.set_ylabel(
        "Detection rate within 100 eligible residuals"
    )

    axis.grid(True, alpha=0.3)
    axis.legend(title="Drift direction")

    return _save_figure(
        figure,
        "d1_detection_rate.png",
    )






def plot_false_alarm_rate(
    aggregated_metrics: list[dict] | pd.DataFrame,
) -> str | None:








    dataframe = _to_dataframe(aggregated_metrics)

    if dataframe.empty:
        return None

    stable = dataframe.copy()

    if "drift_magnitude_percent" in stable.columns:
        stable = stable[
            _numeric_column(
                stable,
                "drift_magnitude_percent",
            ).fillna(-1) == 0
        ]
    elif "drift_fraction" in stable.columns:
        stable = stable[
            _numeric_column(
                stable,
                "drift_fraction",
            ).fillna(-1) == 0
        ]
    else:
        stable = stable[
            stable.get(
                "scenario_id",
                pd.Series(index=stable.index, dtype=str),
            ).astype(str) == "STABLE_BASELINE"
        ]

    figure, axes = plt.subplots(
        2,
        2,
        figsize=(14, 10),
    )





    if not stable.empty and "false_alarm_proportion" in stable.columns:
        stable_labels = (
            stable["scenario_id"].astype(str)
            if "scenario_id" in stable.columns
            else pd.Series(
                ["Stable baseline"] * len(stable),
                index=stable.index,
            )
        )

        stable_proportion = _numeric_column(
            stable,
            "false_alarm_proportion",
        )

        rate_column = _first_available_column(
            stable,
            (
                "false_alarms_per_100_observations",
                "mean_false_alarms_per_100_observations",
                "false_alarms_per_100",
            ),
        )

        stable_rates = (
            _numeric_column(stable, rate_column)
            if rate_column
            else pd.Series(np.nan, index=stable.index)
        )

        axes[0, 0].bar(stable_labels, stable_proportion)
        axes[0, 0].set_ylim(0, 1)
        axes[0, 0].set_title(
            "Stable evaluation: false-alarm proportion"
        )
        axes[0, 0].set_ylabel(
            "Replications with at least one false alarm"
        )
        axes[0, 0].tick_params(axis="x", rotation=20)
        axes[0, 0].grid(True, axis="y", alpha=0.3)

        if stable_rates.notna().any():
            axes[0, 1].bar(stable_labels, stable_rates)
            axes[0, 1].set_title(
                "Stable evaluation: false alarms per 100 observations"
            )
            axes[0, 1].set_ylabel("Mean false alarms per 100 residuals")
            axes[0, 1].tick_params(axis="x", rotation=20)
            axes[0, 1].grid(True, axis="y", alpha=0.3)
        else:
            axes[0, 1].text(
                0.5, 0.5, "Stable evaluation rate unavailable",
                ha="center", va="center",
                transform=axes[0, 1].transAxes,
            )
            axes[0, 1].set_axis_off()
    else:
        for axis in axes[0]:
            axis.text(
                0.5, 0.5, "Stable evaluation false-alarm metrics unavailable",
                ha="center", va="center",
                transform=axis.transAxes,
            )
            axis.set_axis_off()





    baseline_proportion_column = _first_available_column(
        dataframe,
        ("baseline_false_alarm_proportion",),
    )
    baseline_rate_column = _first_available_column(
        dataframe,
        (
            "mean_baseline_false_alarms_per_100_observations",
            "baseline_false_alarms_per_100_observations",
        ),
    )

    labels = (
        dataframe["scenario_id"].astype(str)
        if "scenario_id" in dataframe.columns
        else pd.Series(
            [f"Condition {index + 1}" for index in range(len(dataframe))],
            index=dataframe.index,
        )
    )

    if baseline_proportion_column:
        baseline_proportion = _numeric_column(
            dataframe,
            baseline_proportion_column,
        )
        valid = baseline_proportion.notna()

        if valid.any():
            axes[1, 0].bar(
                labels[valid],
                baseline_proportion[valid],
            )
            axes[1, 0].set_ylim(0, 1)
            axes[1, 0].set_title(
                "Pre-drift baseline: false-alarm proportion"
            )
            axes[1, 0].set_ylabel(
                "Replications with at least one baseline alarm"
            )
            axes[1, 0].tick_params(axis="x", rotation=30)
            axes[1, 0].grid(True, axis="y", alpha=0.3)
        else:
            axes[1, 0].text(
                0.5, 0.5, "No complete baseline metrics",
                ha="center", va="center",
                transform=axes[1, 0].transAxes,
            )
            axes[1, 0].set_axis_off()
    else:
        axes[1, 0].text(
            0.5, 0.5, "Pre-drift baseline metrics unavailable",
            ha="center", va="center",
            transform=axes[1, 0].transAxes,
        )
        axes[1, 0].set_axis_off()

    if baseline_rate_column:
        baseline_rates = _numeric_column(
            dataframe,
            baseline_rate_column,
        )
        valid = baseline_rates.notna()

        if valid.any():
            axes[1, 1].bar(
                labels[valid],
                baseline_rates[valid],
            )
            axes[1, 1].set_title(
                "Pre-drift baseline: alarms per 100 observations"
            )
            axes[1, 1].set_ylabel(
                "Mean baseline alarms per 100 residuals"
            )
            axes[1, 1].tick_params(axis="x", rotation=30)
            axes[1, 1].grid(True, axis="y", alpha=0.3)
        else:
            axes[1, 1].text(
                0.5, 0.5, "No complete baseline rate metrics",
                ha="center", va="center",
                transform=axes[1, 1].transAxes,
            )
            axes[1, 1].set_axis_off()
    else:
        axes[1, 1].text(
            0.5, 0.5, "Pre-drift baseline rate unavailable",
            ha="center", va="center",
            transform=axes[1, 1].transAxes,
        )
        axes[1, 1].set_axis_off()

    figure.suptitle(
        "CUSUM false-alarm behaviour: evaluation and pre-drift baseline"
    )

    return _save_figure(
        figure,
        "d1_false_alarm_behaviour_stable.png",
    )






def plot_detection_delay_distribution(
    replication_metrics: list[dict] | pd.DataFrame,
) -> str | None:








    dataframe = _to_dataframe(replication_metrics)

    required = {
        "scenario_id",
        "detected",
        "detection_delay_observations",
    }

    if not required.issubset(dataframe.columns):
        return None

    drift_rows = dataframe.copy()



    if "evaluation_complete" in drift_rows.columns:
        drift_rows = drift_rows[
            drift_rows["evaluation_complete"].apply(_as_bool)
        ].copy()

    if drift_rows.empty:
        return None

    if "drift_magnitude_percent" in drift_rows.columns:
        drift_rows = drift_rows[
            _numeric_column(
                drift_rows,
                "drift_magnitude_percent",
            ).fillna(0) > 0
        ]
    elif "drift_fraction" in drift_rows.columns:
        drift_rows = drift_rows[
            _numeric_column(
                drift_rows,
                "drift_fraction",
            ).fillna(0) != 0
        ]

    if drift_rows.empty:
        return None

    drift_rows["detected_bool"] = drift_rows[
        "detected"
    ].apply(_as_bool)

    successful = drift_rows[
        drift_rows["detected_bool"]
    ].copy()

    successful["delay"] = _numeric_column(
        successful,
        "detection_delay_observations",
    )

    successful = successful.dropna(
        subset=["delay"]
    )

    misses = (
        drift_rows.groupby("scenario_id")[
            "detected_bool"
        ]
        .agg(
            replications="count",
            detections="sum",
        )
        .reset_index()
    )

    misses["misses"] = (
        misses["replications"] - misses["detections"]
    )

    scenario_ids = sorted(
        drift_rows["scenario_id"].astype(str).unique()
    )

    figure, axes = plt.subplots(
        2,
        1,
        figsize=(max(10, len(scenario_ids) * 1.25), 9),
        gridspec_kw={"height_ratios": [2, 1]},
    )

    if not successful.empty:
        data = [
            successful.loc[
                successful["scenario_id"].astype(str) == scenario_id,
                "delay",
            ].tolist()
            for scenario_id in scenario_ids
        ]



        boxplot_parameters = signature(axes[0].boxplot).parameters
        label_keyword = (
            "tick_labels"
            if "tick_labels" in boxplot_parameters
            else "labels"
        )

        axes[0].boxplot(
            data,
            showmeans=True,
            **{label_keyword: scenario_ids},
        )

        axes[0].set_title(
            "Detection delay — successful detections only"
        )

        axes[0].set_ylabel(
            "Eligible residuals to first correct-direction alarm"
        )

        axes[0].tick_params(
            axis="x",
            rotation=25,
        )

        axes[0].grid(
            True,
            axis="y",
            alpha=0.3,
        )
    else:
        axes[0].text(
            0.5,
            0.5,
            "No successful detections in the supplied results",
            ha="center",
            va="center",
            transform=axes[0].transAxes,
        )

        axes[0].set_axis_off()

    miss_counts = misses.set_index(
        "scenario_id"
    ).reindex(
        scenario_ids
    )

    axes[1].bar(
        scenario_ids,
        miss_counts["misses"],
    )

    axes[1].set_title(
        "Missed detections within the 100-residual window"
    )

    axes[1].set_ylabel("Missed replications")

    axes[1].tick_params(
        axis="x",
        rotation=25,
    )

    axes[1].grid(
        True,
        axis="y",
        alpha=0.3,
    )

    return _save_figure(
        figure,
        "d1_detection_delay_distributions_and_misses.png",
    )






def plot_cusum_sensitivity(
    sensitivity_results: list[dict] | pd.DataFrame,
) -> str | None:
















    dataframe = _to_dataframe(sensitivity_results)

    required = {
        "reference_value",
        "threshold",
        "detection_rate",
    }

    if not required.issubset(dataframe.columns):
        return None

    dataframe["reference_value"] = _numeric_column(
        dataframe,
        "reference_value",
    )

    dataframe["threshold"] = _numeric_column(
        dataframe,
        "threshold",
    )

    dataframe["detection_rate"] = _numeric_column(
        dataframe,
        "detection_rate",
    )

    dataframe = dataframe.dropna(
        subset=[
            "reference_value",
            "threshold",
            "detection_rate",
        ]
    )

    if dataframe.empty:
        return None

    pivot = dataframe.pivot_table(
        index="threshold",
        columns="reference_value",
        values="detection_rate",
        aggfunc="mean",
    ).sort_index().sort_index(axis=1)

    if pivot.empty:
        return None

    figure, axis = plt.subplots(figsize=(9, 6))

    heatmap = axis.imshow(
        pivot.values,
        aspect="auto",
        origin="lower",
        vmin=0,
        vmax=1,
    )

    axis.set_xticks(
        np.arange(len(pivot.columns))
    )

    axis.set_xticklabels(
        [f"{value:g}" for value in pivot.columns]
    )

    axis.set_yticks(
        np.arange(len(pivot.index))
    )

    axis.set_yticklabels(
        [f"{value:g}" for value in pivot.index]
    )

    axis.set_xlabel("CUSUM reference value (K)")
    axis.set_ylabel("CUSUM threshold (H)")

    axis.set_title(
        "CUSUM K/H sensitivity — detection rate"
    )

    figure.colorbar(
        heatmap,
        ax=axis,
        label="Detection rate",
    )

    return _save_figure(
        figure,
        "d1_cusum_k_h_sensitivity.png",
    )






def generate_all_plots(
    replications: list[dict],
    replication_metrics: list[dict],
    aggregated_metrics: list[dict],
    sensitivity_results: list[dict] | None = None,
) -> list[str]:












    generated: list[str] = []





    selected: dict[str, dict | None] = {
        "stable": None,
        "positive": None,
        "negative": None,
    }

    for replication in replications:
        drift_fraction = _scenario_drift_fraction(
            replication
        )

        if drift_fraction == 0:
            category = "stable"
        elif drift_fraction > 0:
            category = "positive"
        else:
            category = "negative"

        if selected[category] is None:
            selected[category] = replication

    for category, replication in selected.items():
        if replication is None:
            continue

        scenario_id = _scenario_id(replication)

        replication_index = replication.get(
            "replication_index",
            0,
        )

        path = plot_cusum_trace(
            history=replication.get(
                "target_cusum_applied_history",
                replication.get("target_cusum_history", []),
            ),
            scenario_id=scenario_id,
            replication_index=replication_index,
            drift_onset_time=replication.get(
                "activation_time"
            ),
            title=(
                f"D1 representative CUSUM trace — {category}"
            ),
        )

        if path:
            generated.append(path)





    path = plot_detection_delay(
        replication_metrics
    )

    if path:
        generated.append(path)





    path = plot_detection_rate(
        aggregated_metrics
    )

    if path:
        generated.append(path)





    path = plot_false_alarm_rate(
        aggregated_metrics
    )

    if path:
        generated.append(path)





    path = plot_detection_delay_distribution(
        replication_metrics
    )

    if path:
        generated.append(path)





    if sensitivity_results is not None:
        path = plot_cusum_sensitivity(
            sensitivity_results
        )

        if path:
            generated.append(path)

    return generated








VALIDATION_ROOT = Path(config.OUTPUT_DIR) / "validation"
VALIDATION_RAW_DIR = VALIDATION_ROOT / "raw"
VALIDATION_AGGREGATED_DIR = VALIDATION_ROOT / "aggregated"
VALIDATION_PLOT_DIR = VALIDATION_ROOT / "plots"
CALIBRATION_DIR = Path(config.OUTPUT_DIR) / "calibration"


def _load_validation_plot_inputs() -> dict[str, pd.DataFrame]:


    files = {
        "scenario_metrics": VALIDATION_AGGREGATED_DIR / "validation_scenario_metrics.csv",
        "candidate_metrics": VALIDATION_AGGREGATED_DIR / "validation_candidate_metrics_with_ci.csv",
        "replication_classifications": VALIDATION_AGGREGATED_DIR / "validation_replication_classifications.csv",
        "residuals": VALIDATION_RAW_DIR / "validation_timing_residuals.csv",
        "alarms": VALIDATION_RAW_DIR / "validation_candidate_alarm_records.csv",
        "audit": VALIDATION_RAW_DIR / "validation_replication_audit.csv",
        "calibration_drift": CALIBRATION_DIR / "kh_drift_evaluation_exploratory.csv",
        "calibration_replay": CALIBRATION_DIR / "kh_replication_replay_metrics.csv",
    }

    loaded: dict[str, pd.DataFrame] = {}
    for key, path in files.items():
        if not path.exists():
            if key in {"calibration_drift", "calibration_replay"}:


                continue
            raise FileNotFoundError(
                f"Required D1 validation plotting input is missing: {path}\n"
                "Run experiments.D1.common.metrics first."
            )
        loaded[key] = pd.read_csv(path)

    return loaded


def _candidate_order(dataframe: pd.DataFrame) -> list[str]:
    preferred = ["C1_K1_H4", "C2_K0.75_H5", "C3_K0.5_H7"]
    present = dataframe["candidate_id"].astype(str).unique().tolist()
    return [candidate for candidate in preferred if candidate in present] + [
        candidate for candidate in present if candidate not in preferred
    ]


def _scenario_order() -> list[str]:
    return [
        "POSITIVE_DRIFT_10",
        "POSITIVE_DRIFT_20",
        "POSITIVE_DRIFT_40",
        "NEGATIVE_DRIFT_10",
        "NEGATIVE_DRIFT_20",
        "NEGATIVE_DRIFT_40",
    ]


def _scenario_short_label(scenario_id: str) -> str:
    value = str(scenario_id).upper()
    if value.startswith("POSITIVE_DRIFT_"):
        return "+" + value.rsplit("_", 1)[-1] + "%"
    if value.startswith("NEGATIVE_DRIFT_"):
        return "−" + value.rsplit("_", 1)[-1] + "%"
    return value


def _save_validation_figure(figure, filename: str) -> str:
    VALIDATION_PLOT_DIR.mkdir(parents=True, exist_ok=True)
    filepath = VALIDATION_PLOT_DIR / filename
    figure.tight_layout()
    figure.savefig(
        filepath,
        dpi=getattr(config, "PLOT_DPI", 300),
        bbox_inches="tight",
    )
    plt.close(figure)
    return str(filepath)


def plot_validation_detection_delay(
    scenario_metrics: pd.DataFrame,
) -> str:







    candidates = _candidate_order(scenario_metrics)
    figure, axes = plt.subplots(
        1, len(candidates), figsize=(6.2 * len(candidates), 5.5),
        sharey=True,
    )
    axes = np.atleast_1d(axes)

    for axis, candidate in zip(axes, candidates):
        subset = scenario_metrics[
            scenario_metrics["candidate_id"].astype(str) == candidate
        ]
        for direction in ("POSITIVE", "NEGATIVE"):
            group = subset[
                subset["drift_direction"].astype(str).str.upper() == direction
            ].sort_values("drift_magnitude_percent")
            if group.empty:
                continue
            x = pd.to_numeric(group["drift_magnitude_percent"], errors="coerce")
            y = pd.to_numeric(group["mean_detection_index_successes_only"], errors="coerce")
            lower = pd.to_numeric(group["detection_index_ci95_lower"], errors="coerce")
            upper = pd.to_numeric(group["detection_index_ci95_upper"], errors="coerce")
            valid = x.notna() & y.notna()
            if not valid.any():
                continue
            if lower[valid].notna().all() and upper[valid].notna().all():
                yerr = np.vstack([
                    (y[valid] - lower[valid]).clip(lower=0),
                    (upper[valid] - y[valid]).clip(lower=0),
                ])
            else:
                yerr = None
            axis.errorbar(
                x[valid], y[valid], yerr=yerr, marker="o", capsize=4,
                label="Positive drift" if direction == "POSITIVE" else "Negative drift",
            )
        axis.set_title(candidate)
        axis.set_xlabel("Absolute drift magnitude (%)")
        axis.set_xticks([10, 20, 40])
        axis.grid(True, alpha=0.3)
        axis.legend()

    axes[0].set_ylabel(
        "Mean evaluation residual index to first correct-direction alarm"
    )
    figure.suptitle("Detection index versus drift magnitude (95% Student-t CI)")
    return _save_validation_figure(
        figure, "validation_detection_index_vs_drift_magnitude.png"
    )


def plot_validation_detection_rate(
    scenario_metrics: pd.DataFrame,
) -> str:


    candidates = _candidate_order(scenario_metrics)
    figure, axes = plt.subplots(
        1, len(candidates), figsize=(6.2 * len(candidates), 5.5),
        sharey=True,
    )
    axes = np.atleast_1d(axes)

    for axis, candidate in zip(axes, candidates):
        subset = scenario_metrics[
            scenario_metrics["candidate_id"].astype(str) == candidate
        ]
        for direction in ("POSITIVE", "NEGATIVE"):
            group = subset[
                subset["drift_direction"].astype(str).str.upper() == direction
            ].sort_values("drift_magnitude_percent")
            if group.empty:
                continue
            x = pd.to_numeric(group["drift_magnitude_percent"], errors="coerce")
            y = pd.to_numeric(group["detection_rate"], errors="coerce")
            lower = pd.to_numeric(group["detection_rate_ci95_lower"], errors="coerce")
            upper = pd.to_numeric(group["detection_rate_ci95_upper"], errors="coerce")
            valid = x.notna() & y.notna()
            if not valid.any():
                continue
            yerr = None
            if lower[valid].notna().all() and upper[valid].notna().all():
                yerr = np.vstack([
                    (y[valid] - lower[valid]).clip(lower=0),
                    (upper[valid] - y[valid]).clip(lower=0),
                ])
            axis.errorbar(
                x[valid], y[valid], yerr=yerr, marker="o", capsize=4,
                label="Positive drift" if direction == "POSITIVE" else "Negative drift",
            )
        axis.set_title(candidate)
        axis.set_xlabel("Absolute drift magnitude (%)")
        axis.set_xticks([10, 20, 40])
        axis.set_ylim(0, 1.05)
        axis.grid(True, alpha=0.3)
        axis.legend()

    axes[0].set_ylabel("Detection rate within 100 evaluation residuals")
    figure.suptitle("Detection rate versus drift magnitude (95% Wilson CI)")
    return _save_validation_figure(
        figure, "validation_detection_rate_vs_drift_magnitude.png"
    )


def plot_validation_delay_distributions(
    classifications: pd.DataFrame,
) -> str:


    drift = classifications[
        pd.to_numeric(classifications["drift_fraction"], errors="coerce") != 0
    ].copy()
    drift["delay"] = pd.to_numeric(
        drift["first_correct_alarm_index"], errors="coerce"
    )
    candidates = _candidate_order(drift)
    scenarios = _scenario_order()

    figure, axes = plt.subplots(
        2, 1, figsize=(15, 10), gridspec_kw={"height_ratios": [2, 1]}
    )
    positions = np.arange(len(scenarios), dtype=float)
    offsets = np.linspace(-0.22, 0.22, max(len(candidates), 1))

    box_data = []
    box_positions = []
    box_candidate_indices = []
    for candidate_index, candidate in enumerate(candidates):
        for scenario_index, scenario in enumerate(scenarios):
            values = drift.loc[
                (drift["candidate_id"].astype(str) == candidate)
                & (drift["scenario_id"].astype(str) == scenario)
                & (drift["TP"].astype(int) == 1),
                "delay",
            ].dropna().tolist()
            if values:
                box_data.append(values)
                box_positions.append(positions[scenario_index] + offsets[candidate_index])
                box_candidate_indices.append(candidate_index)

    if box_data:
        boxplot = axes[0].boxplot(
            box_data,
            positions=box_positions,
            widths=0.18,
            showmeans=True,
            patch_artist=True,
        )
        palette = plt.rcParams["axes.prop_cycle"].by_key().get("color", [])
        for patch, candidate_index in zip(boxplot["boxes"], box_candidate_indices):
            if palette:
                patch.set_facecolor(palette[candidate_index % len(palette)])
                patch.set_alpha(0.45)
        axes[0].set_xticks(positions)
        axes[0].set_xticklabels([_scenario_short_label(s) for s in scenarios])
        axes[0].set_ylabel("Evaluation residual index to first correct alarm")
        axes[0].set_title("Detection-delay distributions (successful detections only)")
        axes[0].grid(True, axis="y", alpha=0.3)

        from matplotlib.patches import Patch
        palette = plt.rcParams["axes.prop_cycle"].by_key().get("color", [])
        legend_handles = [
            Patch(
                facecolor=palette[index % len(palette)] if palette else "white",
                alpha=0.45,
                label=candidate,
            )
            for index, candidate in enumerate(candidates)
        ]
        axes[0].legend(handles=legend_handles, title="Candidate order: left to right")
    else:
        axes[0].text(0.5, 0.5, "No successful detections available", ha="center", va="center", transform=axes[0].transAxes)

    width = 0.22
    for candidate_index, candidate in enumerate(candidates):
        misses = []
        for scenario in scenarios:
            group = drift[
                (drift["candidate_id"].astype(str) == candidate)
                & (drift["scenario_id"].astype(str) == scenario)
            ]
            misses.append(int(group["FN"].sum()))
        axes[1].bar(
            positions + offsets[candidate_index], misses,
            width=width, label=candidate,
        )

    axes[1].set_xticks(positions)
    axes[1].set_xticklabels([_scenario_short_label(s) for s in scenarios])
    axes[1].set_ylabel("Missed replications")
    axes[1].set_title("Missed detections within the 100-residual evaluation window")
    axes[1].grid(True, axis="y", alpha=0.3)
    axes[1].legend(title="Candidate")
    figure.suptitle("Detection-delay distributions and missed detections")
    return _save_validation_figure(
        figure, "validation_detection_delay_distributions_and_misses.png"
    )


def _reconstruct_validation_cusum(
    residuals: pd.DataFrame,
    k: float,
    h: float,
) -> pd.DataFrame:


    data = residuals.sort_values("residual_index").copy()
    c_plus = 0.0
    c_minus = 0.0
    rows = []
    for record in data.to_dict("records"):
        error = float(record["timing_error"])
        c_plus = max(0.0, c_plus + error - k)
        c_minus = min(0.0, c_minus + error + k)
        direction = "NONE"
        if c_plus >= h:
            direction = "POSITIVE"
        elif c_minus <= -h:
            direction = "NEGATIVE"
        rows.append({
            "residual_index": int(record["residual_index"]),
            "timestamp": float(record["timestamp"]),
            "timing_error": error,
            "positive_cusum": c_plus,
            "negative_cusum": c_minus,
            "alarm_direction": direction,
        })
        if direction != "NONE":
            c_plus = 0.0
            c_minus = 0.0
    return pd.DataFrame(rows)


def plot_validation_cusum_trace(
    residuals: pd.DataFrame,
    alarm_records: pd.DataFrame,
    audit: pd.DataFrame,
    candidate_id: str,
    scenario_id: str,
    replication_index: int,
    k: float,
    h: float,
) -> str:







    trace = _reconstruct_validation_cusum(residuals, k, h)
    observed_alarms = alarm_records[
        (alarm_records["candidate_id"].astype(str) == candidate_id)
        & (alarm_records["scenario_id"].astype(str) == scenario_id)
        & (pd.to_numeric(alarm_records["replication_index"], errors="coerce") == replication_index)
        & (alarm_records["phase"].astype(str).str.upper() == "EVALUATION")
    ].copy()
    observed_alarms = observed_alarms.sort_values("residual_index")

    reconstructed = trace[trace["alarm_direction"] != "NONE"]
    reconstructed_pairs = list(zip(
        reconstructed["residual_index"].astype(int),
        reconstructed["alarm_direction"].astype(str),
    ))
    observed_pairs = list(zip(
        pd.to_numeric(observed_alarms["residual_index"], errors="coerce").astype(int),
        observed_alarms["alarm_direction"].astype(str).str.upper(),
    ))
    if reconstructed_pairs != observed_pairs:
        raise ValueError(
            "Reconstructed CUSUM alarms do not match stored alarm records for "
            f"{candidate_id}/{scenario_id}/replication {replication_index}. "
            f"Reconstructed={reconstructed_pairs[:10]}, stored={observed_pairs[:10]}"
        )

    audit_row = audit[
        (audit["scenario_id"].astype(str) == scenario_id)
        & (pd.to_numeric(audit["replication_index"], errors="coerce") == replication_index)
    ]
    activation_time = None
    if not audit_row.empty:
        value = pd.to_numeric(audit_row.iloc[0].get("activation_time"), errors="coerce")
        if pd.notna(value):
            activation_time = float(value)

    figure, axes = plt.subplots(
        2, 1, figsize=(12, 8), sharex=True,
        gridspec_kw={"height_ratios": [2, 1]},
    )
    x = trace["timestamp"]
    axes[0].plot(x, trace["positive_cusum"], label="Positive CUSUM")
    axes[0].plot(x, trace["negative_cusum"], label="Negative CUSUM")
    axes[0].axhline(h, linestyle="--", label=f"Positive threshold (+{h:g})")
    axes[0].axhline(-h, linestyle="--", label=f"Negative threshold (-{h:g})")

    if activation_time is not None:
        for axis in axes:
            axis.axvline(
                activation_time, linestyle=":", linewidth=1.5,
                label="Drift activation time",
            )

    for direction, column in (
        ("POSITIVE", "positive_cusum"),
        ("NEGATIVE", "negative_cusum"),
    ):
        selected = trace[trace["alarm_direction"] == direction]
        if not selected.empty:
            axes[0].scatter(
                selected["timestamp"], selected[column], marker="x", s=65,
                label=f"{direction.title()} alarm", zorder=5,
            )

    axes[0].set_ylabel("CUSUM statistic")
    axes[0].set_title(
        f"CUSUM trace — {candidate_id}, {scenario_id}, replication {replication_index}"
    )
    axes[0].grid(True, alpha=0.3)
    axes[0].legend(loc="best")

    axes[1].plot(x, trace["timing_error"], marker=".", linewidth=1, label="Timing residual")
    axes[1].axhline(0.0, linestyle="--", linewidth=1)
    axes[1].set_xlabel("Simulation time (timestamp of eligible transition)")
    axes[1].set_ylabel("Timing residual")
    axes[1].grid(True, alpha=0.3)
    axes[1].legend(loc="best")

    if activation_time is not None:
        figure.text(
            0.5, 0.01,
            "Drift activation is marked at its simulation time; the first subsequent completed job is not necessarily the first drift-affected job.",
            ha="center", fontsize=8,
        )

    safe_scenario = scenario_id.lower()
    return _save_validation_figure(
        figure,
        f"validation_cusum_trace_{safe_scenario}_rep_{replication_index:03d}.png",
    )


def plot_validation_precision(candidate_metrics: pd.DataFrame) -> str:
    candidates = _candidate_order(candidate_metrics)
    data = candidate_metrics.set_index("candidate_id").loc[candidates].reset_index()
    x = np.arange(len(data))
    mean = pd.to_numeric(data["precision"], errors="coerce").to_numpy()
    lower = pd.to_numeric(data["precision_ci95_lower"], errors="coerce").to_numpy()
    upper = pd.to_numeric(data["precision_ci95_upper"], errors="coerce").to_numpy()
    valid = np.isfinite(mean) & np.isfinite(lower) & np.isfinite(upper)

    figure, axis = plt.subplots(figsize=(8, 5.5))
    axis.bar(x, mean, width=0.55)
    if valid.any():
        axis.errorbar(
            x[valid], mean[valid],
            yerr=np.vstack([
                np.maximum(0, mean[valid] - lower[valid]),
                np.maximum(0, upper[valid] - mean[valid]),
            ]),
            fmt="none", capsize=5,
        )
    axis.set_xticks(x)
    axis.set_xticklabels(data["candidate_id"])
    axis.set_ylim(0, 1.05)
    axis.set_ylabel("Replication-level precision")
    axis.set_title("CUSUM candidate precision (95% Wilson CI)")
    axis.grid(True, axis="y", alpha=0.3)
    return _save_validation_figure(figure, "validation_precision_comparison.png")


def plot_validation_false_alarms(candidate_metrics: pd.DataFrame) -> str:
    candidates = _candidate_order(candidate_metrics)
    data = candidate_metrics.set_index("candidate_id").loc[candidates].reset_index()
    x = np.arange(len(data))
    figure, axes = plt.subplots(1, 2, figsize=(12, 5.5))

    for axis, mean_col, lower_col, upper_col, title, ylabel in [
        (
            axes[0], "stable_false_alarm_proportion",
            "stable_false_alarm_ci95_lower", "stable_false_alarm_ci95_upper",
            "Stable replications with at least one evaluation alarm",
            "False-alarm proportion",
        ),
        (
            axes[1], "mean_stable_false_alarms_per_100_observations",
            "stable_false_alarms_per_100_ci95_lower", "stable_false_alarms_per_100_ci95_upper",
            "Stable evaluation alarms per 100 observations",
            "Mean false alarms per 100 residuals",
        ),
    ]:
        mean = pd.to_numeric(data[mean_col], errors="coerce").to_numpy()
        lower = pd.to_numeric(data[lower_col], errors="coerce").to_numpy()
        upper = pd.to_numeric(data[upper_col], errors="coerce").to_numpy()
        valid = np.isfinite(mean)
        axis.bar(x, mean, width=0.55)
        ci_valid = valid & np.isfinite(lower) & np.isfinite(upper)
        if ci_valid.any():
            axis.errorbar(
                x[ci_valid], mean[ci_valid],
                yerr=np.vstack([
                    np.maximum(0, mean[ci_valid] - lower[ci_valid]),
                    np.maximum(0, upper[ci_valid] - mean[ci_valid]),
                ]),
                fmt="none", capsize=5,
            )
        axis.set_xticks(x)
        axis.set_xticklabels(data["candidate_id"])
        axis.set_title(title)
        axis.set_ylabel(ylabel)
        axis.grid(True, axis="y", alpha=0.3)

    figure.suptitle("Stable-condition false-alarm performance")
    return _save_validation_figure(figure, "validation_stable_false_alarm_comparison.png")


def plot_validation_repeated_alarms(candidate_metrics: pd.DataFrame) -> str:
    candidates = _candidate_order(candidate_metrics)
    data = candidate_metrics.set_index("candidate_id").loc[candidates].reset_index()
    x = np.arange(len(data))
    mean = pd.to_numeric(data["mean_repeated_alarms_per_drift_replication"], errors="coerce").to_numpy()
    lower = pd.to_numeric(data["repeated_alarms_ci95_lower"], errors="coerce").to_numpy()
    upper = pd.to_numeric(data["repeated_alarms_ci95_upper"], errors="coerce").to_numpy()
    valid = np.isfinite(mean)

    figure, axis = plt.subplots(figsize=(8, 5.5))
    axis.bar(x, mean, width=0.55)
    ci_valid = valid & np.isfinite(lower) & np.isfinite(upper)
    if ci_valid.any():
        axis.errorbar(
            x[ci_valid], mean[ci_valid],
            yerr=np.vstack([
                np.maximum(0, mean[ci_valid] - lower[ci_valid]),
                np.maximum(0, upper[ci_valid] - mean[ci_valid]),
            ]),
            fmt="none", capsize=5,
        )
    axis.set_xticks(x)
    axis.set_xticklabels(data["candidate_id"])
    axis.set_ylabel("Mean repeated alarms per drift replication")
    axis.set_title("Repeated alarms after first correct-direction detection")
    axis.grid(True, axis="y", alpha=0.3)
    return _save_validation_figure(figure, "validation_repeated_alarm_comparison.png")


def plot_validation_kh_sensitivity(
    calibration_drift: pd.DataFrame,
    calibration_replay: pd.DataFrame,
) -> str:


    required_drift = {"K", "H", "scenario_id", "detection_rate", "mean_delay_detected_only"}
    required_replay = {"K", "H", "scenario_id", "phase", "alarm_rate_per_100"}
    if not required_drift.issubset(calibration_drift.columns):
        raise ValueError(f"Calibration drift file missing: {sorted(required_drift - set(calibration_drift.columns))}")
    if not required_replay.issubset(calibration_replay.columns):
        raise ValueError(f"Calibration replay file missing: {sorted(required_replay - set(calibration_replay.columns))}")

    drift = calibration_drift.copy()
    drift = drift[drift["scenario_id"].astype(str) != "STABLE_BASELINE"]
    drift["detection_rate"] = pd.to_numeric(drift["detection_rate"], errors="coerce")
    drift["mean_delay_detected_only"] = pd.to_numeric(drift["mean_delay_detected_only"], errors="coerce")
    detection = drift.groupby(["H", "K"], as_index=False).agg(
        mean_detection_rate=("detection_rate", "mean"),
        mean_detection_delay=("mean_delay_detected_only", "mean"),
    )

    stable = calibration_replay[
        (calibration_replay["scenario_id"].astype(str) == "STABLE_BASELINE")
        & (calibration_replay["phase"].astype(str).str.upper() == "EVALUATION")
    ].copy()
    stable["alarm_rate_per_100"] = pd.to_numeric(stable["alarm_rate_per_100"], errors="coerce")
    stable_summary = stable.groupby(["H", "K"], as_index=False).agg(
        stable_false_alarms_per_100=("alarm_rate_per_100", "mean")
    )

    merged = detection.merge(stable_summary, on=["H", "K"], how="left")
    metrics = [
        ("mean_detection_rate", "Mean detection rate across six drift conditions", 0, 1, "Detection rate"),
        ("mean_detection_delay", "Mean detection index among detected pilot replications", None, None, "Mean detection index"),
        ("stable_false_alarms_per_100", "Stable evaluation false alarms per 100 observations", None, None, "False alarms per 100"),
    ]

    figure, axes = plt.subplots(1, 3, figsize=(18, 6))
    for axis, (column, title, vmin, vmax, colorbar_label) in zip(axes, metrics):
        pivot = merged.pivot(index="H", columns="K", values=column).sort_index().sort_index(axis=1)
        values = pivot.to_numpy(dtype=float)
        image = axis.imshow(
            values, origin="lower", aspect="auto", vmin=vmin, vmax=vmax,
        )
        axis.set_xticks(np.arange(len(pivot.columns)))
        axis.set_xticklabels([f"{value:g}" for value in pivot.columns], rotation=45)
        axis.set_yticks(np.arange(len(pivot.index)))
        axis.set_yticklabels([f"{value:g}" for value in pivot.index])
        axis.set_xlabel("K")
        axis.set_ylabel("H")
        axis.set_title(title)
        figure.colorbar(image, ax=axis, label=colorbar_label)

    figure.suptitle(
        "Exploratory K/H calibration sensitivity (pilot data; 3 replications per condition)"
    )
    return _save_validation_figure(figure, "validation_kh_calibration_sensitivity.png")


def generate_validation_plots() -> list[str]:


    VALIDATION_PLOT_DIR.mkdir(parents=True, exist_ok=True)
    inputs = _load_validation_plot_inputs()
    scenario_metrics = inputs["scenario_metrics"]
    candidate_metrics = inputs["candidate_metrics"]
    classifications = inputs["replication_classifications"]
    residuals = inputs["residuals"]
    alarms = inputs["alarms"]
    audit = inputs["audit"]

    generated: list[str] = []
    generated.append(plot_validation_detection_delay(scenario_metrics))
    generated.append(plot_validation_detection_rate(scenario_metrics))
    generated.append(plot_validation_delay_distributions(classifications))
    generated.append(plot_validation_precision(candidate_metrics))
    generated.append(plot_validation_false_alarms(candidate_metrics))
    generated.append(plot_validation_repeated_alarms(candidate_metrics))



    c1 = candidate_metrics[
        candidate_metrics["candidate_id"].astype(str).str.startswith("C1")
    ]
    if c1.empty:
        raise ValueError("C1 candidate not found; cannot select representative traces.")
    c1 = c1.iloc[0]
    k, h = float(c1["K"]), float(c1["H"])

    trace_cases = [
        ("STABLE_BASELINE", 0),
        ("POSITIVE_DRIFT_20", 0),
        ("NEGATIVE_DRIFT_20", 0),
    ]
    for scenario_id, replication_index in trace_cases:
        selected = residuals[
            (residuals["scenario_id"].astype(str) == scenario_id)
            & (pd.to_numeric(residuals["replication_index"], errors="coerce") == replication_index)
            & (residuals["phase"].astype(str).str.upper() == "EVALUATION")
        ].copy()
        if selected.empty:
            raise ValueError(f"No residuals for representative trace {scenario_id}, replication {replication_index}.")
        generated.append(plot_validation_cusum_trace(
            selected, alarms, audit, "C1_K1_H4", scenario_id,
            replication_index, k, h,
        ))

    if "calibration_drift" in inputs and "calibration_replay" in inputs:
        generated.append(plot_validation_kh_sensitivity(
            inputs["calibration_drift"], inputs["calibration_replay"]
        ))
    else:
        print("Calibration CSVs unavailable; K/H sensitivity plot skipped.")

    print("\nD1 validation plots generated:")
    for path in generated:
        print(f"  {path}")
    print(f"Total figures: {len(generated)}")
    return generated


if __name__ == "__main__":
    generate_validation_plots()
