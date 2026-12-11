


















TARGET_TRANSITION = (
    "PROCESSING",
    "IDLE",
)


def start_timing_monitoring_validation(
    digital_twin,
    reference_value=0.5,
    threshold=5.0,
    target_transition=TARGET_TRANSITION,
):

























    target_transition = tuple(
        str(state).upper()
        for state in target_transition
    )

    if len(target_transition) != 2:
        raise ValueError(
            "target_transition must contain exactly "
            "two state names."
        )

    if reference_value < 0:
        raise ValueError(
            "reference_value must be non-negative."
        )

    if threshold <= 0:
        raise ValueError(
            "threshold must be greater than zero."
        )

    manager = digital_twin.adaptation_manager

    if target_transition not in manager.ADAPTIVE_TRANSITIONS:
        raise ValueError(
            f"Unsupported timing-monitoring transition: "
            f"{target_transition}"
        )

    if target_transition not in manager.drift_detectors:
        raise RuntimeError(
            f"No CUSUM detector exists for "
            f"{target_transition}."
        )





    digital_twin.stop_rolling_prediction()





    digital_twin.behaviour_estimator.disable_sliding_window()

    digital_twin.event_receiver.disable_learning()





    digital_twin.event_receiver.enable_validation()





    manager.transition_drift_detector = None





    manager.transition_adaptation = None





    manager.set_adaptation_callback(None)

    manager.set_behaviour_adaptation_callback(None)





    for transition, detector in list(
        manager.drift_detectors.items()
    ):

        if transition != target_transition:





            manager.drift_detectors[transition] = None

            continue

        detector.reference_value = float(
            reference_value
        )

        detector.threshold = float(
            threshold
        )

        detector.reset()





    manager.reset()











    digital_twin.event_receiver.enable_adaptation()





    digital_twin.online_prediction_evaluator.reset()





    digital_twin.event_receiver.enable_rolling_prediction()

    digital_twin.mode = (
        "D1_TIMING_CUSUM_VALIDATION"
    )

    initial_prediction = (
        digital_twin.predict_next_transition()
    )

    return initial_prediction


def get_timing_monitoring_status(
    digital_twin,
    target_transition=TARGET_TRANSITION,
):




    target_transition = tuple(
        str(state).upper()
        for state in target_transition
    )

    manager = digital_twin.adaptation_manager

    detector = manager.drift_detectors.get(
        target_transition
    )

    if detector is None:
        detector_status = None
    else:
        detector_status = detector.get_state()

    return {
        "mode": digital_twin.get_mode(),

        "target_transition": target_transition,

        "learning_enabled": (
            digital_twin.event_receiver.learning_enabled
        ),

        "validation_enabled": (
            digital_twin.event_receiver.validation_enabled
        ),

        "rolling_prediction_enabled": (
            digital_twin.event_receiver.rolling_prediction_enabled
        ),

        "timing_monitoring_enabled": (
            manager.is_enabled()
            and detector is not None
        ),

        "categorical_transition_detection_enabled": (
            manager.transition_drift_detector is not None
        ),

        "transition_adaptation_enabled": (
            manager.transition_adaptation is not None
        ),

        "behaviour_adaptation_callback_enabled": (
            manager.behaviour_adaptation_callback is not None
        ),

        "adaptation_callback_enabled": (
            manager.adaptation_callback is not None
        ),

        "detector": detector_status,
    }
