






















from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Literal

from experiments.D1 import config


VariabilityLevel = Literal["MEDIUM"]

ScenarioType = Literal[
    "STABLE",
    "POSITIVE_DRIFT",
    "NEGATIVE_DRIFT",
]


@dataclass(frozen=True)
class D1Scenario:


    scenario_id: str
    scenario_type: ScenarioType
    variability_level: VariabilityLevel

    processing_time_mean: float
    processing_time_std: float

    drift_fraction: float

    @property
    def drift_multiplier(self) -> float:

        return 1.0 + self.drift_fraction

    @property
    def has_drift(self) -> bool:
        return self.drift_fraction != 0.0

    @property
    def drift_direction(self) -> str:
        if self.drift_fraction > 0:
            return "POSITIVE"

        if self.drift_fraction < 0:
            return "NEGATIVE"

        return "NONE"

    @property
    def drift_magnitude_percent(self) -> float:
        return abs(self.drift_fraction) * 100.0

    def to_dict(self) -> dict:


        result = asdict(self)

        result.update({
            "drift_multiplier": self.drift_multiplier,
            "has_drift": self.has_drift,
            "drift_direction": self.drift_direction,
            "drift_magnitude_percent": (
                self.drift_magnitude_percent
            ),
        })

        return result






BASE_PROCESSING_TIME_MEAN = config.PROCESSING_TIME_MEAN

BASE_PROCESSING_TIME_STD = (
    config.ORIGINAL_PROCESSING_TIME_STD
)

BASE_VARIABILITY_LEVEL = (
    config.DEFAULT_VARIABILITY_LEVEL
)






def _create_scenario(
    scenario_id: str,
    scenario_type: ScenarioType,
    drift_fraction: float,
) -> D1Scenario:


    if drift_fraction <= -1.0:
        raise ValueError(
            "Drift fraction must be greater than -1.0."
        )

    if scenario_type == "STABLE" and drift_fraction != 0.0:
        raise ValueError(
            "Stable scenarios must have zero drift."
        )

    if (
        scenario_type == "POSITIVE_DRIFT"
        and drift_fraction <= 0.0
    ):
        raise ValueError(
            "Positive-drift scenarios require a positive "
            "drift fraction."
        )

    if (
        scenario_type == "NEGATIVE_DRIFT"
        and drift_fraction >= 0.0
    ):
        raise ValueError(
            "Negative-drift scenarios require a negative "
            "drift fraction."
        )

    return D1Scenario(
        scenario_id=scenario_id,
        scenario_type=scenario_type,
        variability_level=BASE_VARIABILITY_LEVEL,
        processing_time_mean=BASE_PROCESSING_TIME_MEAN,
        processing_time_std=BASE_PROCESSING_TIME_STD,
        drift_fraction=drift_fraction,
    )






def generate_scenarios() -> list[D1Scenario]:













    scenarios: list[D1Scenario] = []








    scenarios.append(
        _create_scenario(
            scenario_id=config.STABLE_SCENARIO_ID,
            scenario_type="STABLE",
            drift_fraction=0.0,
        )
    )





    for magnitude in config.DRIFT_MAGNITUDES:

        percentage = int(round(magnitude * 100))

        scenarios.append(
            _create_scenario(
                scenario_id=f"POSITIVE_DRIFT_{percentage}",
                scenario_type="POSITIVE_DRIFT",
                drift_fraction=magnitude,
            )
        )





    for magnitude in config.DRIFT_MAGNITUDES:

        percentage = int(round(magnitude * 100))

        scenarios.append(
            _create_scenario(
                scenario_id=f"NEGATIVE_DRIFT_{percentage}",
                scenario_type="NEGATIVE_DRIFT",
                drift_fraction=-magnitude,
            )
        )





    if len(scenarios) != config.EXPECTED_SCENARIO_COUNT:
        raise RuntimeError(
            "D1 scenario generator produced "
            f"{len(scenarios)} conditions; expected "
            f"{config.EXPECTED_SCENARIO_COUNT}."
        )

    scenario_ids = [
        scenario.scenario_id
        for scenario in scenarios
    ]

    if len(scenario_ids) != len(set(scenario_ids)):
        raise RuntimeError(
            "Duplicate scenario IDs were generated."
        )


    for scenario in scenarios:

        if (
            scenario.processing_time_mean
            != config.PROCESSING_TIME_MEAN
        ):
            raise RuntimeError(
                "Scenario processing-time mean differs "
                "from the original framework configuration."
            )

        if (
            scenario.processing_time_std
            != config.ORIGINAL_PROCESSING_TIME_STD
        ):
            raise RuntimeError(
                "Scenario processing-time variability differs "
                "from the original framework configuration."
            )

    return scenarios






def generate_d1_scenarios() -> list[D1Scenario]:

    return generate_scenarios()


def get_scenario_by_id(
    scenario_id: str,
) -> D1Scenario:


    for scenario in generate_scenarios():

        if scenario.scenario_id == scenario_id:
            return scenario

    raise KeyError(
        f"Unknown D1 scenario: {scenario_id}"
    )


def get_scenario_summary() -> list[dict]:


    return [
        scenario.to_dict()
        for scenario in generate_scenarios()
    ]
