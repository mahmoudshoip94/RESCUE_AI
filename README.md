# RESCUE_AI

### Reinforcement learning for time-critical rescue simulation

![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![JavaScript](https://img.shields.io/badge/JavaScript-ES6%2B-F7DF1E?logo=javascript&logoColor=black)
![WebGL](https://img.shields.io/badge/Visualization-WebGL-990000?logo=webgl&logoColor=white)
![Machine learning](https://img.shields.io/badge/Learning-Tabular%20RL-2563EB)
![Project type](https://img.shields.io/badge/Project-Academic%20Research-64748B)

**RESCUE_AI** is an interactive simulation and experimentation platform for autonomous decision-making in disaster-rescue environments. One or two simulated robots must navigate obstacles and hazardous terrain, prioritize victims with different severities and deadlines, and complete a mission before time runs out.

The project combines classical tabular reinforcement learning, ensemble decision-making, hierarchical control, cooperative agents, online policy adaptation, and deterministic route planning. A browser dashboard provides a shared 2D/3D view of the simulation, training progress, saved model selection, and comparative policy evaluation.

Built as a team academic project, RESCUE_AI explores the trade-off between **learning a policy from experience** and **using available environmental knowledge to constrain decisions**. It is a research and educational prototype, not a deployed emergency-response system.

**Recorded research highlight:** on Expert dynamic maps, the saved voting Ensemble completed 9 of 100 missions; the hybrid Route Q policy completed 100 of 100 under the same initial seed block. The [full comparison and its limitations](#experimental-results) explain what this result does and does not establish.

[Quick start](#quick-start) · [RL formulation](#reinforcement-learning-formulation) · [Algorithms](#implemented-policies) · [Results](#experimental-results) · [Project evolution](#project-evolution)

---

## What the system does

| Capability | Implementation |
| --- | --- |
| Configurable rescue environments | Four grid sizes, walls, traversable hazards, multiple victims, severity-dependent deadlines, and a shared mission clock |
| Classical RL | Q-Learning, SARSA and Expected SARSA, implemented directly using tabular Q-values |
| Ensemble control | Voting across independently trained learners; tied recommendations split their votes |
| Generalization | Compact relative state representations, seeded map generation, and held-out layout evaluation |
| Advanced control | Transfer Q, goal-conditioned hierarchical RL, two cooperative responders, and planner-assisted Route Q |
| Adaptive learning | Performance-based training curriculum and optional online updates during deployment |
| Interactive visualization | Canvas 2D grid and locally rendered WebGL 3D scene using the same simulation state |
| Experimentation | Configurable training, model persistence, learning curves, comparable frozen/online evaluations, and CSV/JSON exports |

## Quick start

### Requirements

- Python **3.10 or newer** on your PATH.
- A modern browser. WebGL is recommended for the 3D view; the 2D view is available as a fallback.
- Git for cloning. Node.js is optional and is needed only for the renderer tests.

The backend uses the Python standard library, and the frontend uses native browser technologies. No GPU, database, API key, package installation, or frontend build step is required for normal operation.

```bash
git clone https://github.com/mahmoudshoip94/RESCUE_AI.git
cd RESCUE_AI
```

**Windows (PowerShell):**

```powershell
.\run.bat
```

**Linux / macOS:**

```bash
sh run.sh
```

Open **[http://127.0.0.1:3101](http://127.0.0.1:3101)**. The local API runs at [http://127.0.0.1:8101/api/health](http://127.0.0.1:8101/api/health).

Alternatively, from the repository root, launch these in two separate terminals:

```bash
python -m backend.app
```

```bash
python -m http.server 3101 --bind 127.0.0.1 --directory frontend
```

Use `python3` where appropriate. Keep both terminal processes running. Stop them with Ctrl+C. Use the exact frontend origin above so the API's CORS configuration matches.

### Try a saved policy

1. Open **Training** and use the **Model library** to load a bundle.
2. Choose a policy in **Simulation**, select a difficulty and map type, then start a mission.
3. Switch between **2D** and **3D**, inspect the robots and victim states, or pause, resume and reset.
4. Open **Analytics** to compare loaded policies, inspect training curves and export results.

No retraining is necessary for the saved-model demo.

| Illustrative bundle ID | What to load it for |
| --- | --- |
| `1797614970110894400` | Classical learners and the voting Ensemble; baseline for the Route Q study |
| `1797625534931407000` | Route Q — learned selection within planned routes |
| `1797692398031309000` | Latest saved Cooperative model — two responders |

The active bundle determines which policies are available. The latest saved bundle is loaded on startup when compatible. Choose **Fixed policy** to keep learning disabled during a simulation. **Automatic online learning** enables updates on dynamic maps or with the Cooperative policy.

## System architecture

```mermaid
flowchart TD
    UI["Browser dashboard<br/>Simulation · Training · Analytics"]
    V["2D Canvas / 3D WebGL"]
    API["Local Python HTTP / JSON API"]
    ENV["Rescue environment<br/>Maps · transitions · deadlines · rewards"]
    POL["Policy layer<br/>Tabular · Ensemble · Transfer Q<br/>Hierarchical · Cooperative · Route Q"]
    TRAIN["Background trainer<br/>Curriculum · episode history"]
    DEP["Deployment session<br/>Frozen or online"]
    STORE["Compressed model bundles<br/>Base tables + online overlays"]
    EVAL["Evaluation<br/>Matched seeds · held-out maps · metrics"]
    UI --> API
    UI --> V
    API --> TRAIN
    API --> DEP
    API --> EVAL
    TRAIN --> POL
    TRAIN --> ENV
    TRAIN --> STORE
    DEP --> POL
    DEP --> ENV
    STORE --> DEP
    DEP -->|Save learned overlay| STORE
    EVAL --> POL
    EVAL --> ENV
    STORE --> EVAL
    DEP -->|Mission snapshot| UI
```

The simulation engine is the authoritative source of mission state. Visualization is separated from learning and evaluation: neither the Canvas renderer nor the WebGL scene changes the environment's physics, policy, rewards, or mission clock.

The backend exposes local JSON endpoints for training jobs, model loading, mission reset/steps, observations, analytics and stored studies. A single shared mission is managed by the server. See [API entry point](backend/app/__main__.py), [training orchestration](backend/app/jobs.py) and [deployment](backend/app/deployment.py).

## Environment design

| Difficulty | Grid | Victims | Mission budget (ticks) |
| --- | ---: | ---: | ---: |
| Easy | 5 × 5 | 1 | 30 |
| Medium | 8 × 8 | 2 | 64 |
| Hard | 12 × 12 | 3 | 120 |
| Expert | 15 × 15 | 4 | 180 |

- **Fixed:** reproducible benchmark layouts.
- **Random:** seeded generated layouts with disjoint terrain, spawn and victim positions; rejected if they fail the initial rescue-route budget validation.
- **Dynamic:** initially generated maps with selected walls and hazards eligible to relocate every five ticks. Wall changes are constrained by reachability and remaining mission budget.
- **Mixed training:** alternates fixed and random episodes; available during training rather than as a separate live map type.

Victims have unique identities, positions, severities (Stable, Serious or Critical), deadlines and statuses. Health represents the percentage of time remaining until a victim's deadline, and is retained at rescue. Every action advances the mission by one tick; cooperative responders alternate actions on the same clock. Rescue on the deadline tick is counted before expiration.

Energy consumption is recorded as a metric, but does not terminate a mission. Full success requires all victims to be rescued; partial rescue and complete failure are reported separately.

Source: [maps.py](backend/app/maps.py) · [environment.py](backend/app/environment.py).

## Reinforcement learning formulation

RESCUE_AI treats rescue as a discrete, finite-horizon sequential decision problem.

- **Full state:** map topology, robot position, remaining ticks, dynamic-map phase and victim attributes/status.
- **Learned state:** the default `general-v5` encoding includes remaining-victim count, clipped relative target offsets, urgency and severity, local wall/boundary observations, previous movement and fixed-map-specific position/lookahead features. The compact representation is intended to share experience across layouts; it is not a fully observable state encoding.
- **Actions:** UP, DOWN, LEFT, RIGHT, RESCUE and WAIT. Rescue is available to a policy when standing on a waiting victim. Blocked movement consumes a tick.
- **Objective:** learn action values that maximize expected discounted return while rescuing as many victims as possible within mission limits.

### Reward design

| Environment event | Reward |
| --- | ---: |
| Normal move / wait | −1 |
| Blocked move / invalid rescue | −5 |
| Enter hazardous cell | −10 |
| Rescue Stable victim | +50 |
| Rescue Serious victim | +65 |
| Rescue Critical victim | +80 |
| Victim expires | −60 |
| All victims rescued | +100 |
| Mission times out | −25 |

Rewards can accumulate when multiple events occur on the same tick. The environment also computes a separate shaped learning reward: progress toward an urgent target is encouraged, waiting and immediate route reversal are penalized, and a non-urgent rescue can be penalized when it threatens an urgent victim. The dashboard reports the **environment reward**, not the additional shaping term. Flat/Route Q training and online updates use the shaped signal; hierarchical/cooperative options use the environment reward.

The classical learners share the temporal-difference update:

```text
Q(s, a) ← Q(s, a) + α [r + γ B(s′) − Q(s, a)]
```

The bootstrap target B differs by algorithm and is zero at terminal transitions.

## Implemented policies

| Policy | Decision method |
| --- | --- |
| **Q-Learning** | Off-policy TD control; bootstraps from the highest next-state value among allowed actions. |
| **SARSA** | On-policy TD control; bootstraps from the next action actually selected for execution. |
| **Expected SARSA** | Bootstraps from the expectation under the ε-greedy action distribution. |
| **Ensemble** | Uses three independent tabular learners. The saved Train All policy combines their greedy votes over allowed actions with split ties; equal averaging and normalized scoring are also supported for experiments. |
| **Transfer Q** | A Q-Learning variant with a directional representation designed to share experience across layouts. |
| **Hierarchical** | Separates victim selection from goal-conditioned primitive actions, with distinct high-level and low-level Q-tables. |
| **Cooperative** | Two hierarchical responders with independent high/low tables, a shared environment, alternating turns and target reservations. |
| **Route Q** | Combines a deadline-aware planner with Q-learning over the planner's equally ranked next actions. |

Training supports individual policies, **Train All** (the three classical learners plus their ensemble), and **Responders** (Hierarchical and Cooperative training for comparison).

### Hybrid planning and hierarchical control

The advanced policies do not claim to solve navigation solely through learned values.

- The hierarchical responders filter available victim goals using reachable route costs and reconsider targets each turn. The low-level controller selects among shortest routes with hazard entries used as a tie-breaker. The learned goal/action tables make choices within these constraints.
- Cooperative responders start in separated reachable cells. Each reserves a target when possible, checks for teammate occupancy, and shares the mission clock and rescue progress. This is decentralized table-based decision-making with explicit coordination rules, not a learned communication protocol.
- Route Q calculates shortest paths and ranks feasible victim visit orders by number rescued, severity, elapsed time and hazard entries. It recalculates after each action; Q-values select among equally ranked moves. Most of the observed improvement comes from planning, so Route Q should be evaluated as a **hybrid planner + RL policy**, not pure model-free RL.

Source: [agent.py](backend/app/agent.py) · [rescue.py](backend/app/rescue.py) · [route.py](backend/app/route.py).

## Training, adaptation and persistence

Training uses seeded episodes, configurable learning rate, discount factor and exploration schedule. Defaults: α = 0.25 and γ = 0.96. Each bundle retains its actual configuration.

| Mode | Behavior |
| --- | --- |
| Fixed difficulty | Train at one selected level. |
| Balanced difficulty | Shuffle and cycle through all four levels in blocks. |
| Adaptive difficulty | Starting from the selected level, evaluate the last 40 episodes. Promote at ≥80% success and ≥0.85 mean normalized reward; demote at ≤25% success and ≤0.80 normalized reward. Clear the window and restart level-specific exploration decay when difficulty changes. |

**Online learning** is separate from initial training. Deployment can update a copy of the trained policy, including separate member tables for the ensemble, and save the resulting memory on mission completion/reset. The base model remains unchanged. Fixed deployment does not update Q-values.

The repository includes **six compatible base bundles and four online overlays** under `models/phase2/`. Bundles use gzip-compressed JSON with schema/version checks, policy tables, training configuration and episode history. Online overlays are model-specific and may change during local sessions; use frozen mode for repeatable base-policy demonstrations.

Source: [training.py](backend/app/training.py) · [curriculum.py](backend/app/curriculum.py) · [jobs.py](backend/app/jobs.py) · [deployment.py](backend/app/deployment.py).

## Experimental results

Full mission success means **every victim was rescued**. Additional recorded metrics include reward, steps, energy, rescue rates by severity, expirations and recovery after changes.

### Route Q vs. learned voting Ensemble

The saved Route Q model was trained for **800 balanced mixed-map episodes** (training seed 73). The committed evaluation compares it with the saved ensemble using **100 episodes per policy for each difficulty and map type** (12 settings; 1,200 episodes per policy; evaluation seed 42000).

| Map / difficulty | Ensemble full success | Route Q full success | Ensemble mean ticks | Route Q mean ticks |
| --- | ---: | ---: | ---: | ---: |
| Fixed / Easy | 100% | 100% | 6.0 | 6.0 |
| Fixed / Medium | 100% | 100% | 21.0 | 21.0 |
| Fixed / Hard | 100% | 100% | 40.0 | 30.0 |
| Fixed / Expert | 100% | 100% | 49.0 | 35.0 |
| Random / Easy | 98% | 100% | 5.7 | 5.1 |
| Random / Medium | 61% | 100% | 26.9 | 13.9 |
| Random / Hard | 32% | 100% | 68.5 | 25.4 |
| Random / Expert | 10% | 100% | 126.3 | 39.3 |
| Dynamic / Easy | 99% | 100% | 5.7 | 5.1 |
| Dynamic / Medium | 58% | 100% | 26.8 | 13.9 |
| Dynamic / Hard | 33% | 100% | 67.2 | 25.5 |
| Dynamic / Expert | 9% | 100% | 128.2 | 39.3 |

These are recorded results for the selected bundles and seed block, not a guarantee across arbitrary maps or training seeds. Initial map seeds are matched; subsequent dynamic events may differ with robot positions. Mean ticks include unsuccessful episodes, so shorter episodes alone are not proof of better navigation.

[Method and limitations](docs/ROUTE_Q.md) · [Raw evaluation metrics](docs/route-q-results.json).

### Cooperative responders

The latest Cooperative bundle (`1797692398031309000`) contains **1,200 training episodes** on balanced mixed maps (training seed 95). Its committed benchmark uses **20 episodes per setting** over four difficulties and three map types, with evaluation seed 88000.

| Map type | Easy | Medium | Hard | Expert |
| --- | ---: | ---: | ---: | ---: |
| Fixed | 100% · 8.0 | 100% · 16.0 | 100% · 34.0 | 100% · 44.0 |
| Random | 100% · 6.8 | 100% · 14.9 | 100% · 29.7 | 100% · 47.0 |
| Dynamic | 100% · 6.8 | 100% · 14.9 | 100% · 29.6 | 100% · 47.5 |

Each cell shows **full mission success · mean shared mission ticks**. The results record 240/240 fully successful missions for this model; this is a separate, smaller study with a different seed block and should not be treated as a head-to-head comparison with the Route Q study. Cooperative planners use two responders and explicit route constraints.

[Cooperative evaluation data](docs/cooperative-results.json).

### Evaluation workflow

The Analytics page can evaluate a loaded bundle with greedy frozen policies, or compare frozen and online copies using matched 0.08 exploration and common initial seeds. The dashboard attempts to exclude training layouts for generated-map evaluation. Each online evaluation episode starts from the original bundle rather than deployment memory.

For a repeatable Route Q comparison without retraining, run from the repository root:

```bash
python -B -m backend.route_study --model-id 1797625534931407000
```

This writes the study output to `docs/route-q-results.json`. Omitting the model ID trains and saves a new model instead.

Earlier [Phase 2 results](docs/phase2-summary.csv), [learning curves](docs/phase2-learning-curves.svg) and [Phase 3 controlled studies](docs/phase3-summary.csv) are preserved as **historical experiments** with earlier configurations. They are not interchangeable with the final-release results. The Controlled Studies dashboard reads the Phase 3 CSV directly.

## 2D and 3D interface

The dashboard provides three workspaces:

- **Simulation:** live terrain, victim health/status, robot paths, mission outcomes, energy use, fleet telemetry and event history.
- **Training:** configurable algorithms, hyperparameters and difficulty schedules; background job progress, cancellation, learning curves and a model library.
- **Analytics:** policy comparison, frozen/online evaluation, controlled studies and CSV/JSON export.

The 3D renderer is built directly with native WebGL. Drag to orbit, scroll to zoom, use keyboard controls, or reset the camera. Visual interpolation smooths robot movement between discrete simulation actions. The interface switches to 2D when WebGL is unavailable or its context is lost.

See the [demo guide](docs/DEMO_GUIDE.md) and [3D verification record](docs/TEST_3D.md).

## Project evolution

The project evolved through multiple development iterations rather than beginning as a finished hybrid planner.

| Iteration | Major engineering milestone | Preserved history |
| --- | --- | --- |
| V1 | Initial browser rescue prototype and tabular Q-Learning | [7c11bbd](https://github.com/mahmoudshoip94/RESCUE_AI/commit/7c11bbd) |
| V2 | Recorded baseline, documented launch and verification | [03178bb](https://github.com/mahmoudshoip94/RESCUE_AI/commit/03178bb) |
| V3 | Rebuilt environment, learning algorithms, training workflows, integrated system and interactive dashboard | [version-3](https://github.com/mahmoudshoip94/RESCUE_AI/tree/version-3) |
| V4 | Deadline-aware rescue, adaptive difficulty, state generalization, reward shaping, online learning and paired evaluation; iterative learned-navigation improvements | [version-4](https://github.com/mahmoudshoip94/RESCUE_AI/tree/version-4) |
| Final integrated version (V5) | Planner-assisted Route Q and improved Cooperative models, local WebGL 3D visualization, updated model library and repository cleanup | [release integration](https://github.com/mahmoudshoip94/RESCUE_AI/commit/bc248e2) · [cleanup](https://github.com/mahmoudshoip94/RESCUE_AI/commit/c80996a) |

V5 is a descriptive project iteration, not a formal semantic-version tag. The final integration was committed to `main`; earlier development branches remain available.

See the [changelog](CHANGELOG.md) for more detail.

## Repository structure

```text
RESCUE_AI/
├── backend/
│   ├── app/
│   │   ├── __main__.py        # Local JSON API
│   │   ├── maps.py            # Layout generation and validation
│   │   ├── environment.py     # State transitions, rescue and reward logic
│   │   ├── agent.py           # Tabular algorithms and ensemble
│   │   ├── rescue.py          # Hierarchical / cooperative controllers
│   │   ├── route.py           # Route planning and Route Q
│   │   ├── curriculum.py      # Adaptive difficulty
│   │   ├── training.py        # Episode training and evaluation
│   │   ├── jobs.py            # Background jobs and persistence
│   │   ├── deployment.py      # Frozen / online deployment
│   │   └── dashboard.py       # Comparative evaluation and study access
│   ├── tests/                # Python verification
│   ├── route_study.py         # Route Q comparison
│   ├── experiments.py         # Historical experiment runner
│   ├── ensemble_study.py      # Ensemble experiments
│   ├── phase3_study.py        # Advanced-policy / adaptation studies
│   └── report.py              # Experiment summaries
├── frontend/
│   ├── index.html
│   ├── style.css
│   ├── script.js             # API client and mission controls
│   ├── grid.js               # Canvas renderer
│   ├── scene3d.js            # Native WebGL renderer
│   ├── reports.js            # Training and analytics
│   └── tests/
├── models/phase2/
│   ├── *.json.gz             # Trained base model bundles
│   └── online/               # Separate deployment memory
├── docs/                     # Evidence, studies and demonstration guides
├── run.bat
├── run.sh
└── CHANGELOG.md
```

## Verification

From the repository root:

```bash
python -B -m unittest discover -s backend/tests -v
node --test frontend/tests/*.cjs
```

The repository's [3D verification record](docs/TEST_3D.md) and final cleanup reported **65 passing Python tests**, **3 passing Node renderer tests**, JavaScript syntax checks and successful local startup. The renderer tests use a mocked WebGL context. These checks do not establish GPU compatibility on every device, nor do they replace multi-seed performance evaluation.

An optional Playwright smoke utility is available in `backend/dashboard_smoke.py`; it requires an additional browser-testing setup. The recorded final 3D verification did not run that optional suite.

## Limitations and future work

- This is a discrete grid simulation, not robotics hardware integration, a continuous physics simulator or a real disaster-response deployment.
- Flat tabular policies have limited generalization to harder unseen layouts; the archived comparison demonstrates this directly.
- Planner-guided policies benefit from full access to the current map. An RL-versus-planner-only ablation and more independent training/evaluation seeds are needed to isolate the learned contribution.
- Rescue-order enumeration is practical for the current maximum of four victims, but does not scale directly to large rescue fleets or many targets.
- Online adaptation is experimental; matching exploration and initial seeds improves fairness but cannot force identical subsequent dynamics when trajectories differ.
- Larger state spaces, partial observability, learned communication, function approximation and realistic uncertainty are potential directions rather than implemented claims.
- The application is designed for local single-session experimentation; it is not a hardened multi-user service.

## Contributors and resources

Developed collaboratively as an academic reinforcement learning project. See the [repository contributors](https://github.com/mahmoudshoip94/RESCUE_AI/graphs/contributors) and preserved commit history for recorded contributions.

- [Route Q technical report](docs/ROUTE_Q.md)
- [3D verification](docs/TEST_3D.md)
- [Demonstration guide](docs/DEMO_GUIDE.md)
- [Requirements traceability](docs/REQUIREMENTS_TRACEABILITY.md)

Earlier proposal, report and presentation documents in `docs/` are historical academic material and may describe previous implementations.

---

**Research prototype · Reinforcement learning · Intelligent decision-making · Simulation engineering**
