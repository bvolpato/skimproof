# Research behind the design

This page gives the source of each design rule, what the source does not show, and how much of it was read. Agents read 63 sources and copied 571 supporting quotes. A script confirmed that each quote is verbatim in the local text of its source. The passages behind the most important numbers were then read a second time. Access: 51 full text, 5 partial, 7 abstract only.

No study tests this combination of methods. The design has support for its parts, and [step 1](../evals/RESULTS.md) tests the whole.

## Reading

| Rule | Evidence | Limit |
|---|---|---|
| Reduce the words. Do not speed up the display. | It is unlikely that readers can double or triple their speed and understand as well. Skimmers at about twice normal speed lost main points and details equally ([Rayner 2016](https://doi.org/10.1177/1529100615623267), full) | It tests no summaries |
| Write connected sentences with headings, also for experts. | Skilled, high-knowledge adults remembered more from cohesive text, .77 against .61, d = 0.65 ([O'Reilly and McNamara 2007](https://doi.org/10.1080/01638530709336895), full) | One text. The gain was on text-based questions only |
| Choose main points, and expect equal results for those points only. | Summaries at one fifth of the length, studied for 15 minutes, matched 45 minutes with the text: no significant difference ([Reder and Anderson 1980](https://doi.org/10.1016/S0022-5371(80)90122-X), full) | Each question could be answered from the summary. Where summaries won, study time was equal |
| Say what the brief leaves out, and where to read the source. | A generic summary in place of the text lowered scores for strong readers, d = 0.35 on an independent split ([Etkin 2025](https://doi.org/10.3389/feduc.2025.1506752), full) | The larger d = 0.83 groups readers by the same score that is the baseline |
| Keep one exact example for a procedure. | Syntax examples helped novices and experienced users. The authors say that the 1980 and 1982 summary results do not extend to skills (Reder, Charney, and Morgan 1986, Memory & Cognition 14(1), full) | One computer manual |
| Put the decisive evidence in the brief. | 26% of participants opened the source links of a summary ([Melumad and Yun 2025](https://doi.org/10.1093/pnasnexus/pgaf316), full) | Novices on everyday topics |
| Measure time saved. Do not infer it from length. | Physicians with a summary and the record saved no significant time, p = .46, but 87.5% expected to ([Verma 2025](https://doi.org/10.1101/2025.06.02.25328807), preprint, full) | Eight physicians |
| Close the background section. Do not remove it. | More help raised scores for novices, d = 0.51, and lowered them for experts, d = -0.43 ([Tetzlaff 2025](https://doi.org/10.1016/j.learninstruc.2025.102142), full) | Not about briefs |
| Offer recall questions for a later day. | Practice tests beat rereading, g = 0.51 ([Adesope 2017](https://doi.org/10.3102/0034654316689306), full) | The often cited 0.61 includes comparisons with no study. Testing takes time |
| Do not use bold first letters. | No difference in reading time or fixations ([Snell 2024](https://doi.org/10.1016/j.actpsy.2024.104304), abstract, and [Beelders 2025](https://doi.org/10.3390/jemr18050049), full) | Partial-word bold only |

## Presentation and figures

| Rule | Evidence | Limit |
|---|---|---|
| Mark key points lightly. | Signals raise retention, g = 0.53, and transfer, g = 0.33 ([Schneider 2018](https://doi.org/10.1016/j.edurev.2017.11.001), partial) | Text-to-figure cues did not help high-knowledge learners, k = 4 ([Richter 2016](https://doi.org/10.1016/j.edurev.2015.12.003), full) |
| Put a figure next to its sentence. | Integrated layouts help, g = 0.63 ([Schroeder and Cenkci 2018](https://doi.org/10.1007/s10648-018-9435-9), abstract) | Short lessons. Moderators were not read |
| Keep few figures, one for each idea. | Graphics help comprehension, g = 0.39, or 0.28 after correction for bias. Mixed types, 0.14, had no reliable effect ([Guo 2020](https://doi.org/10.1177/2332858420901696), full) | Prior knowledge was not tested |
| Drop decoration together with its caption. | Interesting but irrelevant details lower recall, g = -0.43, or -0.28 without one co-author (Sundararajan 2018 dissertation, full). The [2020 paper](https://doi.org/10.1007/s10648-020-09522-4) gives the direction (abstract) | Almost no delayed tests |
| Look at the image before any text. | Text that contradicted the image cut GPT-4o accuracy on MathVista from 58.9 to 41.2 ([2503.02199](https://arxiv.org/abs/2503.02199), full) | Corrupted text was made on purpose |
| State printed values. Mark or omit estimated values. | GPT-4o read numbers from charts correctly 34.5% of the time on one question type; people 83.4% ([CharXiv](https://arxiv.org/abs/2406.18521), full) | Older model |
| Treat a text and figure conflict as a question. | The best model found a given conflict 65.9% of the time with the exact parts in view ([2510.16505](https://arxiv.org/abs/2510.16505), full) | No false-alarm rate |
| Keep OCR as a separate layer. | OCR text beside the image raised one model and lowered another ([2609.22628](https://arxiv.org/abs/2609.22628), full) | Whole pages, not diagrams |
| Link figures by mention first, then by caption, shared numbers, and position. | A mention pattern had 99.6% precision. About 19% of figures had no mention ([2302.12324](https://arxiv.org/abs/2302.12324), full) | Numbered figures in papers |
| Test a figure by removal. Do not show attention as proof. | Attention agrees weakly with leave-one-out ([1902.10186](https://arxiv.org/abs/1902.10186), full). Removal measures cause ([ContextCite](https://arxiv.org/abs/2409.00729), full) | Redundant layers hide each other. Remove them as a group. This is not built yet |

## Summaries and checkers

| Rule | Evidence | Limit |
|---|---|---|
| Write from units, with the source open. | Extracts alone gave 48.8% correct claims, zero-shot 60.0%, and an abstract with extracts 72.7% ([2502.00977](https://arxiv.org/abs/2502.00977), full) | One book, one model |
| Do not merge summaries. | Merging summaries can amplify errors (same source), and it scored below one-shot on automatic faithfulness ([2410.23609](https://arxiv.org/abs/2410.23609), full) | Automatic metrics |
| Give the checker the sentences around a quote. | Unfaithful-claim F1 was 0.259 with human quotes and 0.386 with the whole book for the same checker ([FABLES](https://arxiv.org/abs/2404.01261), full) | Fiction |
| Quote whole sentences. | Wider quotes, from spans to full sentences, raised automatic attribution from 72.8 to 75.0 and from 79.5 to 80.6. People verified faster, 22 s against 47 s ([2403.17104](https://arxiv.org/abs/2403.17104), full) | On summaries, human attribution was lower than for inline citation, 79.9 against 89.3 |
| Check tense, quantity, population, and force. Do not only ask for accuracy. | LLM summaries broadened claims about five times as often as people. A prompt for accuracy raised the odds, OR 1.90 ([Peters and Chin-Yee 2025](https://doi.org/10.1098/rsos.241776), full) | The accuracy effect reversed for one model |
| Do not trust a pass. | Strong checkers reach about 75% balanced accuracy ([MiniCheck](https://arxiv.org/abs/2404.10774), full) | Other tasks |
| Cover the middle of the source. | Faithfulness is lower for the middle of long inputs ([2410.23609](https://arxiv.org/abs/2410.23609), full) | Skimproof counts each sentence |
| Do not pack more units into fewer words. | Preference peaks at medium density ([Chain of Density](https://arxiv.org/abs/2309.04269), full) | News, low agreement between raters |
| Compare at equal length, with questions, not with votes. | LLM judges preferred LLM-styled text when the two texts shared few words ([2602.07673](https://arxiv.org/abs/2602.07673), full) | Ledger briefs were not tested |
| Expect a small gain. | "List claims and evidence, then write" moved human win rate over models from 0.71 to 0.66 ([2606.08000](https://arxiv.org/abs/2606.08000), full) | n = 120, no interval |

## Repositories

One agent read these sources later, so they are not in the counts at the top of this page. The tests of the tool itself are in [CODE.md](../evals/CODE.md).

| Rule | Evidence | Limit |
|---|---|---|
| Make the graph of the code complete before you improve the prompt. | CodeWiki 2.0 rose from 69.8 to 82.2 on its benchmark, mostly in C, C++, Java, and C#, where the old graph missed structure, and almost not where the analyzers did not change ([README](https://github.com/FSoft-AI4Code/CodeWiki), read) | Its authors ran it, with an LLM as the judge, and it scores what a wiki covers and not what is wrong |
| Treat build files, CI, and manifests as part of the code. | The topic build and deployment rose from 28.2 to 71.9 (same source) | Same |
| Give each file a place, and check it with a script. | CodeWiki adds a module by itself if fewer than 80% of these files have one ([guide](https://github.com/FSoft-AI4Code/CodeWiki/blob/main/guides/artifact-aware-generation.md), read) | A design, not a measured effect |
| Rank callers and callees apart, and let an agent decide. | On two Java projects, static measures of coupling that know about polymorphism found 43% to 50% of the key classes, and run traces found 90% ([Zaidman 2006](https://azaidman.github.io/publications/azaidmanICPC2006.pdf), partial) | Two projects. skimproof has no run traces |
| Give less weight to private and to very common names, and fit a budget of tokens. | The map of Aider does this ([code](https://github.com/Aider-AI/aider/blob/main/aider/repomap.py), read) | It chooses context for an edit, and no measurement was read |
| Check more than the syntax of a diagram. | In CodeWiki, the checks of diagrams that were found are about Mermaid syntax (code, partial) | Absence in the files that were read |

## Corrections to an earlier version of this page

- The first design cited summaries as better than chapters "up to 6 to 12 months later". At the longest delay the difference is not significant (.595 against .575), and the authors say that a floor effect is possible.
- The first design cited practice tests at g = 0.61. The comparison with rereading is 0.51.
- The first design said that AI summaries hurt strong readers with d = 0.83. The independent split gives 0.35.
