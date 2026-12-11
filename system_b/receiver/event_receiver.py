
from common_model.models.event_type import EventType
from common_model.models.machine_state import MachineState

from system_b.synchronizer.state_synchronizer import StateSynchronizer
from system_b.estimation.behaviour_estimator import BehaviourEstimator
from system_b.evaluation.prediction_validator import PredictionValidator
from system_b.evaluation.online_prediction_evaluator import (
    OnlinePredictionEvaluator,
)
from system_b.adaptation.adaptation_manager import AdaptationManager
from system_b.prediction.markov_chain import MarkovChain


class EventReceiver:















    STATE_TRANSITION_EVENTS = {
        EventType.JOB_START,
        EventType.SETUP_STARTED,
        EventType.JOB_COMPLETED,
        EventType.FAILURE_DETECTED,
        EventType.REPAIR_STARTED,
        EventType.REPAIR_COMPLETED,
    }

    def __init__(
        self,
        synchronizer: StateSynchronizer,
        behaviour_estimator: BehaviourEstimator,
        prediction_validator: PredictionValidator,
        online_prediction_evaluator: OnlinePredictionEvaluator,
        adaptation_manager: AdaptationManager,
        markov_chain: MarkovChain = None,
    ):

        self.synchronizer = synchronizer
        self.behaviour_estimator = behaviour_estimator
        self.prediction_validator = prediction_validator

        self.online_prediction_evaluator = (
            online_prediction_evaluator
        )

        self.adaptation_manager = adaptation_manager
        self.markov_chain = markov_chain


        self.learning_enabled = True


        self.validation_enabled = False


        self.prediction_callback = None
        self.rolling_prediction_enabled = False











        self.timing_cusum_job_filter = None


        self.received_events = 0
        self.state_transition_events = 0
        self.actual_state_transitions = 0
        self.transitions_with_active_prediction = 0
        self.transitions_without_active_prediction = 0
        self.correct_state_predictions = 0
        self.incorrect_state_predictions = 0
        self.drift_eligible_predictions = 0


        self.cusum_observations_applied = 0
        self.cusum_observations_excluded_by_job_filter = 0
        self.cusum_observations_without_detector = 0



        self.timing_monitoring_history = []





    def enable_learning(self):

        self.learning_enabled = True

    def disable_learning(self):

        self.learning_enabled = False





    def enable_validation(self):

        self.validation_enabled = True

    def disable_validation(self):

        self.validation_enabled = False





    def enable_adaptation(self):
        self.adaptation_manager.enable()

    def disable_adaptation(self):
        self.adaptation_manager.disable()





    def set_prediction_callback(self, callback):
        self.prediction_callback = callback

    def enable_rolling_prediction(self):
        self.rolling_prediction_enabled = True

    def disable_rolling_prediction(self):
        self.rolling_prediction_enabled = False





    def set_timing_cusum_job_filter(self, callback=None):











        if callback is not None and not callable(callback):
            raise TypeError(
                "timing CUSUM job filter must be callable or None."
            )

        self.timing_cusum_job_filter = callback

    def _is_cusum_job_permitted(self, job_id):








        if self.timing_cusum_job_filter is None:
            return True

        return bool(
            self.timing_cusum_job_filter(job_id)
        )





    def is_state_transition_event(self, event):
        return event.event_type in self.STATE_TRANSITION_EVENTS





    def state_from_event(self, event):

        event_type = event.event_type


        if event_type == EventType.JOB_START:
            return MachineState.PROCESSING


        if event_type == EventType.SETUP_STARTED:
            return MachineState.SETUP


        if event_type == EventType.SETUP_COMPLETED:
            return self.synchronizer.state.machine_state


        if event_type == EventType.JOB_COMPLETED:
            return MachineState.IDLE


        if event_type == EventType.FAILURE_DETECTED:
            return MachineState.FAULTED


        if event_type == EventType.REPAIR_STARTED:
            return MachineState.REPAIR


        if event_type == EventType.REPAIR_COMPLETED:

            if self.synchronizer.pre_failure_state is not None:
                return self.synchronizer.pre_failure_state

            return self.synchronizer.state.machine_state

        if event_type in {
            EventType.MACHINE_CYCLE_STARTED,
            EventType.MACHINE_CYCLE_COMPLETED,
        }:
            return None

        return None





    def is_actual_state_transition(
        self,
        previous_state,
        new_state,
    ):

        if new_state is None:
            return False

        if previous_state is None:
            return True

        return previous_state != new_state





    @staticmethod
    def _detector_snapshot(detector):

        if detector is None:
            return None

        if hasattr(detector, "get_state"):
            return dict(detector.get_state())

        return {
            "positive_cusum": getattr(
                detector,
                "positive_cusum",
                None,
            ),
            "negative_cusum": getattr(
                detector,
                "negative_cusum",
                None,
            ),
            "observed_errors": getattr(
                detector,
                "observed_errors",
                None,
            ),
            "detected_drifts": getattr(
                detector,
                "detected_drifts",
                None,
            ),
            "last_drift_direction": getattr(
                detector,
                "last_drift_direction",
                None,
            ),
        }

    @staticmethod
    def _calculate_cusum_alarm_state(
        cusum_before,
        timing_error,
        drift_direction,
    ):








        if not cusum_before:
            return None

        reference_value = cusum_before.get("reference_value")
        threshold = cusum_before.get("threshold")

        if reference_value is None or threshold is None:
            return None

        previous_positive = cusum_before.get("positive_cusum")
        previous_negative = cusum_before.get("negative_cusum")

        if previous_positive is None or previous_negative is None:
            return None

        error = float(timing_error)
        reference_value = float(reference_value)
        threshold = float(threshold)

        crossing_positive = max(
            0.0,
            float(previous_positive) + error - reference_value,
        )
        crossing_negative = min(
            0.0,
            float(previous_negative) + error + reference_value,
        )

        direction = (
            str(drift_direction).upper()
            if drift_direction is not None
            else None
        )

        if direction == "POSITIVE":
            crossed_value = crossing_positive
        elif direction == "NEGATIVE":
            crossed_value = crossing_negative
        else:
            crossed_value = None

        return {
            "direction": direction,
            "positive_cusum_at_crossing": crossing_positive,
            "negative_cusum_at_crossing": crossing_negative,
            "crossed_cusum_value": crossed_value,
            "threshold": threshold,
            "reference_value": reference_value,
            "timing_error": error,
        }

    def get_timing_monitoring_history(self):








        return [
            dict(record)
            for record in self.timing_monitoring_history
        ]

    def get_cusum_applied_history(self):


        return [
            dict(record)
            for record in self.timing_monitoring_history
            if record.get("cusum_applied", False)
        ]

    def get_cusum_excluded_history(self):


        return [
            dict(record)
            for record in self.timing_monitoring_history
            if (
                record.get("exclusion_reason")
                == "JOB_NOT_DRIFT_AFFECTED"
            )
        ]

    def get_event_audit_summary(self):

        return {
            "received_events": self.received_events,
            "state_transition_events": (
                self.state_transition_events
            ),
            "actual_state_transitions": (
                self.actual_state_transitions
            ),
            "transitions_with_active_prediction": (
                self.transitions_with_active_prediction
            ),
            "transitions_without_active_prediction": (
                self.transitions_without_active_prediction
            ),
            "correct_state_predictions": (
                self.correct_state_predictions
            ),
            "incorrect_state_predictions": (
                self.incorrect_state_predictions
            ),
            "drift_eligible_predictions": (
                self.drift_eligible_predictions
            ),
            "timing_monitoring_records": (
                len(self.timing_monitoring_history)
            ),
            "cusum_observations_applied": (
                self.cusum_observations_applied
            ),
            "cusum_observations_excluded_by_job_filter": (
                self.cusum_observations_excluded_by_job_filter
            ),
            "cusum_observations_without_detector": (
                self.cusum_observations_without_detector
            ),
        }





    def _create_timing_monitoring_record(
        self,
        event,
        validation_result,
        transition,
        detector,
        cusum_before,
        cusum_after,
        adaptation_result,
        cusum_applied,
        exclusion_reason=None,
        cusum_alarm_state=None,
    ):

        drift_detected = bool(
            adaptation_result
            and adaptation_result.get(
                "drift_detected",
                False,
            )
        )

        drift_direction = (
            adaptation_result.get("drift_direction")
            if adaptation_result is not None
            else None
        )

        return {
            "timestamp": float(event.timestamp),
            "event_type": event.event_type.name,
            "job_id": event.job_id,
            "current_state": validation_result["current_state"],
            "next_state": validation_result["actual_state"],
            "transition": transition,
            "prediction_number": (
                validation_result["prediction_number"]
            ),
            "predicted_time": (
                validation_result["predicted_time"]
            ),
            "actual_time": (
                validation_result["actual_time"]
            ),
            "timing_error": float(
                validation_result["timing_error"]
            ),
            "drift_eligible": True,
            "cusum_applied": bool(cusum_applied),
            "exclusion_reason": exclusion_reason,
            "cusum_before": cusum_before,



            "cusum_after": cusum_after,


            "cusum_alarm_state": cusum_alarm_state,
            "cusum_crossing_positive": (
                cusum_alarm_state.get("positive_cusum_at_crossing")
                if cusum_alarm_state is not None
                else None
            ),
            "cusum_crossing_negative": (
                cusum_alarm_state.get("negative_cusum_at_crossing")
                if cusum_alarm_state is not None
                else None
            ),
            "drift_detected": drift_detected,
            "drift_direction": drift_direction,
            "adaptation_triggered": (
                adaptation_result.get(
                    "adaptation_triggered",
                    False,
                )
                if adaptation_result is not None
                else False
            ),
            "detector_available": detector is not None,
        }





    def receive(self, event):

        self.received_events += 1





        candidate_state = self.state_from_event(event)

        previous_state = (
            self.synchronizer.state.machine_state
        )





        is_transition_event = (
            self.is_state_transition_event(event)
        )

        actual_state_transition = (
            is_transition_event
            and self.is_actual_state_transition(
                previous_state,
                candidate_state,
            )
        )

        if is_transition_event:
            self.state_transition_events += 1

        if actual_state_transition:
            self.actual_state_transitions += 1





        transition_probability = None

        if (
            actual_state_transition
            and previous_state is not None
            and candidate_state is not None
            and self.markov_chain is not None
        ):

            transition_probability = (
                self.markov_chain.get_transition_probability(
                    previous_state,
                    candidate_state,
                )
            )

        validation_result = None

        had_active_prediction = (
            self.online_prediction_evaluator
            .has_active_prediction()
        )





        if (
            self.validation_enabled
            and actual_state_transition
            and had_active_prediction
        ):

            self.transitions_with_active_prediction += 1

            validation_result = (
                self.online_prediction_evaluator.validate_transition(
                    actual_state=candidate_state.name,
                    actual_time=event.timestamp,
                    event_type=event.event_type.name,
                    job_id=event.job_id,
                )
            )

            if validation_result is not None:

                if validation_result["state_correct"]:
                    self.correct_state_predictions += 1
                else:
                    self.incorrect_state_predictions += 1

                if validation_result["drift_eligible"]:
                    self.drift_eligible_predictions += 1

        elif (
            self.validation_enabled
            and actual_state_transition
        ):

            self.transitions_without_active_prediction += 1





        transition_adaptation_result = None

        if (
            actual_state_transition
            and transition_probability is not None
            and self.adaptation_manager.is_enabled()
        ):

            transition_adaptation_result = (
                self.adaptation_manager.observe_transition(
                    current_state=previous_state,
                    next_state=candidate_state,
                    probability=transition_probability,
                )
            )





        self.synchronizer.synchronize(event)





        if self.validation_enabled:
            self.prediction_validator.record_event(event)





        if self.learning_enabled:

            self.behaviour_estimator.observe(event)

            self.behaviour_estimator.observe_state_transition(
                self.synchronizer.state.machine_state
            )





        adaptation_result = None

        if (
            validation_result is not None
            and validation_result["drift_eligible"]
            and self.adaptation_manager.is_enabled()
        ):

            current_state = validation_result["current_state"]
            next_state = validation_result["actual_state"]
            timing_error = validation_result["timing_error"]

            transition = (
                str(current_state),
                str(next_state),
            )

            detector = (
                self.adaptation_manager
                .drift_detectors
                .get(transition)
            )

            cusum_before = self._detector_snapshot(
                detector
            )





            job_permitted = self._is_cusum_job_permitted(
                event.job_id
            )

            cusum_applied = False
            exclusion_reason = None
            cusum_alarm_state = None

            if not job_permitted:

                self.cusum_observations_excluded_by_job_filter += 1

                exclusion_reason = "JOB_NOT_DRIFT_AFFECTED"

            elif detector is None:



                self.cusum_observations_without_detector += 1

                exclusion_reason = "NO_CONFIGURED_CUSUM_DETECTOR"

            else:


                adaptation_result = (
                    self.adaptation_manager.observe_error(
                        current_state=current_state,
                        next_state=next_state,
                        error=timing_error,
                    )
                )

                if (
                    adaptation_result is not None
                    and adaptation_result.get("drift_detected", False)
                ):
                    cusum_alarm_state = (
                        self._calculate_cusum_alarm_state(
                            cusum_before=cusum_before,
                            timing_error=timing_error,
                            drift_direction=adaptation_result.get(
                                "drift_direction"
                            ),
                        )
                    )

                cusum_applied = True
                self.cusum_observations_applied += 1

            cusum_after = self._detector_snapshot(
                detector
            )

            monitoring_record = (
                self._create_timing_monitoring_record(
                    event=event,
                    validation_result=validation_result,
                    transition=transition,
                    detector=detector,
                    cusum_before=cusum_before,
                    cusum_after=cusum_after,
                    adaptation_result=adaptation_result,
                    cusum_applied=cusum_applied,
                    exclusion_reason=exclusion_reason,
                    cusum_alarm_state=cusum_alarm_state,
                )
            )

            validation_result["timing_monitoring"] = (
                monitoring_record
            )

            self.timing_monitoring_history.append(
                monitoring_record
            )








        if (
            self.validation_enabled
            and self.rolling_prediction_enabled
            and actual_state_transition
            and self.prediction_callback is not None
        ):

            self.prediction_callback()





        return {
            "validation_result": validation_result,
            "adaptation_result": adaptation_result,
            "transition_adaptation_result": (
                transition_adaptation_result
            ),
            "transition_probability": transition_probability,
            "is_transition_event": is_transition_event,
            "actual_state_transition": actual_state_transition,
            "previous_state": (
                previous_state.name
                if previous_state is not None
                else None
            ),
            "new_state": (
                candidate_state.name
                if candidate_state is not None
                else None
            ),
        }
