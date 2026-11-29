# Experiment Design and A/B Testing | LeetLLM

Source: https://leetllm.com/learn/experiment-design-ab-testing

![f03](figures/f03/view.png)
> [figure f03, inline svg, static, unplaced]
> near: SE( Δ )= n c ​ p ^ ​ c ​ (1− p ^ ​ c ​ ) ​ + n t ​ p ^ ​ t ​ (1− p ^ ​ t ​ ) ​ ​
> ocr:rapidocr: 1- / pt) / pc(1 / pt(1 / 1- / pc) / SE(Δ) / 二 / 十 / nc / nt
> ocr:apple-vision: Pc (1 - Pc) / Pt (1 - Pt) / SE (4) = / Nc / Nt

## title: Experiment Design and A/B Testing url: "https://leetllm.com/learn/experiment-design-ab-testing" content_type: lesson difficulty: Easy [s0001]

## Experiment Design and A/B Testing [s0002]

[s0003] A customer asks your support assistant why a batch export throws HTTP 429 despite spare daily quota.
[s0004] The assistant writes a polite reply, yet cites the wrong doc, streams for ten seconds, and triggers a human escalation.
[s0005] Your team proposes adding a query rewrite step before retrieval.
[s0006] How do you know it genuinely resolves more issues rather than looking nicer in cherry-picked demos?

[s0007] Building on Decoding Algorithms, we isolate this retrieval change in a live RAG assistant with an A/B test: randomly assign eligible conversations to control (raw query) or treatment (rewritten query), pin everything else, and evaluate resolution lift alongside safety, latency, and cost guardrails before shipping or rolling back.

![f01](figures/f01/view.png)
> [figure f01, image, static]
> alt: Four incoming support requests belong to three query units. Both requests for qry-021 hash to bucket 85 and stay pinned in Control (raw query); qry-001 and qry-014 hash to buckets 24 and 37 and enter Treatment (rewritten query). Both arms share the same pinned RAG index and greedy generator, then deduplicate after the 10-minute maturity window into three logged unit outcomes: 1 Control and 2 Treatment.
> caption: Only the retrieval query changes between arms. Control sends the raw user query; treatment rewrites it. Both arms share the same pinned index, prompt, and greedy decoder, logging one matured outcome per query unit.
> ocr:rapidocr: 1. Incoming stream / 2. Sticky bucket / 3. Isolated arm + shared RAG / 4. Unit log (10m) / qry-021 / first / Control / bucket 85 / qry-021 / 1 row (merged) / Raw user query / pinned (>=50) / qry-021 / retry / pinned index + greedy / bucket 24 / Treatment / qry-001 / first / qry-001 / 1 row / (<50) / Rewritten query / same index + prompt / bucket 37 / same greedy decoder / qry-014 / first / qry-014 / 1 row / (<50) / Control: 1 unit (33%) / Treatment: 2 units (67%) · 3 logged units from 4 requests
> ocr:apple-vision: 1. Incoming stream / 2. Sticky bucket / 3. Isolated arm + shared RAG / 4. Unit log (10m) / qry-021 / first / Control / bucket 85 / gry-021 1 row (merged) / Raw user query / pinned (>=50) / pinned index + greedy / qry-021 / retry / bucket 24 / Treatment / qry-001 / first / qry-001 / 1 row / (<50) / Rewritten query / same index + prompt / bucket 37 / same greedy decoder / qry-014 / first / qry-014 / 1 row / (<50) / Control: 1 unit (33%) / Treatment: 2 units (67%) • 3 logged units from 4 requests
> numbers that no sentence contains: 24, 37, 85, 33%, 67%
> link candidates: s0029 (0.26), s0010 (0.25), s0028 (0.21), s0009 (0.21)

[s0008] Only the retrieval query changes between arms.
[s0009] Control sends the raw user query; treatment rewrites it.
[s0010] Both arms share the same pinned index, prompt, and greedy decoder, logging one matured outcome per query unit.

## Isolate one change and lock the metrics [s0011]

[s0012] Control sends the raw question to rag-docs-v14; treatment rewrites it into batch export HTTP 429 burst rate limit retry configuration.
[s0013] Everything else stays pinned (index, checkpoint, prompt, greedy decoder) so outcomes reflect only the rewrite step.
[s0014] Lock your design before traffic starts:^([1])

| [s0015] Element: Randomization unit | Choice: Conversation ID (pinned on first turn)

| [s0016] Element: Primary metric | Choice: Resolved rate: usable answer and no human handoff within 10 minutes

| [s0017] Element: Guardrail: grounding | Choice: 95% CI upper bound for grounding-failure delta < +0.50 pp (non-inferiority)

| [s0018] Element: Guardrail: latency | Choice: p95 latency delta <= 150 ms (timeouts included) and absolute p95 <= 3,000 ms

| [s0019] Element: Guardrail: cost & load | Choice: Session cost delta <= $0.010 (absolute <= $0.080); handoff delta <= +0.50 pp

| [s0020] Element: Power & ship bar | Choice: +2.0 pp MDE at 80% power; ship only if 95% CI lower bound > 0, lift >= +2.0 pp, and all guardrails pass

[s0021] Notice the two tests: the primary metric checks superiority (treatment beats control), while grounding checks non-inferiority (the upper bound rules out regressions as large as +0.50 pp).

## Pin multi-turn threads and preserve SUTVA [s0022]

[s0023] Never randomize individual chat turns.
[s0024] If turn 1 runs treatment and turn 2 flips to control, context, style, and retrieved chunks leak across arms and corrupt both UX and measurement.
[s0025] Separate telemetry by granularity: attach immediate reactions (code copies, thumbs down, regenerations) to request_id, and join delayed outcomes (task resolution, escalations) back to the immutable (conversation_id, assigned_arm) key.

[s0026] Causal inference requires the Stable Unit Treatment Value Assumption (SUTVA): no interference between units and no hidden treatment versions.^([2]) In LLM products, interference sneaks in through shared customer accounts (one agent learns a fix from treatment and reuses it on control) and shared GPU / KV-cache queues (extra rewrite calls slow control requests; small canaries also suffer cold prefix-cache bias unless warm and cold latencies are tracked separately).^([3]) When spillover happens within accounts, cluster-randomize by account and account for the design effect with cluster size $m$ and intraclass correlation $\rho_{\text{ICC}}$:^([4])^([5]) $$\text{DEFF} = 1 + (m - 1)\rho_{\text{ICC}}$$ At $m = 20$ queries per account and $\rho_{\text{ICC}} = 0.10$, variance inflates $2.9\times$, nearly tripling required traffic.

[s0027] A sticky router hashes (experiment_id, conversation_id) with SHA-256 and persists the first-touch arm (via atomic insert-if-absent in production) so ramping new traffic from 10% to 50% never flips an active thread mid-conversation:

[s0028] import hashlib class StickyRouter: def __init__(self): self.assignments: dict[tuple[str, str], str] = {} def assign(self, experiment_id: str, thread_id: str, fraction: float) -> str: key = (experiment_id, thread_id) if key not in self.assignments: digest = hashlib.sha256(f"{experiment_id}:{thread_id}".encode()).digest()[:8] bucket = int.from_bytes(digest, "big") / 2**64 self.assignments[key] = "treatment" if bucket < fraction else "control" return self.assignments[key] router = StickyRouter() turn1 = router.assign("rag-query-rewrite:v1", "thread-7", fraction=0.10) # Even after enrollment ramps to 50%, thread-7 keeps its initial arm. turn2 = router.assign("rag-query-rewrite:v1", "thread-7", fraction=0.50) print(f"thread-7 turn1={turn1}, turn2 (at 50% ramp)={turn2}, pinned={turn1 == turn2}") for tid in ("qry-014", "qry-001", "qry-021"): print(f"{tid} -> {router.assign('rag-query-rewrite:v1', tid, fraction=0.50)}")

[s0029] code:
```
thread-7 turn1=control, turn2 (at 50% ramp)=control, pinned=True
qry-014 -> treatment
qry-001 -> treatment
qry-021 -> control
```

[s0030] High-risk LLM changes earn exposure progressively: offline rubric check -> shadow mode (users see control only; candidate runs side-effect-free with write tools disabled to test latency and errors) -> canary -> full pinned A/B.

### Protect the denominator: ITT and maturity windows [s0031]

[s0032] Two logging rules prevent silent bias when mapping raw events to resolution:

- [s0033] Intention-to-treat (ITT): Keep every enrolled conversation in its assigned arm, including timed-out rewrites or model fallbacks.
- [s0034] Dropping failed treatment calls discards its hardest queries and fabricates lift.

- [s0035] Wait for maturity: A session observed for only 8 minutes is pending, not unresolved.
- [s0036] Score sessions only after their full 10-minute window closes.

![f02](figures/f02/view.png)
> [figure f02, image, static]
> alt: Diagram showing Enrolled query keep assigned arm, Wait for full 10-minute window, Usable mark by deadline?, and Resolved = 0.
> ocr:rapidocr: Enrolled query / keep assigned / arm / Wait for full / 10-minute / window / Usable mark / by deadline? / yes / Human handoff / no / by deadline? / yes / no / 4 / Resolved = 0 / Resolved = 1
> ocr:apple-vision: Enrolled query / keep assigned / arm / Wait for full / 10-minute / window / Usable mark / by deadline? / yes / Human handoff / no / by deadline? / yes / no / Resolved = 0 / Resolved = 1
> link candidates: s0036 (0.33), s0016 (0.20), s0033 (0.19), s0035 (0.13)

## Lift, intervals, unit mismatches, and power planning [s0037]

[s0038] Consider a matured experiment with 2,000 queries per arm:

| [s0039] Variant: Control (raw query) | Queries: 2,000 | Resolved: 760 | Rate: 38.0% | p95 latency: 1,180 ms | Cost / session: $0.042 | Handoffs: 310 | Grounding failures: 22

| [s0040] Variant: Treatment (rewritten) | Queries: 2,000 | Resolved: 840 | Rate: 42.0% | p95 latency: 1,260 ms | Cost / session: $0.048 | Handoffs: 306 | Grounding failures: 23

[s0041] Always label units: absolute lift is $\widehat{\Delta} = 0.42 - 0.38 = +4.0\text{ pp}$, while relative lift is $0.04 / 0.38 = +10.5%$.
[s0042] Because the two arms enroll independent query sets, the standard error adds their Bernoulli variances: $$\text{SE}(\widehat{\Delta}) = \sqrt{\frac{\hat{p}_c(1 - \hat{p}_c)}{n_c} + \frac{\hat{p}t(1 - \hat{p}t)}{n_t}}$$ Before traffic starts, size sample count $n$ per arm for a minimum detectable effect (MDE) $\delta$ at two-sided $\alpha = 0.05$ and power $1 - \beta = 0.80$:^([6]) $$n \approx \frac{2p(1 - p)\left(z{1 - \alpha/2} + z{1 - \beta}\right)^2}{\delta^2}$$ Because $\delta^2$ sits in the denominator, halving MDE quadruples required traffic.
[s0043] Also watch the analysis-unit trap: if a bad SQL join replicates every query across 4 chat turns ($4\times$ rows), estimated lift stays +4.0 pp while SE falsely halves by $\sqrt{4} = 2\times$.
[s0044] Aggregate strictly to one row per randomization unit (or use cluster-robust SEs) and run across at least one full 7-day weekly cycle so weekday/weekend mix shifts do not skew results.

[s0045] from math import ceil import numpy as np from scipy.stats import norm from statsmodels.stats.power import NormalIndPower from statsmodels.stats.proportion import proportion_effectsize p_c, p_t, z = 760 / 2000, 840 / 2000, float(norm.ppf(0.975)) lift = p_t - p_c for copies, label in ((1, "unique queries (correct)"), (4, "4x turn rows (WRONG)")): se = np.sqrt((p_c * (1 - p_c) + p_t * (1 - p_t)) / (2000 * copies)) print(f"{label:26s}: lift=+{lift*100:.1f} pp, SE={se*100:.2f} pp, 95% CI=[{(lift-z*se)*100:.1f}, {(lift+z*se)*100:.1f}] pp") p0, mde = 0.38, 0.02 n_approx = ceil(2 * p0 * (1 - p0) * (z + norm.ppf(0.80)) ** 2 / mde**2) n_exact = ceil(NormalIndPower().solve_power(proportion_effectsize(p0 + mde, p0), power=0.80, alpha=0.05)) print(f"Power sizing for MDE=+2.0 pp (80% power): shortcut={n_approx:,}/arm | statsmodels={n_exact:,}/arm")

[s0046] code:
```
unique queries (correct)  : lift=+4.0 pp, SE=1.55 pp, 95% CI=[1.0, 7.0] pp
4x turn rows (WRONG)      : lift=+4.0 pp, SE=0.77 pp, 95% CI=[2.5, 5.5] pp
Power sizing for MDE=+2.0 pp (80% power): shortcut=9,246/arm | statsmodels=9,335/arm
```

## Integrity checks: SRM, peeking, and sequential tests [s0047]

[s0048] Before inspecting any lift metric, check sample ratio mismatch (SRM) on distinct randomized IDs using a chi-square goodness-of-fit test.^([1])^([7]) If a 50/50 split logs 1,650 control vs 2,350 treatment units, $\chi^2 = 122.5$ ($p \approx 1.8 \times 10^{-28}$): halt immediately and fix routing, timeout drops, or bot filters rather than reading biased outcomes.

[s0049] Next, never stop a fixed-horizon test the first time a live dashboard shows $|z| > 1.96$.
[s0050] Repeated peeking gives random-walk noise many chances to cross the boundary under a true zero effect:^([8])

[s0051] code:
```
import numpy as np
```

[s0052] from scipy.stats import chisquare, norm chi2, p_srm = chisquare([1650, 2350], f_exp=[2000, 2000]) print(f"SRM check (1650 vs 2350): chi2={chi2:.1f}, p={p_srm:.2e}, alert={bool(chi2 > 10.83)}") rng = np.random.default_rng(11) trials, looks, batch, p_true = 5_000, 20, 100, 0.40 z_cut = float(norm.ppf(0.975)) n_grid = np.arange(1, looks + 1) * batch p_c = np.cumsum(rng.binomial(batch, p_true, size=(trials, looks)), axis=1) / n_grid p_t = np.cumsum(rng.binomial(batch, p_true, size=(trials, looks)), axis=1) / n_grid se = np.sqrt((p_c * (1 - p_c) + p_t * (1 - p_t)) / n_grid) crossed = (se > 0) & (np.abs(p_t - p_c) / np.where(se > 0, se, 1.0) > z_cut) print(f"1 final look: {crossed[:, -1].mean():.1%} false wins | 20 peeks: {crossed.any(axis=1).mean():.1%} false wins")

[s0053] code:
```
SRM check (1650 vs 2350): chi2=122.5, p=1.79e-28, alert=True
1 final look: 5.3% false wins | 20 peeks: 24.7% false wins
```

![f04](figures/f04/view.png)
> [figure f04, image, static]
> alt: Side-by-side A/A peeking simulation across 5,000 zero-effect trials. Left: Trial 328 z-score trajectory crosses the +1.96 rejection boundary at look 5 (z = 2.39) yet returns inside the null band by look 20 (z = 0.90). Right: false-win rate climbs from 5.3% (264/5,000) at 1 planned final look to 14.2% at 5 looks, 19.2% at 10 looks, and 24.7% (1,236/5,000) at 20 peeks.
> caption: Under a true zero effect, peeking 20 times and stopping on the first  / ∣ / 𝑧 / ∣ / > / 1.96 / ∣z∣>1.96 crossing inflates false positives from 5.3% to 24.7%.
> ocr:rapidocr: Null A/A trajectory (Trial #328) / False-win rate (5,000 A/A runs) / z-score / 30% / 3 / Look 5: z = 2.39 (false stop) / (1,236) / 24.7% / +1.96 / 25% / 2 / 19.2% / 20% / 1 / 14.2% / 15% / 0 / Look 20: z = 0.90 (null holds) / 10% / -1 / (264) / 5.3% / 5% / 5%α / -1.96 / -2 / 0% / 5 / 10 / 15 / 20 / 1 / Interim peek index (100 units / arm per look) / Number of peeks
> ocr:apple-vision: Null AJA trajectory (Trial #328) / False-win rate (5,000 AJA runs) / z-score / 30% / 3 / Look 5: z = 2.39 (false stop) / (1,236) / 24.7% / +1.96 / 25% / 2 / 19.2% / 20% / 1 / 14.2% / 15% / Look 20:2 = 0.90 (null holds) - / 10% / - 1. / (264) / 5.3% / 5%. / .. 5% al / -1.96 / - 2 / 0% / 10 / 15 / 20 / 10 / 20 / Interim peek index (100 units / arm per look) / Number of peeks
> numbers that no sentence contains: 0%, 5%, 15%, 20%, 25%, 264, 30%, 328, 0.90, 1236, 2.39, 5000, 14.2%, 19.2%
> link candidates: s0054 (0.40), s0053 (0.35), s0049 (0.28), s0052 (0.26)

[s0054] Under a true zero effect, peeking 20 times and stopping on the first $|z| > 1.96$ crossing inflates false positives from 5.3% to 24.7%.

[s0055] The same multiplicity trap hits teams slicing across 20 segments and celebrating one $p < 0.05$ win; adjust with Bonferroni or treat slices as follow-up hypotheses.^([9]) For safe early stopping, use a sequential design:

- [s0056] Alpha spending (group sequential): Budget cumulative Type I error across information fraction $t \in (0, 1]$.
- [s0057] For a two-sided $\alpha$ test, O'Brien-Fleming spending allocates $2[1 - \Phi(\Phi^{-1}(1 - \alpha/4)/\sqrt{t})]$ per tail ($A(t) = 4[1 - \Phi(\Phi^{-1}(1 - \alpha/4)/\sqrt{t})]$ total), requiring extreme early evidence and keeping the final $z$ threshold near 1.96 (2.045 at 6 equally spaced looks for $\alpha = 0.05$).^([10])

- [s0058] mSPRT: Integrate the likelihood ratio over a mixing distribution $H(\theta)$: $\Lambda_n = \int \prod_{i=1}^n \frac{f_\theta(Y_i)}{f_0(Y_i)},dH(\theta)$.^([11]) Because $\Lambda_n$ is a nonnegative null martingale, Ville's inequality bounds $\mathbb{P}0(\sup{n \ge 1} \Lambda_n \ge 1/\alpha) \le \alpha$, yielding an always-valid p-value $p_n = \min(1, 1 / \max_{s \le n} \Lambda_s)$ calibrated at any stopping time.

## Speed up learning: CUPED and bandits [s0059]

[s0060] Instead of waiting weeks for more queries, CUPED (Controlled-experiment Using Pre-Experiment Data) subtracts predictable baseline variation using a covariate $X$ frozen before assignment (such as an account's prior-month resolution rate):^([12]) $$Y_{\text{adj}} = Y - \theta,(X - \bar{X}), \qquad \theta^* = \frac{\operatorname{Cov}(Y, X)}{\operatorname{Var}(X)}, \qquad \operatorname{Var}(Y_{\text{adj}}) = \operatorname{Var}(Y)(1 - \rho^2)$$ Because randomization keeps $\mathbb{E}[\bar{X}_t - \bar{X}_c] = 0$ and both arms share one pooled $\theta^*$, expected lift stays unbiased while variance shrinks by $\rho^2$.
[s0061] Never plug a post-assignment variable (like live rewrite latency) into CUPED, or you bias the causal effect.

[s0062] code:
```
import random
import numpy as np
from scipy.stats import pearsonr
```

[s0063] rng = random.Random(27) n = 20_000 arm = np.array([rng.randrange(2) for _ in range(n)]) prior_flag = np.array([rng.binomialvariate(1, 0.45) for _ in range(n)], dtype=float) y = np.array([rng.binomialvariate(1, 0.18 + 0.46 * int(x) + 0.04 * int(a)) for x, a in zip(prior_flag, arm)], dtype=float) theta = float(np.cov(y, prior_flag, ddof=1)[0, 1] / np.var(prior_flag, ddof=1)) y_adj = y - theta * (prior_flag - prior_flag.mean()) for name, vals in (("raw", y), ("CUPED", y_adj)): c, t = vals[arm == 0], vals[arm == 1] lift = float(t.mean() - c.mean()) se = float(np.sqrt(c.var(ddof=1) / len(c) + t.var(ddof=1) / len(t))) print(f"{name:5s}: lift=+{lift*100:.2f} pp, SE={se*100:.2f} pp, 95% CI=[{(lift-1.96*se)*100:.2f}, {(lift+1.96*se)*100:.2f}] pp") print(f"correlation={pearsonr(y, prior_flag)[0]:.3f} | variance reduced={1 - y_adj.var(ddof=1)/y.var(ddof=1):.1%}")

[s0064] code:
```
raw  : lift=+4.68 pp, SE=0.70 pp, 95% CI=[3.32, 6.04] pp
CUPED: lift=+4.39 pp, SE=0.61 pp, 95% CI=[3.19, 5.59] pp
correlation=0.470 | variance reduced=22.1%
```

![f05](figures/f05/view.png)
> [figure f05, image, static]
> alt: Side-by-side CUPED comparison across 20,000 units with pre-experiment covariate correlation rho = 0.470 and pooled theta = 0.465. Left: 95% confidence interval tightens from Raw +4.68 pp [3.32, 6.04] (SE 0.70, half-width 1.36 pp) to CUPED +4.39 pp [3.19, 5.59] (SE 0.61, half-width 1.20 pp). Right: pooled outcome variance splits cleanly into 77.9% residual variance kept and 22.1% removed by X.
> caption: Adjusting with a pre-experiment covariate ( / 𝜌 / = / 0.470 / ρ=0.470) cuts outcome variance by 22.1% and tightens the 95% confidence interval half-width from 1.36 pp to 1.20 pp.
> ocr:rapidocr: 95% CI tightening (n = 20,000) / Pooled variance split / Var(Yadj) = Var(Y)(1 − ρ2) / Removed by X / +4.68 / pp / Raw / SE 0.70 pp / 77.9% / 22.1% / 3.32 / ±1.36 / pp / 19 / 04 / Residual kept / +4.39 / pp / CUPED / SE 0.61 pp / 3.19 / 5.59 / ±1.20 / pp / Covariate corr. ρ / Pooled θ* / 0.465 / +3.0 / +4.0 / +5.0 / +6.0 / 1.36 → 1.20 pp / Cl half-width drop / Estimated resolution lift (pp)
> ocr:apple-vision: Pooled variance split / 95% / tening (n / 20 / ,000) / Var(Yadi) = Var(Y) (1 -p') / Removed by X / +4.68 pp / Raw / —O- / SE 0.70 pp / 77.9% / 22.1% / 3.32 / 11.36 pp / 6.04 / Residual kept / +4.39 pp / CUPED / -O- / SE 0.61 pp / 3.19 / 11.20 pp / 5.59 / Covariate corr. p / 8.478 / 0.465 / Pooled 0* / +3.0 / +4.0 / +5. 0 / +6.0 / Cl half-width drop / 1.36 → 1.20 pp / Estimated resolution lift (pp)
> numbers that no sentence contains: 6.0, 0.465, 77.9%
> link candidates: s0065 (0.46), s0064 (0.40), s0063 (0.28), s0090 (0.15)

[s0065] Adjusting with a pre-experiment covariate ($\rho = 0.470$) cuts outcome variance by 22.1% and tightens the 95% confidence interval half-width from 1.36 pp to 1.20 pp.

[s0066] When your goal is minimizing cumulative regret $R(T) = \sum_{t=1}^T (\mu^* - \mu_{a_t})$ across transient variants (headlines or rotating prompts), a multi-armed bandit such as Thompson Sampling updates each arm's $\operatorname{Beta}(\alpha_k, \beta_k)$ posterior and routes to the highest posterior draw.^([13]) Over 2,000 requests (38% vs 42%), it routes roughly 77% of traffic on average (median ~83%) to the stronger arm automatically, trading off adaptive-stopping bias in naive means and thinner guardrail traffic unless you log propensities and use adaptive estimators.^([14])

## Paired evaluation and the offline-to-online judge gap [s0067]

[s0068] Because prompt difficulty varies wildly in LLM workloads, offline evaluations gain precision by pairing both models on the exact same prompt (or search interleaving for ranked lists),^([15]) subtracting $2\operatorname{Cov}(Y_T, Y_C)$ from difference variance.

[s0069] Offline screens never settle live traffic.
[s0070] Bridging the offline-to-online gap keeps two mechanisms distinct:

| [s0071] Mechanism: Inline guardrail | Timing: Synchronous, in request path | Role: Block unsafe text or broken schemas before release (requires buffering streamed tokens) | Latency impact: Inside user latency budget

| [s0072] Mechanism: Online LLM-as-a-judge | Timing: Asynchronous, on sampled traces | Role: Track quality and grounding drift off the critical path using the same pinned rubric | Latency impact: Zero direct request delay

[s0073] Treat LLM judges as triage, never ground truth.
[s0074] Always randomize A/B display order to cancel position bias, slice disagreements by length for verbosity bias, isolate untrusted candidate text inside escaped JSON with zero tools (preventing prompt injection against the judge), and calibrate the pinned judge against rotating human labels.^([16])

[s0075] Measure both chance-corrected Cohen's kappa $\kappa = (p_o - p_e) / (1 - p_e)$ and a 95% Wilson CI on human-judge agreement before trusting judge trends online.
[s0076] Watch an 8-example calibration check fall short of an 80% threshold:

[s0077] code:
```
import numpy as np
from scipy.stats import norm
```

[s0078] human = np.array(["A", "B", "A", "TIE", "B", "A", "B", "B"]) judge = np.array(["A", "B", "B", "TIE", "B", "A", "A", "B"]) n = len(human) agree = float(np.mean(human == judge)) p_exp = sum(float(np.mean(human == c) * np.mean(judge == c)) for c in ("A", "B", "TIE")) kappa = (agree - p_exp) / (1.0 - p_exp) z = float(norm.ppf(0.975)) denom = 1.0 + z**2 / n center = (agree + z**2 / (2.0 * n)) / denom margin = (z / denom) * np.sqrt((agree * (1.0 - agree) + z**2 / (4.0 * n)) / n) print(f"agreement: {int(np.sum(human == judge))}/{n} = {agree:.1%} (95% Wilson CI [{center-margin:.1%}, {center+margin:.1%}])") print(f"Cohen's kappa: {kappa:.3f} | verdict: {'enable online judge' if agree >= 0.80 else 'recalibrate judge'}")

[s0079] code:
```
agreement: 6/8 = 75.0% (95% Wilson CI [40.9%, 92.9%])
Cohen's kappa: 0.579 | verdict: recalibrate judge
```

[s0080] 6/8 = 75.0% ($\kappa = 0.579$) spans [40.9%, 92.9%] and misses the 80% bar, halting judge trust until the rubric is recalibrated.

## Joint quality, latency, and cost guardrails [s0081]

[s0082] Verbose reasoning chains or extra rewrite hops can buy +4.0 pp resolution at unacceptable latency or inference spend.
[s0083] Put quality, latency, and unit cost inside one unified launch decision:

- [s0084] Name streaming latencies precisely: track Time to First Token (TTFT), inter-token latency (ITL), and TPOT = (latency - TTFT) / (output_tokens - 1), pinned to the exact same client definition across arms.^([17])

- [s0085] Pair relative non-inferiority with absolute SLO ceilings: compare treatment against concurrent control (never stale historical baselines), and halt if both arms breach an absolute ceiling (two arms both at 3.5s against a 3.0s SLO have zero delta yet still fail users).

- [s0086] Pause on missing telemetry: if cost or safety telemetry reports None or NaN, pause exposure immediately rather than assuming pass.

[s0087] Combine every check on our 2,000-query worked experiment into one transparent launch scorecard:

[s0088] from statsmodels.stats.proportion import confint_proportions_2indep report = { "control": {"n": 2000, "resolved": 760, "p95_ms": 1180, "cost_usd": 0.042, "handoffs": 310, "grounding_fail": 22}, "treatment": {"n": 2000, "resolved": 840, "p95_ms": 1260, "cost_usd": 0.048, "handoffs": 306, "grounding_fail": 23}, "min_ship_lift": 0.02, "srm_alert": False, } if report["srm_alert"]: raise ValueError("Investigate SRM before reading lift") c, t = report["control"], report["treatment"] lift = t["resolved"] / t["n"] - c["resolved"] / c["n"] lift_lo, _ = confint_proportions_2indep(t["resolved"], t["n"], c["resolved"], c["n"], method="wald", compare="diff") ground_delta = t["grounding_fail"] / t["n"] - c["grounding_fail"] / c["n"] _, ground_hi = confint_proportions_2indep(t["grounding_fail"], t["n"], c["grounding_fail"], c["n"], method="wald", compare="diff") lat_delta = t["p95_ms"] - c["p95_ms"] cost_delta = t["cost_usd"] - c["cost_usd"] handoff_delta = t["handoffs"] / t["n"] - c["handoffs"] / c["n"] checks = { "traffic_integrity": not report["srm_alert"], "positive_lift_interval": lift_lo > 0, "observed_lift_threshold": lift >= report["min_ship_lift"], "latency_delta_and_slo": lat_delta <= 150 and t["p95_ms"] <= 3000, "cost_per_session_budget": cost_delta <= 0.010 and t["cost_usd"] <= 0.080, "handoff_budget": handoff_delta <= 0.005, "grounding_noninferiority": ground_hi < 0.005, } for name, ok in checks.items(): print(f"{name:26s}: {'PASS' if ok else 'FAIL'}") print(f"lift=+{lift*100:.1f} pp (lo=+{lift_lo*100:.1f} pp) | latency=+{lat_delta} ms | cost=+${cost_delta:.3f} | grounding=+{ground_delta*100:.2f} pp (hi=+{ground_hi*100:.2f} pp)") print("decision:", "SHIP" if all(checks.values()) else "HOLD AND INVESTIGATE")

[s0089] code:
```
traffic_integrity         : PASS
positive_lift_interval    : PASS
observed_lift_threshold   : PASS
latency_delta_and_slo     : PASS
cost_per_session_budget   : PASS
handoff_budget            : PASS
grounding_noninferiority  : FAIL
lift=+4.0 pp (lo=+1.0 pp) | latency=+80 ms | cost=+$0.006 | grounding=+0.05 pp (hi=+0.70 pp)
decision: HOLD AND INVESTIGATE
```

![f06](figures/f06/view.png)
> [figure f06, image, static]
> alt: Multi-metric launch forest plot for the 2,000-query RAG experiment. Resolution lift (+4.0 pp, 95% CI [+1.0, +7.0]) clears zero and the +2.0 pp target (PASS). Grounding failure delta (+0.05 pp, 95% CI [-0.60, +0.70]) crosses the +0.50 pp harm ceiling (HOLD). p95 latency (+80 ms vs +150 ms limit), session cost (+$0.006 vs +$0.010 limit), and human handoffs (-0.20 pp vs +0.50 pp limit) all pass, yet the grounding upper bound holds launch.
> caption: Resolution lift (+4.0 pp), latency (+80 ms), and session cost (+$0.006) clear their targets, yet the grounding-failure upper bound (+0.70 pp) crosses the +0.50 pp non-inferiority budget, holding the launch for more evidence.
> ocr:rapidocr: Observed effect vs decision boundary (n = 2,000 / arm) / Gate / Metric & role / target >= +2.0 pp / +4.0 pp [+1.0, +7.0] / Resolution lift / PASS / Primary (superiority) / 0 / +2 / +4 / +6 / +8 / harm limit +0.50 pp / +0.05 pp [-0.60, +0.70] / Grounding fail / HOLD / 95% upper < +0.50 pp / -1.0 / -0.5 / +0.5 / +1.0 / 0 / max +150 ms / p95 latency / PASS / ms / Delta & absolute SLO / 0 ms / +50 / +100 / +150 / +200 / Cost & handoffs / PASS / Unit budget screens / Cost +$0.006 (limit ≤ $0.010) / Handoffs -0.20 pp (limit ≤ +0.50)
> ocr:apple-vision: Metric & role / Observed effect vs decision boundary (n = 2,000 / arm) / Gate / target >= +2.0 pp / +4.0 pp [+1.0, +7.0] / Resolution lift / PASS / Primary (superiority) / 0 l / +2 / +6 / +8 / +0.05 pp [-0.60, +0.70] / harm limit +0.50 pp / Grounding fail / HOLD / 95% upper < +0.50 pp / -0.5 / -1.0 / +0.5 / +1.0 / max +150 ms / p95 latency / - 8 0 / ms (1,260) / ms) / PASS / Delta & absolute SLO / +50 / • ms / +100 / +150 / +200 / COSI / andors / PASS / Unit budget screens / Cost +$0.006 (limit ≤ / $0.010) / Handoffs -0.20 pp (limit ≤ / +0.50)
> numbers that no sentence contains: 0.5, 0ms, 200, 0.20
> link candidates: s0090 (0.45), s0089 (0.37), s0088 (0.30), s0017 (0.25)

[s0090] Resolution lift (+4.0 pp), latency (+80 ms), and session cost (+$0.006) clear their targets, yet the grounding-failure upper bound (+0.70 pp) crosses the +0.50 pp non-inferiority budget, holding the launch for more evidence.

[s0091] Even though grounding failures barely moved (1.10% vs 1.15%, +0.05 pp), at 22 vs 23 failures per 2,000 queries the 95% interval spans [-0.60, +0.70] pp and cannot rule out a +0.50 pp regression.
[s0092] Never extend a fixed-horizon test quietly until it passes; run a powered confirmatory test or predeclared sequential design.^([11])

[s0093] Key insight

[s0094] Statistical significance on one primary metric never overrides broken randomization (SRM), uncalibrated judges, or an unconfirmed safety, latency, or unit-cost guardrail.

## References [s0095]

- [s0096] Trustworthy Online Controlled Experiments: A Practical Guide to A/B Testing.

- [s0097] Causal Inference: What If

- [s0098] Efficient Memory Management for Large Language Model Serving with PagedAttention.

- [s0099] Changing cluster composition in cluster randomised controlled trials: design and analysis considerations

- [s0100] Why Tenant-Randomized A/B Test is Challenging and Tenant-Pairing May Not Work

- [s0101] power_proportions_2indep

- [s0102] Diagnosing Sample Ratio Mismatch in A/B Testing

- [s0103] Peeking at A/B Tests: Why it matters, and what to do about it.

- [s0104] NIST/SEMATECH e-Handbook: Bonferroni's Method

- [s0105] gsDesign: Lan-DeMets spending functions and sequential boundaries

- [s0106] Always Valid Inference: Continuous Monitoring of A/B Tests

- [s0107] Improving the Sensitivity of Online Controlled Experiments by Utilizing Pre-Experiment Data (CUPED)

- [s0108] A Tutorial on Thompson Sampling

- [s0109] Are sample means in multi-armed bandits positively or negatively biased?

- [s0110] Large-scale Validation and Analysis of Interleaved Search Evaluation.

- [s0111] Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena.

- [s0112] vLLM Serving Benchmark: Client Queue and Metric Accounting
