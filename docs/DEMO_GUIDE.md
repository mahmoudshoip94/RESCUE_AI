# RESCUE AI — final demonstration guide

1. Mahmoud: introduce simulated rescue problem, grid, six actions, state, reward and termination. Explain blocked routes, hazard costs, stochastic movement and time/energy budgets.
2. Basel: show Q-Learning update, training logs and online experiment. Explain why a frozen Q-table cannot generalize to the unseen map. In GUI switch Online Q-Learning to Changed (unseen); repeat missions. Show recorded adaptation plot rather than expecting immediate success.
3. Mohamed: compare SARSA and Expected SARSA, show hierarchical mode and explain goal-level SMDP target, goal-conditioned low policy and hard-scenario limitations.
4. Shahd: open GUI; run Ensemble on Easy; display actual telemetry, step and pause. Use a tested WAV command or live microphone after human training. Turn on speech and demonstrate status, events, and start/pause/reset. Disclose if only synthetic audio is being demonstrated.
5. Rawan: explain Q-value averaging, held-out scenarios, shared seeds and learning curves. Show hard-map ensemble performance, adaptive difficulty plot and automatic level changes. Compare results without claiming every mode is superior.

Before presenting: run tests, launch all modes locally, collect real speaker data, test speakers/microphone, verify report matches final models, rehearse and keep a local copy of the plots.

## Likely discussion questions
- Why RL? Each action consumes time/energy and changes future rescue opportunities; rewards arrive sequentially.
- What is a policy? A mapping from observed states to a distribution over actions. Evaluation uses greedy decisions with seeded random tie-breaking.
- Why three algorithms? Q-Learning uses max next value; SARSA uses the next sampled action; Expected SARSA uses the expectation under the epsilon-greedy policy. All are temporal-difference approaches.
- Is ensemble a fourth trained agent? No. It averages three saved Q-value vectors at decision time.
- Why potential shaping? Dense feedback accelerates reward propagation, without replacing the base rescue objective; base rewards are used for metrics.
- Why poor unseen-map results? Map ID is part of the tabular state, so unseen states start with zero Q-values and ties are random. Online learning updates those values with experience.
- What is multi-agent interaction? Both robots share mission progress and team reward; each has own state-action values and penalties; sequential resolution with alternating priority prevents occupying the same cell.
- What makes hierarchical RL genuine? Both the high-level goal policy and goal-conditioned low-level action policy are learned; high-level updates discount reward over the duration of a subgoal.
- What makes adaptive difficulty automatic? Success rate and average reward over each 20-episode window drive bounded level changes.
- Why MFCC and GMM-HMM? MFCC compresses the spectral envelope; Gaussian mixtures model acoustic distributions; HMM transitions model time progression through commands.
