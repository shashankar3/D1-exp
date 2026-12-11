


























from __future__ import annotations

import argparse
import contextlib
import csv
import logging
import sys
import traceback

from datetime import datetime, timezone
from typing import Any

from pathlib import Path





config = None
generate_scenarios = None
run_replication = None
evaluate_all_replications = None
aggregate_scenario_results = None
save_replication_outputs = None
save_experiment_outputs = None
save_scenario_configuration = None
generate_all_plots = None


def _load_runtime_dependencies() -> None:

    global config
    global generate_scenarios, run_replication
    global evaluate_all_replications, aggregate_scenario_results
    global save_replication_outputs, save_experiment_outputs
    global save_scenario_configuration, generate_all_plots

    from experiments.D1 import config as d1_config

    from experiments.D1.common.scenario_generator import (
        generate_scenarios as scenario_generator,
    )

    from experiments.D1.common.replication_controller import (
        run_replication as replication_runner,
    )

    from experiments.D1.common.drift_evaluator import (
        evaluate_all_replications as evaluate_replications,
        aggregate_scenario_results as aggregate_results,
    )

    from experiments.D1.common.reporting import (
        save_replication_outputs as save_replication,
        save_experiment_outputs as save_experiment,
        save_scenario_configuration as save_scenarios,
    )

    from experiments.D1.common.plotting import (
        generate_all_plots as generate_plots,
    )

    config = d1_config
    generate_scenarios = scenario_generator
    run_replication = replication_runner
    evaluate_all_replications = evaluate_replications
    aggregate_scenario_results = aggregate_results
    save_replication_outputs = save_replication
    save_experiment_outputs = save_experiment
    save_scenario_configuration = save_scenarios
    generate_all_plots = generate_plots






def log(message: str = "") -> None:

    print(message, flush=True)






def configure_run_directories(
    pilot: bool,
) -> Any:






    if pilot:
        output_root = (
            config.EXPERIMENT_DIR
            / "results"
            / "pilot"
        )
    else:
        output_root = (
            config.EXPERIMENT_DIR
            / "results"
        )

    config.OUTPUT_DIR = output_root
    config.CURRENT_RUN_TYPE = "INTEGRATION PILOT" if pilot else "MAIN EXPERIMENT"
    config.CURRENT_REPLICATIONS_PER_SCENARIO = (
        config.PILOT_REPLICATIONS if pilot else config.NUM_REPLICATIONS
    )
    config.CURRENT_EXPECTED_RUNS = (
        config.EXPECTED_SCENARIO_COUNT
        * config.CURRENT_REPLICATIONS_PER_SCENARIO
    )
    config.RAW_DIR = output_root / "raw"
    config.AGGREGATED_DIR = output_root / "aggregated"
    config.PLOTS_DIR = output_root / "plots"
    config.PLOT_DIR = config.PLOTS_DIR
    config.AUDIT_DIR = output_root / "audit"

    config.create_output_directories()

    return output_root






def _scenario_description(scenario) -> str:
    data = scenario.to_dict()

    return (
        f"{data['scenario_id']} | "
        f"type={data['scenario_type']} | "
        f"variability={data['variability_level']} | "
        f"drift={data['drift_fraction']:+.0%}"
    )


def _print_replication_summary(
    replication: dict[str, Any],
    metrics: dict[str, Any],
) -> None:

    log(
        f"Status: {replication.get('status')}"
    )

    log(
        "Eligible observations: "
        f"pre={replication.get('pre_drift_observations', 0)}, "
        f"evaluation={replication.get('post_drift_observations', 0)}"
    )

    if metrics.get("has_drift"):
        log(
            f"Detected: {metrics.get('detected')} | "
            f"Missed: {metrics.get('missed')} | "
            f"Delay: {metrics.get('detection_delay_observations')}"
        )

    log(
        f"False alarms: {metrics.get('false_alarm_count', 0)}"
    )

    log(
        f"Total alarms: {metrics.get('total_alarm_count', 0)}"
    )

    if metrics.get("estimated_drift_magnitude_percent") is not None:
        log(
            "Estimated drift magnitude: "
            f"{metrics['estimated_drift_magnitude_percent']:.3f}%"
        )


