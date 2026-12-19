# Requirements and implementation

| Requirement | Implementation and evidence |
|---|---|
| Rescue problem and RL formulation | `backend/app/environment.py` defines states, actions, rewards, deadlines and outcomes. |
| Environmental challenges | `backend/app/maps.py` and `environment.py` implement walls, hazards, multiple victims and time limits. Dynamic maps move obstacles. |
| Three RL algorithms | `backend/app/agent.py` implements Q-Learning, SARSA and Expected SARSA. `training.py` trains them. |
| Ensemble | `agent.py` combines votes from the three learners. Train All builds the ensemble. |
| 2D interface | `frontend/index.html`, `grid.js`, `script.js` and `style.css` display missions and controls. |
| Metrics | `environment.py` records reward, steps, energy, rescues and hazards. `training.py` summarizes outcomes. |
| Comparisons and learning curves | `backend/app/dashboard.py` and `frontend/reports.js` provide evaluation and exports. Historical studies are in `docs/phase2-summary.csv` and `docs/phase3-summary.csv`. |
| Adaptive multi-agent RL | `backend/app/rescue.py` gives two responders separate goal and action tables, shared rescue progress, alternating turns and collision checks. |
| Online learning | `backend/app/deployment.py` updates a separate copy of the policy and saves it on completion or reset. Select Online policy or Automatic online learning. |
| Adaptive difficulty | `backend/app/curriculum.py` changes training difficulty using a window of 40 episodes. |
| Hierarchical RL | `backend/app/rescue.py` learns goal selection and goal conditioned actions. The action choices follow shortest routes when available, with Q values deciding between equivalent moves. Cooperative uses two such responders. |
| Source and demonstration | `README.md`, `docs/DEMO_GUIDE.md`, the reports and presentation in `docs/`. Historical reports may describe older versions. |

Cooperative responders start in distinct reachable cells. The second starts as far as possible from the first by walking distance, preferring cells without hazards or victims. Goal selection uses the shortest reachable distance and checks the target on each turn. They share one mission clock and reserve different targets when possible. A wall or teammate blocks movement. The second start depends on the generated layout.

The project includes historical measurements. Current results should be recorded with their model ID, seed, map type and episode count before drawing conclusions about performance.
