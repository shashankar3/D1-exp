



















from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any

import numpy as np
import simpy

from system_a.models.workstation import Workstation
from system_a.simulation.behaviour_engine import BehaviourEngine
from system_a.simulation.job_generator import JobGenerator
from system_a.simulation.worker_generator import WorkerGenerator

from system_b.digital_twin import DigitalTwin

from experiments.D1 import config
from experiments.D1.common.scenario_generator import D1Scenario
from experiments.D1.common.timing_drift_injector import (
    TimingDriftInjector,
)


@dataclass
class D1ReplicationSystem:


    env: simpy.Environment
    digital_twin: DigitalTwin

    worker_generator: WorkerGenerator
    behaviour_engine: BehaviourEngine
    workstation: Workstation
    job_generator: JobGenerator

    drift_injector: TimingDriftInjector

    scenario: D1Scenario
    replication_index: int
    seed_map: dict[str, int]


def derive_replication_seeds(
    scenario_index: int,
    replication_index: int,
    base_seed: int | None = None,
) -> dict[str, int]:








    if scenario_index < 0:
        raise ValueError("scenario_index cannot be negative.")

    if replication_index < 0:
        raise ValueError("replication_index cannot be negative.")

    if base_seed is None:
        base_seed = config.BASE_RANDOM_SEED

    replication_seed = (
        int(base_seed)
        + scenario_index * 1_000_000
        + replication_index * 10_000
    )

    return {
        name: replication_seed + offset
        for name, offset in config.SEED_OFFSETS.items()
    }


def _seed_legacy_random_generators(
    seeds: dict[str, int],
) -> None:












    random.seed(seeds["system_a_behaviour"])



    np.random.seed(
        seeds["system_b_prediction"] % (2**32)
    )


def build_replication_system(
    scenario: D1Scenario,
    scenario_index: int,
    replication_index: int,
    base_seed: int | None = None,
) -> D1ReplicationSystem:







    seeds = derive_replication_seeds(
        scenario_index=scenario_index,
        replication_index=replication_index,
        base_seed=base_seed,
    )



    _seed_legacy_random_generators(seeds)





    env = simpy.Environment()








    digital_twin = DigitalTwin()





    worker_generator = WorkerGenerator(
        seed=seeds["system_a_workers"]
    )

    workers = worker_generator.get_workers()
    worker_profiles = worker_generator.get_worker_profiles()








    behaviour_engine = BehaviourEngine(
        processing_time_mean=scenario.processing_time_mean,
        processing_time_std=scenario.processing_time_std,


        drift_per_job=config.DRIFT_PER_JOB,


        failure_probability=config.FAILURE_PROBABILITY,

        response_time_mean=config.RESPONSE_TIME_MEAN,
        response_time_std=config.RESPONSE_TIME_STD,

        repair_time_mean=config.REPAIR_TIME_MEAN,
        repair_time_std=config.REPAIR_TIME_STD,

        worker_profiles=worker_profiles,
    )





    drift_injector = TimingDriftInjector(
        drift_fraction=scenario.drift_fraction
    )









    workstation = Workstation(
        env=env,
        workstation_id="WS_01",
        behaviour_engine=behaviour_engine,
        workers=workers,

        worker_job_limit_sampler=(
            worker_generator.sample_worker_job_limit
        ),

        event_receiver=digital_twin,


        rng=random.Random(
            seeds["system_a_workstation"]
        ),

        verbose=False,



        processing_duration_transformer=drift_injector,
    )








    job_generator = JobGenerator(
        env=env,
        workstation=workstation,
        min_interarrival_time=12.0,
        max_interarrival_time=24.0,
    )





    env.process(
        job_generator.generate_jobs()
    )

    return D1ReplicationSystem(
        env=env,
        digital_twin=digital_twin,

        worker_generator=worker_generator,
        behaviour_engine=behaviour_engine,
        workstation=workstation,
        job_generator=job_generator,

        drift_injector=drift_injector,

        scenario=scenario,
        replication_index=replication_index,
        seed_map=seeds,
    )


def get_replication_ground_truth(
    system: D1ReplicationSystem,
) -> dict[str, Any]:







    return {
        "scenario_id": system.scenario.scenario_id,
        "scenario_type": system.scenario.scenario_type,
        "drift_fraction": system.scenario.drift_fraction,
        "drift_multiplier": system.scenario.drift_multiplier,
        "variability_level": system.scenario.variability_level,
        "processing_time_mean": (
            system.scenario.processing_time_mean
        ),
        "processing_time_std": (
            system.scenario.processing_time_std
        ),
        "target_transition": config.TARGET_TRANSITION,
        "replication_index": system.replication_index,
        "seed_map": system.seed_map.copy(),
    }