def _format_metric(
    value: Any,
    decimals: int = 3,
) -> str:

    if value is None:
        return "N/A"

    try:
        return f"{float(value):.{decimals}f}"
    except (TypeError, ValueError):
        return str(value)






def save_failed_runs(
    failed_runs: list[dict],
) -> str:


    filepath = (
        config.AUDIT_DIR
        / "d1_failed_replications.csv"
    )

    filepath.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    fieldnames = [
        "scenario_id",
        "scenario_index",
        "replication_index",
        "exception_type",
        "exception_message",
        "traceback",
        "failed_at_utc",
    ]

    with filepath.open(
        "w",
        newline="",
        encoding="utf-8",
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fieldnames,
        )

        writer.writeheader()

        for row in failed_runs:
            writer.writerow(
                {
                    key: row.get(key)
                    for key in fieldnames
                }
            )

    return str(filepath)






def validate_scenario_plan(
    scenarios: list,
) -> None:










    expected_count = int(
        getattr(
            config,
            "EXPECTED_SCENARIO_COUNT",
            7,
        )
    )

    if len(scenarios) != expected_count:
        raise RuntimeError(
            "Scenario plan does not match the locked D1 design. "
            f"Expected {expected_count} scenarios, "
            f"but scenario_generator returned {len(scenarios)}. "
            "Check that the seven-condition scenario_generator.py "
            "replacement is installed."
        )

    scenario_ids = [
        scenario.scenario_id
        for scenario in scenarios
    ]

    if len(scenario_ids) != len(set(scenario_ids)):
        raise RuntimeError(
            "Scenario IDs must be unique."
        )

    stable_scenarios = [
        scenario
        for scenario in scenarios
        if scenario.drift_fraction == 0
    ]

    positive_scenarios = [
        scenario
        for scenario in scenarios
        if scenario.drift_fraction > 0
    ]

    negative_scenarios = [
        scenario
        for scenario in scenarios
        if scenario.drift_fraction < 0
    ]

    if len(stable_scenarios) != 1:
        raise RuntimeError(
            "D1 must contain exactly one stable baseline condition."
        )

    if len(positive_scenarios) != 3:
        raise RuntimeError(
            "D1 must contain exactly three positive-drift conditions."
        )

    if len(negative_scenarios) != 3:
        raise RuntimeError(
            "D1 must contain exactly three negative-drift conditions."
        )

    expected_magnitudes = {
        round(float(value), 8)
        for value in config.DRIFT_MAGNITUDES
    }

    actual_positive = {
        round(abs(float(scenario.drift_fraction)), 8)
        for scenario in positive_scenarios
    }

    actual_negative = {
        round(abs(float(scenario.drift_fraction)), 8)
        for scenario in negative_scenarios
    }

    if actual_positive != expected_magnitudes:
        raise RuntimeError(
            "Positive drift magnitudes do not match config."
        )

    if actual_negative != expected_magnitudes:
        raise RuntimeError(
            "Negative drift magnitudes do not match config."
        )

    stable = stable_scenarios[0]

    if (
        stable.processing_time_std
        != config.ORIGINAL_PROCESSING_TIME_STD
    ):
        raise RuntimeError(
            "Stable baseline must use the original processing-time "
            "standard deviation."
        )






