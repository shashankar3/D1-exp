# D1 — Independent Validation Results

## 1. Executive summary

This report consolidates the existing D1 independent-validation outputs. It is
generated from the saved CSV results and calibration files; **it does not run
simulations or modify the detector**.

- Independent System A/System B replications completed: **140** of **140**.
- Failed or incomplete replications: **0**.
- Experimental conditions: **7** (one stable condition and six drift conditions).
- Replications per condition: **NEGATIVE_DRIFT_10: 20, NEGATIVE_DRIFT_20: 20, NEGATIVE_DRIFT_40: 20, POSITIVE_DRIFT_10: 20, POSITIVE_DRIFT_20: 20, POSITIVE_DRIFT_40: 20, STABLE_BASELINE: 20**.
- Candidate settings compared offline: **3**.
- Eligible timing residual records: **28,000**.
- Validation base seed: **20261208**.
- Validation execution interval (UTC): **2026-12-07T23:16:01.972053+00:00 to 2026-12-07T23:34:09.734881+00:00**.

### Main observations

- Every candidate detected all drift replications in all six drift conditions within the 100-residual evaluation window.
- All three candidates have the same replication-level precision in this dataset.
- All three candidates have the same stable-replication false-alarm proportion in this dataset.
- C3 produced 2,673 repeated alarms after first correct detection, compared with 3,285 for C1, in these validation replications. This is a descriptive comparison, not a significance test.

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

| Candidate | CUSUM settings | TP / FP / TN / FN | Precision (95% Wilson CI) | Detection rate | Stable false-alarm proportion (95% CI) | Stable alarms / 100 observations (95% CI) | Repeated alarms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| C1_K1_H4 | K=1.00, H=4 | 120/11/9/0 | 0.916 [0.856, 0.952] | 100.0% | 0.550 [0.342, 0.742] | 1.00 [0.47, 1.53] | 3285 |
| C2_K075_H5 | K=0.75, H=5 | 120/11/9/0 | 0.916 [0.856, 0.952] | 100.0% | 0.550 [0.342, 0.742] | 1.15 [0.54, 1.76] | 3109 |
| C3_K05_H7 | K=0.50, H=7 | 120/11/9/0 | 0.916 [0.856, 0.952] | 100.0% | 0.550 [0.342, 0.742] | 1.10 [0.51, 1.69] | 2673 |

The precision confidence intervals are Wilson intervals. The false-alarm
proportion confidence intervals are also Wilson intervals. The intervals for
false alarms per 100 observations are Student-t intervals across the 20 stable
replications.

## 5. Detection performance by drift condition

| Candidate | Condition | Replications | Detection rate (95% Wilson CI) | Mean evaluation index (95% Student-t CI) | Misses |
| --- | --- | --- | --- | --- | --- |
| C1_K1_H4 | +10% | 20 | 100.0% [83.9%, 100.0%] | 16.80 [8.50, 25.10] | 0 |
| C2_K075_H5 | +10% | 20 | 100.0% [83.9%, 100.0%] | 13.00 [6.87, 19.13] | 0 |
| C3_K05_H7 | +10% | 20 | 100.0% [83.9%, 100.0%] | 12.05 [6.95, 17.15] | 0 |
| C1_K1_H4 | +20% | 20 | 100.0% [83.9%, 100.0%] | 4.05 [3.13, 4.97] | 0 |
| C2_K075_H5 | +20% | 20 | 100.0% [83.9%, 100.0%] | 4.15 [3.34, 4.96] | 0 |
| C3_K05_H7 | +20% | 20 | 100.0% [83.9%, 100.0%] | 4.95 [4.26, 5.64] | 0 |
| C1_K1_H4 | +40% | 20 | 100.0% [83.9%, 100.0%] | 1.75 [1.45, 2.05] | 0 |
| C2_K075_H5 | +40% | 20 | 100.0% [83.9%, 100.0%] | 2.10 [1.80, 2.40] | 0 |
| C3_K05_H7 | +40% | 20 | 100.0% [83.9%, 100.0%] | 2.55 [2.19, 2.91] | 0 |
| C1_K1_H4 | −10% | 20 | 100.0% [83.9%, 100.0%] | 19.50 [12.36, 26.64] | 0 |
| C2_K075_H5 | −10% | 20 | 100.0% [83.9%, 100.0%] | 16.95 [10.70, 23.20] | 0 |
| C3_K05_H7 | −10% | 20 | 100.0% [83.9%, 100.0%] | 15.05 [11.27, 18.83] | 0 |
| C1_K1_H4 | −20% | 20 | 100.0% [83.9%, 100.0%] | 3.90 [3.03, 4.77] | 0 |
| C2_K075_H5 | −20% | 20 | 100.0% [83.9%, 100.0%] | 4.10 [3.37, 4.83] | 0 |
| C3_K05_H7 | −20% | 20 | 100.0% [83.9%, 100.0%] | 5.05 [4.38, 5.72] | 0 |
| C1_K1_H4 | −40% | 20 | 100.0% [83.9%, 100.0%] | 1.95 [1.85, 2.05] | 0 |
| C2_K075_H5 | −40% | 20 | 100.0% [83.9%, 100.0%] | 2.10 [1.96, 2.24] | 0 |
| C3_K05_H7 | −40% | 20 | 100.0% [83.9%, 100.0%] | 2.25 [2.04, 2.46] | 0 |
| C1_K1_H4 | Stable | 20 | — | — | — |
| C2_K075_H5 | Stable | 20 | — | — | — |
| C3_K05_H7 | Stable | 20 | — | — | — |

