# V3 development handoff · Phase 4

The development checkpoint on `version-3` is named `V3 Development Checkpoint - Phase 4`. Phase 5 has not started. Keep `main` and the annotated `baseline-v2` tag at the approved V2 commit `03178bb060989f91bf2e7950c53d6171e9355081`.

## Completed work

| Phase | Checkpoint | Delivered |
| --- | --- | --- |
| [1](V3_PHASE_1.md) | `1e1dc36` | Variable maze engine, solvability checks, victims, hazards, reward and energy accounting |
| [2](V3_PHASE_2.md) | `f11d074` | Q-Learning, SARSA, Expected SARSA, background jobs, saved bundles and evaluation |
| [3](V3_PHASE_3.md) | `bdee1d0` | Hierarchical and two-robot policies, voting, online updates, curriculum, local MFCC/GMM-HMM speech and controlled studies |
| [4](V3_PHASE_4.md) | This checkpoint | Responsive Simulation, Training and Analytics, live charts, voice calibration, policy-specific adaptation and exports |

The dashboard implementation is complete for the tested Linux environment. The [Phase 4 guide](V3_PHASE_4.md) includes six screenshots, file locations and operational details. Generated models, audio and local experiment directories are excluded. A fresh clone needs training before autonomous deployment.

## Verification and open Phase 4 checks

- On 2026-12-13 the checkpoint rerun of `python -B -m unittest discover -s backend/tests` passed 69/69 in 4.226 seconds. The previous Phase 4 Chromium run passed desktop and mobile checks, training and cancellation, policy selection, two robots, all 12 map settings, dynamic adaptation, exports, microphone failure and reconnection.
- **Open validation** — run the Windows launcher and browser workflow on Windows. Test live Start, Stop, Reset and Status with consenting human speakers, separate test recordings and unknown words. Human accuracy and microphone operation remain unverified. Calibration relies on the operator confirming human origin. Keep recordings private.
- **Generalization** — each of the four policies achieved 50/50 successes on the familiar fixed Expert layout and 0/50 on held-out random Expert maps after 4,000 balanced fixed episodes per learner with seed 11. Fixed repetitions share one layout.
- The API serves one shared mission. Restart loses mission state and may lose unsaved adaptation. New online memory files are separate from Phase 3 overlays. Export evaluation rows before reloading or switching bundles.

## Resume development

1. Clone the repository and switch to `version-3`, or use `git switch version-3` and `git pull --ff-only origin version-3` from a clean checkout. Confirm the subject with `git log -1 --oneline`.
2. Use Python 3.10+ and install `python -m pip install -r backend/requirements.txt`. Run the test command above. With optional Playwright and Chromium installed, run `python -B -m backend.dashboard_smoke` in the repository root.
3. Start `python -m backend.app` and in a second terminal run `python -m http.server 3000 --bind 127.0.0.1 --directory frontend`. Open http://127.0.0.1:3000. See the [README](../README.md) for cloud port differences.
4. Train All with All · balanced, Fixed, 4,000 episodes and seed 11 to reproduce the comparison. Train Cooperative separately for shared-grid missions. Load the desired bundle in Training.

## Phase 5 checklist awaiting approval

No separate Phase 5 specification was supplied. Confirm scope and acceptance criteria before implementation. These concrete follow-ups reflect the current evidence.

- [ ] Complete the two open Phase 4 validation checks above. Record platform versions, command confusion counts, unknown false accepts and rejection rates without committing recordings.
- [ ] Reproduce the fixed-trained reference, then compare random and dynamic training at matched budgets across all difficulties. Keep held-out layouts disjoint and report per-seed success, reward, steps, energy and hazards for the three learners and vote.
- [ ] Compare frozen and online runs separately on matched dynamic scenarios. Report adaptation events and recovery steps. Investigate the Expert failures before recommending policy changes.
- [ ] Rerun the Python and browser suites on a fresh checkout. Update the report, demo instructions and traceability with measured results and remaining limitations. Obtain review before any release, tag or merge.