def execute_experiment(
    replications_per_scenario: int,
    pilot: bool,
) -> None:

    start_time = datetime.now(timezone.utc)

    run_type = (
        "INTEGRATION PILOT"
        if pilot
        else "MAIN EXPERIMENT"
    )

    log("=" * 76)
    log("D1 — TIMING CUSUM EXPERIMENT")
    log(f"RUN TYPE: {run_type}")
    log("=" * 76)

    log(f"Started UTC: {start_time.isoformat()}")
    log(f"Experiment: {config.EXPERIMENT_NAME}")
    log(f"Version: {config.EXPERIMENT_VERSION}")
    log(f"Base seed: {config.BASE_RANDOM_SEED}")
    log(
        f"Replications per scenario: "
        f"{replications_per_scenario}"
    )
    log(f"Training time: {config.TRAINING_TIME}")

    log(
        "Pre-drift eligible observations: "
        f"{config.PRE_DRIFT_ELIGIBLE_OBSERVATIONS}"
    )

    log(
        "Evaluation eligible observations: "
        f"{config.POST_DRIFT_ELIGIBLE_OBSERVATIONS}"
    )

    log(f"Target transition: {config.TARGET_TRANSITION}")
    log(f"CUSUM K: {config.CUSUM_REFERENCE_VALUE}")
    log(f"CUSUM H: {config.CUSUM_THRESHOLD}")

    if pilot:
        log()
        log(
            "NOTE: This is an integration pilot using the current "
            "K/H values. It is not the separate K/H calibration study."
        )





    scenarios = generate_scenarios()

    validate_scenario_plan(scenarios)

    total_runs = (
        len(scenarios)
        * replications_per_scenario
    )

    log()
    log("-" * 76)
    log("LOCKED SCENARIO PLAN")
    log("-" * 76)

    for index, scenario in enumerate(scenarios, start=1):
        log(
            f"{index:02d}. {_scenario_description(scenario)}"
        )

    log()
    log(f"Total scenarios: {len(scenarios)}")
    log(f"Total planned replications: {total_runs}")

    scenario_config_path = save_scenario_configuration(
        scenarios
    )

    log(
        f"Scenario configuration saved: "
        f"{scenario_config_path}"
    )





    all_replications: list[dict] = []
    failed_runs: list[dict] = []

    attempted = 0
    completed = 0
    incomplete = 0
    failed = 0
    interrupted = False

    for scenario_index, scenario in enumerate(scenarios):
        if interrupted:
            break

        log()
        log("=" * 76)
        log(
            f"SCENARIO {scenario_index + 1}/{len(scenarios)}: "
            f"{_scenario_description(scenario)}"
        )
        log("=" * 76)

        for replication_index in range(
            replications_per_scenario
        ):
            attempted += 1

            log()
            log("-" * 76)
            log(
                f"REPLICATION {replication_index + 1}/"
                f"{replications_per_scenario} "
                f"| Overall {attempted}/{total_runs}"
            )
            log("-" * 76)

            replication_start = datetime.now(timezone.utc)

            try:
                replication = run_replication(
                    scenario=scenario,
                    scenario_index=scenario_index,
                    replication_index=replication_index,
                    base_seed=config.BASE_RANDOM_SEED,
                )


                metrics = evaluate_all_replications(
                    [replication]
                )[0]




                save_replication_outputs(
                    replication=replication,
                    replication_metrics=metrics,
                )

                all_replications.append(replication)

                status = str(
                    replication.get("status", "")
                ).upper()

                if status == "COMPLETED":
                    completed += 1
                else:
                    incomplete += 1

                _print_replication_summary(
                    replication,
                    metrics,
                )

            except KeyboardInterrupt:
                interrupted = True
                failed += 1

                error_traceback = traceback.format_exc()

                log("REPLICATION INTERRUPTED BY USER")
                log(error_traceback)

                failed_runs.append(
                    {
                        "scenario_id": scenario.scenario_id,
                        "scenario_index": scenario_index,
                        "replication_index": replication_index,
                        "exception_type": "KeyboardInterrupt",
                        "exception_message": "Execution interrupted by user.",
                        "traceback": error_traceback,
                        "failed_at_utc": datetime.now(
                            timezone.utc
                        ).isoformat(),
                    }
                )

            except Exception as error:
                failed += 1

                error_traceback = traceback.format_exc()

                log("REPLICATION FAILED")
                log(error_traceback)

                failed_runs.append(
                    {
                        "scenario_id": scenario.scenario_id,
                        "scenario_index": scenario_index,
                        "replication_index": replication_index,
                        "exception_type": type(error).__name__,
                        "exception_message": str(error),
                        "traceback": error_traceback,
                        "failed_at_utc": datetime.now(
                            timezone.utc
                        ).isoformat(),
                    }
                )



            elapsed = (
                datetime.now(timezone.utc)
                - replication_start
            ).total_seconds()

            log(
                f"Replication attempt runtime: "
                f"{elapsed:.2f} seconds"
            )

            if interrupted:
                break





    log()
    log("=" * 76)
    log("EXPERIMENT-LEVEL EVALUATION")
    log("=" * 76)

    replication_metrics = evaluate_all_replications(
        all_replications
    )

    aggregated_metrics = aggregate_scenario_results(
        replication_metrics
    )





    output_paths = save_experiment_outputs(
        replications=all_replications,
        replication_metrics=replication_metrics,
        aggregated_metrics=aggregated_metrics,
        sensitivity_results=None,
    )

    failed_runs_path = save_failed_runs(
        failed_runs
    )

    output_paths["failed_replications"] = (
        failed_runs_path
    )





    log()
    log("=" * 76)
    log("PLOT GENERATION")
    log("=" * 76)

    generated_plots: list[str] = []

    try:
        generated_plots = generate_all_plots(
            replications=all_replications,
            replication_metrics=replication_metrics,
            aggregated_metrics=aggregated_metrics,
            sensitivity_results=None,
        )

        for plot_path in generated_plots:
            log(f"Plot saved: {plot_path}")

        if not generated_plots:
            log(
                "No plots were generated. Check whether the available "
                "replication records contain the required data."
            )

    except Exception:
        log("PLOT GENERATION FAILED")
        log(traceback.format_exc())





    end_time = datetime.now(timezone.utc)

    runtime_seconds = (
        end_time - start_time
    ).total_seconds()

    log()
    log("=" * 76)
    log("D1 EXPERIMENT SUMMARY")
    log("=" * 76)

    log(f"Run type: {run_type}")
    log(f"Scenarios planned: {len(scenarios)}")
    log(f"Replications planned: {total_runs}")
    log(f"Replications attempted: {attempted}")
    log(f"Completed: {completed}")
    log(f"Incomplete: {incomplete}")
    log(f"Failed: {failed}")
    log(f"Interrupted: {interrupted}")
    log(f"Runtime: {runtime_seconds:.2f} seconds")

    log()
    log("SCENARIO-LEVEL RESULTS")
    log("-" * 76)

    for row in aggregated_metrics:

        log(
            f"\nScenario: {row.get('scenario_id')}"
        )

        log(
            f"Drift: {row.get('drift_direction')} "
            f"{_format_metric(row.get('drift_magnitude_percent'), 1)}%"
        )

        log(
            f"Replications: {row.get('replications')} | "
            f"Completed: {row.get('completed_replications')} | "
            f"Incomplete: {row.get('incomplete_replications')}"
        )

        if row.get("drift_fraction", 0) != 0:
            log(
                f"Detection rate: "
                f"{_format_metric(row.get('detection_rate'))}"
            )

            log(
                f"Miss rate: "
                f"{_format_metric(row.get('miss_rate'))}"
            )

            log(
                "Mean detection delay: "
                f"{_format_metric(row.get('mean_detection_delay_observations'))} "
                "eligible residuals"
            )

        log(
            "False-alarm proportion: "
            f"{_format_metric(row.get('false_alarm_proportion'))}"
        )

        log(
            "False alarms per 100 observations: "
            f"{_format_metric(row.get('mean_false_alarms_per_100_observations'))}"
        )

    log()
    log("OUTPUT FILES")
    log("-" * 76)

    for name, path in output_paths.items():
        log(f"{name}: {path}")

    log()
    log(f"Plots generated: {len(generated_plots)}")
    log(f"Finished UTC: {end_time.isoformat()}")
    log("=" * 76)
    log("D1 EXPERIMENT FINISHED")
    log("=" * 76)

    if failed > 0:
        log(
            "WARNING: One or more replication attempts failed. "
            "Inspect d1_failed_replications.csv before interpreting "
            "the experiment results."
        )

    if incomplete > 0:
        log(
            "WARNING: One or more replications did not reach the "
            "required observation target. Inspect their individual "
            "replication summaries."
        )

    if attempted != total_runs and not interrupted:
        log(
            "WARNING: Attempted run count differs from the planned "
            "run count."
        )

    if interrupted:
        log(
            "WARNING: This is a partial experiment. Completed "
            "replications have been exported, but the planned run "
            "count was not reached."
        )

    return interrupted