Detection-delay values are reported as evaluation residual indices, not elapsed
simulation time. The 95% confidence intervals for mean detection indices are
Student-t intervals across successful replications only. Detection-rate
intervals are Wilson intervals across all 20 replications in the condition.

## 6. Repeated and wrong-direction alarms

| Candidate | Total repeated alarms after first correct alarm | Mean repeated alarms per drift replication (95% Student-t CI) | Wrong-direction alarms |
| --- | --- | --- | --- |
| C1_K1_H4 | 3285 | 27.38 [23.65, 31.10] | 0 |
| C2_K075_H5 | 3109 | 25.91 [22.67, 29.15] | 0 |
| C3_K05_H7 | 2673 | 22.27 [19.66, 24.89] | 0 |

Repeated alarms are operationally relevant because the detector resets its
accumulators after each alarm and may alarm again during the same persistent
drift. They are therefore reported as alarm burden, not additional successful
detections.

## 7. Calibration and K/H sensitivity

- Candidate combinations evaluated in pilot replay: **72**.
- Stable pilot replications represented in the replay data: **3**.
- Candidate selection basis: **PRE_DRIFT_BASELINE only**.
- Drift evaluation role: **Exploratory comparison only; not used for candidate ranking**.
- The K/H sensitivity figure is exploratory pilot evidence, not fresh independent validation.

Selected settings carried into fresh validation:

| Validation candidate | K | H |
| --- | --- | --- |
| C1 | 1.00 | 4 |
| C2 | 0.75 | 5 |
| C3 | 0.50 | 7 |

The K/H sensitivity results originate from the earlier pilot calibration data.
The candidate ranking used pre-drift baseline observations; the drift-condition
replay was exploratory. This heatmap must not be interpreted as a fresh
independent validation of every K/H combination. Only the three selected
candidate settings were compared on the fresh validation residual streams.

## 8. Figures

### Detection index vs. drift magnitude

![Detection index vs. drift magnitude](../plots/validation_detection_index_vs_drift_magnitude.png)

### Detection rate vs. drift magnitude

![Detection rate vs. drift magnitude](../plots/validation_detection_rate_vs_drift_magnitude.png)

### Detection-delay distributions and misses

![Detection-delay distributions and misses](../plots/validation_detection_delay_distributions_and_misses.png)

### Precision comparison

![Precision comparison](../plots/validation_precision_comparison.png)

### Stable-condition false-alarm comparison

![Stable-condition false-alarm comparison](../plots/validation_stable_false_alarm_comparison.png)

### Repeated-alarm comparison

![Repeated-alarm comparison](../plots/validation_repeated_alarm_comparison.png)

### Stable CUSUM trace

![Stable CUSUM trace](../plots/validation_cusum_trace_stable_baseline_rep_000.png)

### Positive-drift CUSUM trace (+20%)

![Positive-drift CUSUM trace (+20%)](../plots/validation_cusum_trace_positive_drift_20_rep_000.png)

### Negative-drift CUSUM trace (-20%)

![Negative-drift CUSUM trace (-20%)](../plots/validation_cusum_trace_negative_drift_20_rep_000.png)

### Exploratory K/H calibration sensitivity

![Exploratory K/H calibration sensitivity](../plots/validation_kh_calibration_sensitivity.png)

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
