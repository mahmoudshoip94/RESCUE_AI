# Route Q navigation update

Route Q uses the current map to calculate paths around walls. It considers victim deadlines, severity, rescue time and hazard entries when ranking possible rescue orders. It recalculates after every action. Q-learning chooses among equally ranked next moves and updates its action values during training. Online deployment can also update a separate copy of those values.

## Saved model

Model `1797625534931407000` was trained for 800 episodes with seed 73 and mixed fixed and random maps. The previous ensemble remains available as model `1797614970110894400`.

## Comparison

Each row uses 100 episodes per policy with evaluation seed 42000. Both policies receive the same initial map seeds. Dynamic changes may diverge because they depend on robot position. The reported success rate counts missions in which every victim was rescued.

| Map | Difficulty | Ensemble success | Route Q success | Ensemble steps | Route Q steps |
|---|---|---:|---:|---:|---:|
| fixed | Easy | 100% | 100% | 6.0 | 6.0 |
| fixed | Medium | 100% | 100% | 21.0 | 21.0 |
| fixed | Hard | 100% | 100% | 40.0 | 30.0 |
| fixed | Expert | 100% | 100% | 49.0 | 35.0 |
| random | Easy | 98% | 100% | 5.7 | 5.1 |
| random | Medium | 61% | 100% | 26.9 | 13.9 |
| random | Hard | 32% | 100% | 68.5 | 25.4 |
| random | Expert | 10% | 100% | 126.3 | 39.3 |
| dynamic | Easy | 99% | 100% | 5.7 | 5.1 |
| dynamic | Medium | 58% | 100% | 26.8 | 13.9 |
| dynamic | Hard | 33% | 100% | 67.2 | 25.5 |
| dynamic | Expert | 9% | 100% | 128.2 | 39.3 |

## Limits

The planner supplies most of the navigation improvement. The learned values choose among routes with equal planning scores. The planner assumes the current terrain remains in place until the next action and cannot predict future changes. The evaluation covers one training seed and one block of episode seeds. Different seeds can produce the same layout, especially on Easy. These results do not establish perfect performance on all maps.

## Reproduce

From the project root, run `python -B -m backend.route_study --model-id 1797625534931407000` to evaluate the saved model against the previous ensemble. Omit `--model-id` to train and save a new model first. The script writes `docs/route-q-results.json`. Full metrics are in that file.

## Files changed

- `backend/app/route.py` implements route selection and Route Q.
- `backend/app/training.py` and `deployment.py` connect the policy to training and live missions.
- `backend/app/dashboard.py` reconstructs the actual fixed and random maps for mixed training.
- `frontend/reports.js` adds Route Q to the training choices.
- `backend/route_study.py` trains and compares the policy.
- `README.md` and `CHANGELOG.md` describe the update.
