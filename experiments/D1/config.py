



























from pathlib import Path






EXPERIMENT_DIR = Path(__file__).resolve().parent

COMMON_DIR = EXPERIMENT_DIR / "common"

OUTPUT_DIR = EXPERIMENT_DIR / "results"

RAW_DIR = OUTPUT_DIR / "raw"
AGGREGATED_DIR = OUTPUT_DIR / "aggregated"
PLOTS_DIR = OUTPUT_DIR / "plots"
AUDIT_DIR = OUTPUT_DIR / "audit"


PLOT_DIR = PLOTS_DIR






EXPERIMENT_NAME = "D1_Timing_CUSUM"

EXPERIMENT_VERSION = "2.0"

TARGET_TRANSITION = ("PROCESSING", "IDLE")







PROCESSING_TIME_MEAN = 10.0
ORIGINAL_PROCESSING_TIME_STD = 1.0



PROCESSING_TIME_STD = {
    "MEDIUM": ORIGINAL_PROCESSING_TIME_STD,
}

DEFAULT_VARIABILITY_LEVEL = "MEDIUM"


DRIFT_PER_JOB = 0.0



FAILURE_PROBABILITY = 0.0


RESPONSE_TIME_MEAN = 2.0
RESPONSE_TIME_STD = 0.4

REPAIR_TIME_MEAN = 3.0
REPAIR_TIME_STD = 0.5







TRAINING_TIME = 1000.0



PRE_DRIFT_ELIGIBLE_OBSERVATIONS = 100



POST_DRIFT_ELIGIBLE_OBSERVATIONS = 100





POST_DRIFT_CHECKPOINTS = ()









CUSUM_REFERENCE_VALUE = 0.5
CUSUM_THRESHOLD = 5.0

ORIGINAL_CUSUM_REFERENCE_VALUE = 0.5
ORIGINAL_CUSUM_THRESHOLD = 5.0







DRIFT_MAGNITUDES = (0.10, 0.20, 0.40)

DRIFT_DIRECTIONS = ("POSITIVE", "NEGATIVE")


STABLE_SCENARIO_ID = "STABLE_BASELINE"
STABLE_VARIABILITY_LEVEL = DEFAULT_VARIABILITY_LEVEL

EXPECTED_SCENARIO_COUNT = 7


NUM_REPLICATIONS = 20

EXPECTED_MAIN_RUNS = EXPECTED_SCENARIO_COUNT * NUM_REPLICATIONS



PILOT_REPLICATIONS = 3


BASE_RANDOM_SEED = 20261207


SEED_OFFSETS = {
    "system_a_behaviour": 101,
    "system_a_workstation": 211,
    "system_a_jobs": 307,
    "system_a_workers": 401,
    "system_b_markov": 503,
    "system_b_prediction": 601,
}







MAX_SIMULATION_TIME = 100000.0


MAX_PROCESSED_EVENTS = 2_000_000






DETECTION_EVALUATION_WINDOW = POST_DRIFT_ELIGIBLE_OBSERVATIONS

DETECTION_DELAY_UNIT = "ELIGIBLE_OBSERVATIONS"

RECORD_SIMULATION_TIME_DELAY = True



REQUIRE_CORRECT_STATE_PREDICTION = True



COUNT_REPEATED_ALARMS_IN_ALARM_BURDEN = True



RESET_CUSUM_AT_EVALUATION_START = True






ENABLE_ONLINE_LEARNING = False
ENABLE_SLIDING_WINDOW = False
ENABLE_ADAPTATION = False
ENABLE_TRANSITION_DRIFT_DETECTOR = False
ENABLE_TIMING_CUSUM = True






SAVE_RAW_RESULTS = True
SAVE_REPLICATION_METRICS = True
SAVE_AGGREGATED_RESULTS = True
SAVE_EVENT_AUDIT = True
SAVE_CUSUM_HISTORY = True
SAVE_GROUND_TRUTH = True
SAVE_PLOTS = True

PLOT_DPI = 300
PLOT_FORMAT = "png"






def validate_config() -> None:


    if TRAINING_TIME <= 0:
        raise ValueError("TRAINING_TIME must be positive.")

    if PRE_DRIFT_ELIGIBLE_OBSERVATIONS <= 0:
        raise ValueError(
            "PRE_DRIFT_ELIGIBLE_OBSERVATIONS must be positive."
        )

    if POST_DRIFT_ELIGIBLE_OBSERVATIONS <= 0:
        raise ValueError(
            "POST_DRIFT_ELIGIBLE_OBSERVATIONS must be positive."
        )

    if NUM_REPLICATIONS != 20:
        raise ValueError(
            "The agreed D1 design requires 20 replications "
            "per condition."
        )

    if EXPECTED_SCENARIO_COUNT != 7:
        raise ValueError(
            "The agreed D1 design requires exactly seven conditions."
        )

    if EXPECTED_MAIN_RUNS != 140:
        raise ValueError(
            "The agreed D1 design requires exactly 140 main runs."
        )

    if CUSUM_REFERENCE_VALUE < 0:
        raise ValueError(
            "CUSUM_REFERENCE_VALUE cannot be negative."
        )

    if CUSUM_THRESHOLD <= 0:
        raise ValueError(
            "CUSUM_THRESHOLD must be positive."
        )

    if MAX_SIMULATION_TIME <= TRAINING_TIME:
        raise ValueError(
            "MAX_SIMULATION_TIME must exceed TRAINING_TIME."
        )

    if MAX_PROCESSED_EVENTS <= 0:
        raise ValueError(
            "MAX_PROCESSED_EVENTS must be positive."
        )

    if TARGET_TRANSITION != ("PROCESSING", "IDLE"):
        raise ValueError(
            "D1 currently targets PROCESSING -> IDLE."
        )

    if ORIGINAL_PROCESSING_TIME_STD <= 0:
        raise ValueError(
            "ORIGINAL_PROCESSING_TIME_STD must be positive."
        )

    if not DRIFT_MAGNITUDES:
        raise ValueError("At least one drift magnitude is required.")

    for magnitude in DRIFT_MAGNITUDES:
        if not 0 < magnitude < 1:
            raise ValueError(
                f"Invalid drift magnitude: {magnitude}"
            )


def create_output_directories() -> None:


    for directory in (
        RAW_DIR,
        AGGREGATED_DIR,
        PLOTS_DIR,
        AUDIT_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)


validate_config()
