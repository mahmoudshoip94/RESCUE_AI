# Requirements and implementation

| Requirement | Implementation and evidence |
|---|---|
| Rescue problem and RL formulation | `backend/app/environment.py` defines states, actions, rewards, deadlines and outcomes. |
| Environmental challenges | `backend/app/maps.py` and `environment.py` implement walls, hazards, multiple victims, deadlines and time limits. Dynamic maps move obstacles. |
| Three RL algorithms | `backend/app/agent.py` implements Q-Learning, SARSA and Expected SARSA. `backend/app/training.py` trains them. |
| Ensemble | `backend/app/agent.py` combines votes from the three learners. Train All builds the ensemble. |
| 2D interface | `frontend/index.html`, `frontend/grid.js`, `frontend/script.js` and `frontend/style.css` display missions and controls. |
| 3D interface | `frontend/scene3d.js` provides an interactive 3D rescue scene with orbit, zoom, keyboard controls and automatic 2D fallback. |
| Metrics | `backend/app/environment.py` records reward, steps, energy, rescues and hazards. `backend/app/training.py` summarizes outcomes. |
| Comparisons and learning curves | `backend/app/dashboard.py` and `frontend/reports.js` provide evaluation, learning curves and exports. `docs/phase3-summary.csv` supplies Controlled Studies. |
| Route Q bonus | `backend/app/route.py` implements deadline-aware route planning and learned action selection. `backend/route_study.py` reproduces comparisons and `docs/ROUTE_Q.md` records results. |
| Adaptive multi-agent RL | `backend/app/rescue.py` gives two responders separate goal and action tables, shared rescue progress, alternating turns and collision checks. |
| Online learning | `backend/app/deployment.py` updates a separate copy of the policy and saves it on completion or reset. Select Online policy or Automatic online learning. |
| Adaptive difficulty | `backend/app/curriculum.py` changes training difficulty using a window of 40 episodes. |
| Hierarchical RL | `backend/app/rescue.py` learns goal selection and goal-conditioned actions. It follows shortest reachable routes and uses learned values to choose among equivalent moves. |
| Cooperative RL | The latest verified Cooperative bundles use model IDs `1797691755544170000`, `1797692086879272000` and `1797692398031309000`. |
| Saved model bundles | `backend/app/jobs.py` loads compatible schema 7 bundles from `models/phase2/` and stores deployment memory in `models/phase2/online/`. |
| Source and demonstration | `README.md`, `docs/DEMO_GUIDE.md`, `docs/TEST_3D.md`, the final report and presentation in `docs/` and the Route Q/Cooperative result files provide submission evidence. |

Cooperative responders start in distinct reachable cells. The second starts as far as possible from the first by walking distance, preferring cells without hazards or victims. Goal selection uses the shortest reachable distance and checks the target on each turn. They share one mission clock and reserve different targets when possible. A wall or teammate blocks movement. The second start depends on the generated layout.

The project includes evaluation measurements. Results should be recorded with their model ID, seed, map type and episode count before drawing conclusions about performance.
