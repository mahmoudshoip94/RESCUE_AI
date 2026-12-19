# Changelog

This changelog records the major implementation milestones of RESCUE_AI. Version labels describe project iterations, not semantic-version release tags. Historical evidence and intermediate models are not necessarily compatible with the current engine.

## Final integrated version (V5) — 2026-12-19

**Main release:** [bc248e2](https://github.com/mahmoudshoip94/RESCUE_AI/commit/bc248e2)  
**Repository cleanup:** [c80996a](https://github.com/mahmoudshoip94/RESCUE_AI/commit/c80996a)  
**Integration checkpoint:** [536bc12](https://github.com/mahmoudshoip94/RESCUE_AI/commit/536bc12)

### Added and improved

- Integrated the updated teammate project into `main`, preserving the baseline history and previous development branches.
- Added a native WebGL 3D scene, camera controls, animation, labels, and automatic Canvas 2D fallback without changing the discrete simulation engine.
- Integrated Route Q, combining deadline-aware rescue-order planning, shortest routes and learned tie-breaking with training, deployment, storage and evaluation.
- Refined hierarchical and two-responder Cooperative control: distinct reachable starts, goal reservations, route-cost filtering, hazard-aware tie-breaking, alternating turns and per-responder goal/action tables.
- Added saved Route Q and Cooperative model bundles and committed associated numerical evaluation artifacts.
- Corrected mixed-map reconstruction for analytics and consolidated the local frontend/API ports to 3101/8101.

### Repository cleanup

- Removed obsolete V2/V3 handover material, screenshots, and nine incompatible base checkpoints plus two incompatible online overlays.
- Preserved six compatible base bundles, four compatible online overlays, experiment artifacts, current source and verification utilities.
- Updated model tracking, demonstration instructions and requirements traceability.
- Final cleanup reported 65 passing Python tests, three passing Node renderer tests, successful Windows startup, and no broken local Markdown links. See [3D verification](docs/TEST_3D.md).

### Evidence

- [Route Q study](docs/ROUTE_Q.md) and [raw results](docs/route-q-results.json).
- [Cooperative results](docs/cooperative-results.json).
- The old `main` baseline is preserved in [backup/main-before-final-release-20261219](https://github.com/mahmoudshoip94/RESCUE_AI/tree/backup/main-before-final-release-20261219); the current final integration is on `main`.

## V4 — Rescue intelligence and generalization — 2026-12-18 to 2026-12-19

Development history: [version-4](https://github.com/mahmoudshoip94/RESCUE_AI/tree/version-4).

- Removed voice-control integrations and their additional runtime dependency as recorded in the historical V4 changelog.
- [db6a107](https://github.com/mahmoudshoip94/RESCUE_AI/commit/db6a107): expanded the environment to four difficulties, layout validation and the difficulty progression workflow.
- [b14689f](https://github.com/mahmoudshoip94/RESCUE_AI/commit/b14689f): implemented intelligent victim attributes, severity, health, deadlines, distinct mission outcomes and revised rescue rewards.
- [0d47dbb](https://github.com/mahmoudshoip94/RESCUE_AI/commit/0d47dbb): checkpointed online deployment and paired evaluation, including separate persisted learning state.
- [a4746ba](https://github.com/mahmoudshoip94/RESCUE_AI/commit/a4746ba): generalized the flat RL state and introduced navigation-oriented reward shaping.
- [d91ee86](https://github.com/mahmoudshoip94/RESCUE_AI/commit/d91ee86): revised movement context and mixed-map training to improve learned navigation.
- [29a7090](https://github.com/mahmoudshoip94/RESCUE_AI/commit/29a7090): refined fixed-map lookahead while preserving compact random-map representations.

These iterations exposed the limitations of flat tabular policies on more difficult layouts and motivated the final planner-assisted navigation work. Intermediate benchmark measurements should be interpreted with their own model configuration.

## V3 — Integrated intelligent rescue system — 2026-12-13

Development history: [version-3](https://github.com/mahmoudshoip94/RESCUE_AI/tree/version-3).

- [1e1dc36](https://github.com/mahmoudshoip94/RESCUE_AI/commit/1e1dc36): environment and core engine development.
- [f11d074](https://github.com/mahmoudshoip94/RESCUE_AI/commit/f11d074): RL algorithms, training and evaluation integration.
- [bdee1d0](https://github.com/mahmoudshoip94/RESCUE_AI/commit/bdee1d0): integrated intelligent rescue system, advanced policies and adaptation.
- [7c70a38](https://github.com/mahmoudshoip94/RESCUE_AI/commit/7c70a38): dashboard checkpoint covering Simulation, Training, Analytics, telemetry and comparative studies.

Historical experiment evidence remains under `docs/`, including the Phase 2 and Phase 3 summaries.

## V2 — Baseline consolidation — 2026-12-13

[03178bb](https://github.com/mahmoudshoip94/RESCUE_AI/commit/03178bb)

- Recorded a reproducible baseline of the browser simulation, Python API and single tabular Q-Learning workflow.
- Documented startup, verification, constraints and historical academic evidence.
- Preserved the baseline before later architectural changes.

## V1 — Initial prototype — 2026-12-13

[7c11bbd](https://github.com/mahmoudshoip94/RESCUE_AI/commit/7c11bbd) · [initial commit](https://github.com/mahmoudshoip94/RESCUE_AI/commit/3adde09)

- Created the initial rescue simulation and foundational Q-Learning workflow.
- Established the original project structure for subsequent iterations.