def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the D1 Timing CUSUM experiment."
    )

    parser.add_argument(
        "--pilot",
        action="store_true",
        help=(
            "Run the smaller integration pilot using "
            "PILOT_REPLICATIONS per scenario. "
            "Outputs are saved separately under results/pilot/."
        ),
    )

    return parser.parse_args()


def main() -> int:




    args = parse_arguments()
    pilot_requested = args.pilot

    experiment_dir = Path(__file__).resolve().parent
    output_root = (
        experiment_dir / "results" / "pilot"
        if pilot_requested
        else experiment_dir / "results"
    )



    output_root.mkdir(parents=True, exist_ok=True)
    output_file = output_root / "output.txt"

    exit_code = 0
    root_logger = logging.getLogger()
    original_handler_streams: dict[logging.Handler, Any] = {}

    with output_file.open(
        "w",
        encoding="utf-8",
        buffering=1,
    ) as log_file:
        try:
            with contextlib.redirect_stdout(log_file), \
                 contextlib.redirect_stderr(log_file):

                log("=" * 76)
                log("D1 EXECUTION LOG")
                log(f"Output file: {output_file}")
                log(
                    "Run type: "
                    f"{'INTEGRATION PILOT' if pilot_requested else 'MAIN EXPERIMENT'}"
                )
                log("=" * 76)

                try:



                    for handler in root_logger.handlers:
                        if (
                            isinstance(handler, logging.StreamHandler)
                            and not isinstance(handler, logging.FileHandler)
                        ):
                            original_handler_streams[handler] = handler.stream
                            handler.setStream(log_file)



                    _load_runtime_dependencies()


                    for handler in root_logger.handlers:
                        if (
                            isinstance(handler, logging.StreamHandler)
                            and not isinstance(handler, logging.FileHandler)
                            and handler not in original_handler_streams
                        ):
                            original_handler_streams[handler] = handler.stream
                            handler.setStream(log_file)


                    configure_run_directories(pilot=pilot_requested)

                    replications_per_scenario = (
                        config.PILOT_REPLICATIONS
                        if pilot_requested
                        else config.NUM_REPLICATIONS
                    )

                    interrupted = execute_experiment(
                        replications_per_scenario=replications_per_scenario,
                        pilot=pilot_requested,
                    )

                    if interrupted:
                        exit_code = 130

                except KeyboardInterrupt:
                    exit_code = 130
                    log()
                    log("=" * 76)
                    log("EXPERIMENT INTERRUPTED BY USER")
                    log("=" * 76)
                    traceback.print_exc(file=log_file)
                    log_file.flush()

                except Exception:
                    exit_code = 1
                    log()
                    log("=" * 76)
                    log("FATAL EXPERIMENT ERROR")
                    log("=" * 76)
                    traceback.print_exc(file=log_file)
                    log_file.flush()

                finally:
                    for handler, original_stream in original_handler_streams.items():
                        try:
                            handler.setStream(original_stream)
                        except Exception:
                            pass

        finally:
            log_file.flush()

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
