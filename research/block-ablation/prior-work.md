# Individual transformer blocks and task sensitivity

2026-12-18 follow-up to the [fixed-depth study](../gpt-oss-depth/prior-work.md). E001-D2 asks which behaviors depend on individual layers across models. This is a research record. No run authorization.

## Decision

There is direct evidence of different task sensitivities to whole-block ablation. Reuse those results for that general question. A useful remaining test is whether a difference survives on paired inputs with the same response format, answer options, correct answer positions and scoring, within and across independently trained families. This could narrow a coding deficit to a particular operation. It cannot identify a universal location for a faculty.

Keep three questions separate.

| Question | Intervention | Defensible result |
| --- | --- | --- |
| How far can a model stop early? | Drop a suffix and use the normal readout earlier | Performance of that truncated system |
| Which block contributes in context? | Replace just its residual transformation with identity and run every other block at its original index | Sensitivity of this behavior to this intervention |
| What computation explains a deficit? | Test controlled counterfactuals and separate components, including a targeted restoration or rescue | Evidence for a mechanism if rival accounts fail |

Ablation removes a contribution in a particular context. A downstream block may depend on the scale or format of its input. A second pathway may compensate for removal. Neither a large loss nor a null result uniquely identifies where a function lives. Improvements after removal are informative.

## Evidence

[VA] marks direct abstract inspection. Primary text inspected at the locations named. Findings below are reported by the authors. We have not reproduced them.

| Source | Evidence | What remains open |
| --- | --- | --- |
| [VA] [Nepal et al., 2025, Layer Importance for Mathematical Reasoning is Forged in Pre-Training and Invariant after Post-Training](https://arxiv.org/abs/2506.22638), [v2 §3.1, Figs. 1–2](https://arxiv.org/html/2506.22638v2) | In Qwen2.5-7B and Llama-3.1-8B variants they report sharp arithmetic losses at particular blocks and more diffuse effects on TriviaQA. Some deletions disrupted coherence more generally. | Strong precedent for the central idea. Different prompts, output lengths and difficulties limit identification of the affected operation. Their layer numbers do not transfer automatically. |
| [VA] [Shrestha et al., 2026, On the Limits of Layer Pruning for Generative Reasoning in Large Language Models](https://arxiv.org/abs/2602.01997), [v5 Fig. 3](https://arxiv.org/html/2602.01997v5) | Compares single-block removal across GSM8K, HumanEval+ and XSUM on Qwen, Llama and Mistral. Some deletions hurt reasoning and coding especially strongly. | Already addresses broad cross-task sensitivity. Shared authors, models and benchmarks with Nepal et al. limit independence. Different scoring metrics across tasks. |
| [VA] [Zhang, Dong and Kawaguchi, 2024, Investigating Layer Importance in Large Language Models](https://arxiv.org/abs/2409.14381), [v1 Figs. 1–3](https://arxiv.org/html/2409.14381v1) | Compares individual ablations and contribution estimates across subsets. The units include attention and feed-forward sublayers. | Contribution in an intact network differs from contribution averaged across many disrupted networks. Distinguish a sublayer from a full residual block. |
| [VA] [Wu, Geiger and Millière, 2025, How Do Transformers Learn Variable Binding in Symbolic Programs?](https://arxiv.org/abs/2505.20896), [v2 Figs. 1–3 and shortcut analysis](https://arxiv.org/html/2505.20896v2) | A 37.8M transformer trained from scratch learned to trace assignments. Early-line heuristics can look successful on longer chains. | Useful task and failure mode. Does the contrast persist under individual whole-block skips in pretrained models with balanced locations? |
| [VA] [Chen et al., 2026, From Brewing to Resolution: Tracing the Internal Lifecycle of Code Reasoning in LLMs](https://arxiv.org/abs/2606.17648), [v3 Fig. 1, Appendices C–D](https://arxiv.org/html/2606.17648v3) | Separates decodability from readiness to answer across code tasks. Appendix C checks digit preference and attention blocking. | Reading a representation and testing dependence on a single block are different interventions. The HTML heading differs from the abstract title used here. |
| [VA] [Xu, 2026, Pattern Selectivity is Not Task-Causal Structure](https://arxiv.org/abs/2606.05378), [v1 §9.2](https://arxiv.org/html/2606.05378v1) | On variable binding, removing a selected group of Pythia heads improved performance. Different selections and model families changed the result. | Head selection can mislead. Retain signed effects and all tested positions, including improvements. |
| [VA] [Wang, Chen and Yuan, 2026, Dissociating word retrieval from semantic control in lesioned language models](https://arxiv.org/abs/2612.02466), [v2 §§2.4–2.5 and 3.1](https://arxiv.org/html/2612.02466v2) | Compares targeted components against random lesions and general weakening on held-out items. Replication in a second model was limited. | Strong methodological precedent for separating selection and testing. Component groups and lexical tasks differ from whole-block program tracing. |

## Small discriminating comparison

Proposed contrast: read a variable assigned a literal versus follow a chain of aliases to that same literal. Ask both questions of the same program. Use the same next-token digit scoring. No generated code, code execution, API or paid server is intrinsically required. Counterbalance value locations, variable names and assignment order. Change the relevant dependency while preserving distractors and verify the correct answer changes. Include a no-change intervention and restore the unmodified model.

Measure each block's loss on tracing minus its loss on direct lookup. A candidate selectively damaging tracing should also spare lookup and preserve basic answer formatting. A uniform loss, general score flattening or failure on easy control items weakens that interpretation. A harder task may be more vulnerable to any perturbation. Compare baseline margins and repeat on overlapping difficulty where possible. If performance is near chance, report the model as uninformative for this task. Avoid searching for a better prompt on evaluation items.

Select candidates on a discovery split. Lock the block for each model before examining new test items. Replicate the *contrast*, with each model's own indexing. Equal relative depth is a descriptive coordinate only. Two families can demonstrate recurrence and disagreement. Neither establishes universality. A later coding-agent test can assess transfer once a simpler contrast survives.

## Search and limits

On 2026-12-18 checked web, arXiv abstracts and full text, primary implementation links and references to related tasks. Query families included "LLM layer ablation individual layers task specific capabilities", "single layer removal critical layers math recall", "capability localization", "double dissociation", "single layer ablation state tracking", "variable binding symbolic programs", "program execution causal tracing" and "lesioned language models". Cross-checked the earlier Shrestha result against math, sublayer, head and intervention studies. Versions count once. No exact matched two-family tracing study with this selection and control design located. Coverage of citation trails, code releases and unpublished work is incomplete. An existing matched ablation matrix with per-item data could remove the need for another run.
