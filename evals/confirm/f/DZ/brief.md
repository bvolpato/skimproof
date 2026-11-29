# A/B testing an LLM change

## Answer

**Rule:** a significant primary metric never overrides broken randomization, uncalibrated judges, or an unconfirmed safety, latency, or cost guardrail. [u01]
The worked example (query rewrite before RAG retrieval) gains +4.0 pp resolution, yet the decision is **HOLD** on grounding. [u02 u43]

## Lock the design first

- Change one thing; pin index, checkpoint, prompt, greedy decoder. [u03]
- Randomize by conversation, never turn. [u04]
- Hash (experiment, conversation) and persist first arm, so ramping 10% → 50% never flips threads. [u05]

![Four requests become three logged units; the qry-021 retry stays in control](f01)

- Primary: usable answer and no human handoff within 10 minutes. [u06]
- Ship only if lift's 95% CI lower bound >0, lift ≥+2.0 pp, and all guardrails pass: grounding-failure delta upper bound <+0.50 pp (non-inferiority); p95 delta ≤150 ms and ≤3,000 ms absolute; session cost delta ≤$0.010 and ≤$0.080 absolute; handoff delta ≤+0.50 pp. [u07 u08 u09 u10]
- High-risk rollout: offline → shadow (write tools disabled) → canary → full A/B. [u11]

- **Interference:** shared accounts and GPU/KV-cache queues leak effects. [u12]
- For account spillover, cluster-randomize: DEFF = 1+(m−1)ρ; m=20, ρ=0.10 gives 2.9× variance. [u13]
- Small canaries suffer cold prefix-cache bias; track warm and cold latency separately. [u14]
- **Intention-to-treat:** keep timeouts and fallbacks in their arm; dropping them fabricates lift. [u15]
- **Maturity:** score only after full 10 minutes; earlier is pending. [u16]

![Resolved = 1 only with a usable mark and no handoff by the deadline](f02)

## Statistics

- 2,000 per arm: 38.0% → 42.0% (10.5% relative), SE 1.55 pp, CI [1.0, 7.0]. [u18 u19]
- Duplicating rows 4× falsely halves SE. [u20]
- Keep one row per randomization unit; run at least 7 days. [u21]
- MDE +2.0 pp from 38.0% at 80% power needs 9,246 (shortcut) or 9,335 (statsmodels) per arm; halving MDE quadruples traffic. [u22 u23]
- Check SRM before lift: 1,650 vs 2,350 at 50/50 gives χ²=122.5: halt and fix. [u24]
- Don't stop fixed-horizon tests at first |z|>1.96; use alpha spending (O'Brien-Fleming: extreme early evidence, final z near 1.96) or mSPRT (p-values valid at any stopping time). [u25 u26 u27]
- Adjust segment slices (Bonferroni) or treat as follow-up hypotheses. [u28]

![A null run crosses at look 5 (z=2.39), ends at 0.90; false wins rise 5.3%, 14.2%, 19.2%, 24.7% at 1, 5, 10, 20 looks](f04)

- **CUPED** uses a pre-assignment covariate; variance falls by ρ². [u29]
- Post-assignment variables bias CUPED. [u30]
- Here ρ=0.470 removes 22.1%; CI half-width 1.36 → 1.20 pp. [u31]

![CUPED narrows the interval: raw +4.68 (3.32, 6.04), CUPED +4.39 (3.19, 5.59)](f05)

- **Bandits** (Thompson) minimize regret (on average about 77% of traffic to the better arm over 2,000 requests at 38% vs 42%), but bias naive means and thin guardrail traffic unless you log propensities and use adaptive estimators. [u32 u33]

## Judges

Pair offline comparisons on identical prompts to cut variance, but offline screens never settle live traffic. [u34 u35]
Inline guardrails block synchronously; LLM judges run asynchronously as triage, not truth. [u36 u37]
Randomize order, check length bias, sandbox candidate text, calibrate against rotating human labels. [u38]
Report kappa and Wilson CI: 6/8 agreement (κ=0.579, CI [40.9%, 92.9%]) misses 80%: recalibrate. [u39 u40]

## Launch decision

![Lift, latency, cost, and handoffs pass; the grounding interval crosses the +0.50 pp harm limit](f06)

Latency +80 ms, cost +$0.006, handoffs −0.20 pp pass. [u41 u42]
Grounding failures (22 vs 23) differ +0.05 pp, but CI [−0.60, +0.70] cannot exclude +0.50. [u43]

- Don't quietly extend; run powered confirmatory test or predeclared sequential design. [u44]
- Compare with concurrent control; halt if both arms breach SLO. [u45]
- Missing cost/safety telemetry: pause. [u46]
- Define TTFT, ITL, TPOT identically across arms. [u47]
