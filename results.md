# Results (synthetic data)

## 1. Data quality
- Raw rows: 36,540; unique users after de-duplication: 36,000; duplicates removed: 540 (1.5%).

## 2. Sample ratio mismatch (SRM)
- control 18,101 / treatment 17,899; chi-square p = 0.287 -> no SRM (threshold p < 0.001).

## 3. Randomisation balance (channel)
- chi-square p = 0.641 -> balanced.

## 4. Primary metric: 7-day activation
- control 39.76% (n=18,101), treatment 40.97% (n=17,899)
- absolute lift +1.21 pp, 95% CI [+0.19, +2.22] pp; relative lift +3.0%; z = 2.34; p = 0.0194

## 5. Guardrail metrics
- support ticket in 7d: +0.45 pp, 95% CI [-0.06, +0.96] pp, p = 0.082
- 30-day retention: +0.75 pp, 95% CI [-0.25, +1.75] pp, p = 0.143

## 6. Segment lift by platform (Bonferroni, 2 tests)
- Android: +3.01 pp, 95% CI [+1.50, +4.51] pp, adjusted p = 0.0002
- iOS: -0.28 pp, 95% CI [-1.65, +1.09] pp, adjusted p = 1.0000
- Android vs iOS lift difference: +3.29 pp, p = 0.002

## 7. Power and planning
- baseline 39.8%, MDE 1 pp, 80% power: 37,755 users per arm
- baseline 39.8%, MDE 2 pp, 80% power: 9,475 users per arm
- baseline 39.8%, MDE 3 pp, 80% power: 4,227 users per arm
- Experiment had 18,101 control users per arm, so it was adequately-powered for a 2 pp effect.

## 8. Why not stop at the first p < 0.05? (A/A simulation)
- 2,000 experiments with NO true effect, 10 looks each: false-positive rate 5.0% with one final look vs 19.8% if stopping at the first significant look.

