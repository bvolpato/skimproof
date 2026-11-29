# A/B testing an LLM change

## Answer

**Rule:** a significant primary metric never overrides broken randomization, uncalibrated judges, or an unconfirmed safety, latency, or cost guardrail. [u01]
The worked example (query rewrite before RAG retrieval) gained +4.0 pp resolution, yet unconfirmed grounding means **HOLD**. [u02 u34]

## Lock the design first

- Change one thing; pin index, checkpoint, prompt, greedy decoder. [u03]
- Randomize by conversation, never turn. [u04]
- Hash (experiment, conversation) and persist first arm, so ramping 10% → 50% never flips threads. [u05]

![Four requests become three logged units; the qry-021 retry stays in control](f01)

- Primary: usable answer and no human handoff within 10 minutes. [u06]
- Here, ship only if lift's 95% CI lower bound >0, lift ≥+2.0 pp, and all guardrails pass. [u07]
- Guardrails: grounding-failure delta 95% CI upper bound <+0.50 pp (non-inferiority); p95 delta ≤150 ms (timeouts included) and ≤3,000 ms absolute; session cost delta ≤$0.010 and ≤$0.080 absolute; handoff delta ≤+0.50 pp. [u08]
- High-risk rollout: offline → shadow (write tools disabled) → canary → full A/B. [u09]

- **Interference:** shared accounts and GPU/KV-cache queues leak effects. [u10]
- For account spillover, cluster-randomize: DEFF = 1+(m−1)ρ_ICC; m=20, ρ_ICC=0.10 gives 2.9× variance. [u11]
- Small canaries suffer cold prefix-cache bias; track warm and cold latency separately. [u12]
- **Intention-to-treat:** keep timeouts and fallbacks in their arm; dropping failed treatment calls fabricates lift. [u13]
- **Maturity:** score only after the full 10 minutes; earlier is pending. [u14]

![Resolved = 1 only with a usable mark and no handoff by the deadline](f02)

## Statistics

- 2,000 per arm: 38.0% → 42.0% (10.5% relative), SE 1.55 pp, 95% CI [1.0, 7.0]. [u15 u16]
- Duplicating rows 4× falsely halves SE. [u17]
- Keep one row per randomization unit; run at least 7 days. [u18]
- MDE +2.0 pp at 80% power needs 9,246–9,335 per arm; halving MDE quadruples traffic. [u19]
- Check SRM before lift: at 50/50, 1,650 vs 2,350 gives χ²=122.5, so halt and fix. [u20]
- Don't stop fixed-horizon tests at first |z|>1.96; use alpha spending (O'Brien-Fleming: extreme early evidence, final z near 1.96) or mSPRT (p-values valid at any stopping time). [u21]
- Adjust segment slices (Bonferroni). [u22]

![A null run crosses at look 5 (z=2.39), ends at 0.90; false wins rise 5.3%, 14.2%, 19.2%, 24.7% at 1, 5, 10, 20 looks](f04)

- **CUPED** uses a pre-assignment covariate; variance falls by ρ². [u24]
- Post-assignment covariates bias CUPED. [u25]
- At n=20,000, ρ=0.470 removed 22.1%; CI half-width 1.36 → 1.20 pp. [u26]

![CUPED narrows the interval: raw +4.68 (3.32 to 6.04), CUPED +4.39 (3.19 to 5.59)](f05)

- **Bandits** (Thompson) minimize regret (averaging about 77% of traffic to better arm over 2,000 requests, 38% vs 42%), but bias naive means and thin guardrail traffic unless you log propensities and use adaptive estimators. [u28]

## Judges

Pair offline comparisons on identical prompts to cut variance, but offline screens never settle live traffic. [u29]
Inline guardrails block synchronously; LLM judges run asynchronously as triage, not truth. [u30]
Randomize order, check length bias, isolate candidate text, calibrate against humans. [u31]
Measure kappa and Wilson CI: 6/8 agreement (κ=0.579, CI [40.9%, 92.9%]) misses 80%, so recalibrate. [u32]

## Launch decision

![Lift, latency, cost, and handoffs pass; the grounding interval crosses the +0.50 pp harm limit](f06)

Latency +80 ms, cost +$0.006, handoffs −0.20 pp pass. [u33]
Grounding failures (22 vs 23) differ +0.05 pp, but 95% CI [−0.60, +0.70] cannot exclude +0.50. [u34]

- Don't quietly extend; run a powered confirmatory test or predeclared sequential design. [u35]
- Compare with concurrent control; halt if both arms breach an SLO. [u36]
- Missing cost/safety telemetry means pause. [u37]
- Define TTFT, ITL, and TPOT identically across arms. [u38]
