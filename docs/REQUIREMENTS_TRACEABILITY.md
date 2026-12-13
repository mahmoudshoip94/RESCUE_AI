# Requirements traceability

| Requirement | Implementation | Evidence |
|---|---|---|
| Problem, objective, RL formulation | `environment.py`, report | State/action/reward table and success definition |
| Environment and at least three challenges | `environment.py` | Four layouts, blocked paths, hazards, energy, time, slips and multiple victims |
| Three distinct trained RL algorithms | `agents.py`, `training.py` | Nine saved core models and training logs |
| Ensemble of three trained agents | `agents.py` | Q-value averaging; unit test; comparison.csv |
| 2D GUI / policy selection and execution | `gui.py` | Actual screenshot; GUI smoke test for all eight modes |
| Total reward, steps, success rate | `gui.py` | Live telemetry and tests |
| Fair experiments and changing conditions | `experiments.py` | 9,600 held-out episodes; comparison.csv |
| Learning curves, speed, convergence | `experiments.py` | learning_curves.png, convergence.csv and report |
| Source, report, final demonstration | whole repository | README, final report, slides, demo guide |
| Bonus 1: voice | `voice.py`, `gui.py` | Actual synthetic GMM-HMM model and held-out test; local real voice validation outstanding |
| Bonus 2: two adaptive learning agents | `bonuses.py` | Two trained Q tables, cooperative evaluation and collision test |
| Bonus 3: online RL | `experiments.py`, `gui.py` | Online vs fixed CSV and adaptation curve |
| Bonus 4: adaptive environment | `experiments.py`, `gui.py` | Difficulty CSV, plot, automatic controller test |
| Bonus 5: hierarchical RL | `bonuses.py` | Learned high/low models, separate training/evaluation logs |

All implementation modules are present; the actual human recording and hardware demonstration cannot be certified without the team's local test. No instructor grading outcome is guaranteed.
