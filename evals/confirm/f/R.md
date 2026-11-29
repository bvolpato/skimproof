# A/B testing an LLM change

**Rule:** a significant primary metric never overrides broken randomization, uncalibrated judges, or an unconfirmed safety, latency, or cost guardrail. The worked example (query rewrite before RAG retrieval) gains +4.0 pp resolution, yet the decision is **HOLD**.

## Lock the design first

- Change one thing; pin index, checkpoint, prompt, greedy decoder.
- Randomize by conversation, never turn. Hash (experiment, conversation) and persist the first arm, so ramping 10% → 50% never flips active threads.
- Primary: usable answer and no human handoff within 10 minutes.
- Ship only if the lift's 95% CI lower bound >0, lift ≥+2.0 pp, and all guardrails pass: grounding-failure delta 95% CI upper bound <+0.50 pp (non-inferiority); p95 delta ≤150 ms (timeouts included) and ≤3,000 ms absolute; session cost delta ≤$0.010 and ≤$0.080 absolute; handoff delta ≤+0.50 pp.
- High-risk changes: offline → shadow (write tools disabled) → canary → full A/B.

![Four requests become three logged units; the qry-021 retry stays in control](f01)

- **Interference:** shared accounts and GPU/KV-cache queues leak effects. For account spillover, cluster-randomize: DEFF = 1+(m−1)ρ; m=20, ρ=0.10 gives 2.9× variance. Track small-canary warm/cold prefix-cache latency separately.
- **Intention-to-treat:** keep timeouts and fallbacks in their arm; dropping failed treatment calls fabricates lift.
- **Maturity:** score only after the full 10 minutes; earlier is pending.

![Resolved = 1 only with a usable mark and no handoff by the deadline](f02)

## Statistics

- 2,000 per arm: 38.0% → 42.0%, SE 1.55 pp, 95% CI [1.0, 7.0]. Relative lift: 10.5%.
- Duplicating rows 4× falsely halves SE. Keep one row per randomization unit (or cluster-robust SEs); run at least one full week.
- MDE +2.0 pp at 80% power (38% baseline) needs about 9,300 per arm; halving MDE quadruples traffic.
- Check SRM before lift: 1,650 vs 2,350 under 50/50 gives χ²=122.5: halt and fix.
- Don't stop fixed-horizon tests at first |z|>1.96; use alpha spending (O'Brien-Fleming: extreme early evidence, final z near 1.96) or mSPRT (p-values valid at any stopping time). Adjust segment slices (Bonferroni).

![A null run crosses at look 5 (z=2.39), ends at 0.90; false wins rise 5.3%, 14.2%, 19.2%, 24.7% at 1, 5, 10, 20 looks](f04)

- **CUPED** uses a pre-assignment covariate; variance falls by ρ². Post-assignment variables bias the effect. Simulated ρ=0.470 removes 22.1%; CI half-width 1.36 → 1.20 pp.

![CUPED narrows the interval: raw +4.68 [3.32, 6.04], CUPED +4.39 [3.19, 5.59]](f05)

- **Bandits** (Thompson) minimize regret (on average about 77% of 2,000 requests to the stronger arm), but bias naive means and thin guardrail traffic unless you log propensities and use adaptive estimators.

## Judges

Pair offline comparisons on identical prompts; offline screens never settle live traffic. Inline guardrails block synchronously; LLM judges run asynchronously as triage, not truth. Randomize order, check length bias, isolate candidate text in escaped JSON without tools, calibrate against humans. Report kappa and Wilson CI: 6/8 agreement (κ=0.579, CI [40.9%, 92.9%]) misses 80%, so recalibrate.

## Launch decision

![Lift, latency, cost, and handoffs pass; the grounding interval crosses the +0.50 pp harm limit](f06)

Latency +80 ms, cost +$0.006, and handoffs −0.20 pp pass. Grounding failures (22 vs 23) differ +0.05 pp, but CI [−0.60, +0.70] cannot exclude +0.50.

- Don't quietly extend; run a powered confirmatory test or predeclared sequential design.
- Compare with concurrent control; halt if both arms breach an absolute ceiling. Missing cost/safety telemetry means pause. Define TTFT/ITL/TPOT identically across arms.
