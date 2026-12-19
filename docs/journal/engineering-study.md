# Development practices for LLM experiments

These are lessons from local reference projects, reviewed 2026-12-18. The current LLM_experiments instructions and owner decisions govern each change. Reference commits describe the examples only.

## Coding standards to specify

| Principle | Evidence from reference code | Application to LLM experiments |
| --- | --- | --- |
| Keep the simplest testable design | agent_world 26f813a, docs/journal/principles.md and src/agent_world/{camera,raycast,scenario}.py | Isolate data transforms and scoring from model providers. Reuse maintained libraries. Document which boundary merits custom code. |
| Expose experimental choices | agent_world WorldConfig and hjepa_agent 30b9d92, src/hjepa_agent/recipe.py | Make factors independently switchable. Specify units, defaults, overrides and the resolved configuration to archive. |
| Test behavior and invariants | agent_world tests/test_floor.py and tests/test_scenario.py | Test both shortcut removal and preservation of useful signal. Use positive, negative and boundary cases. |
| Keep data contracts explicit | hjepa_agent scripts/generate_data.py, tests/test_world.py, src/hjepa_agent/{data,weights}.py | Define schemas, alignment and grouped splits. Record privileged information used in selection or weighting even when absent from the model input. |
| Budget from measurements | agent_world scripts/benchmark.py and hjepa_agent scripts/train.py | Specify warm-up, synchronization, units, throughput and memory measurements. Profile the bottleneck before changing code. |
| Record actual dependencies | hjepa_agent pyproject.toml and uv.lock | A branch can move. Pin the dependency revision, verify the installed version and name the deployed code commit. |

## Lifecycle checks

1. Separate proposed, agreed, implemented and verified claims. Check later owner decisions for explicit supersession. The hjepa_agent intentions register and agent_world principles record changes over time.
2. Pair each consequential requirement with a test and an artifact. Require the executor to demonstrate a real small forward path, fault handling and recovery before scaling.
3. Distinguish checkpoint restoration, weights-only initialization and fresh starts. Specify state and identity checks. Missing required state must stop a requested restore.
4. Test the measurement process. In hjepa_agent, validation batches from one trajectory triggered a collapse alarm. Mixed batches changed the diagnosis. For LLMs, inspect clustering by prompt family, source and conversation before interpreting aggregate scores.
5. Separate monitoring samples from the final comparison. In hjepa_agent scripts/train.py the validation subset depends on the recipe seed. For paired comparisons, specify shared evaluation IDs independently of training randomness.
6. Preserve the original decision function. A completed run can fail its acceptance criteria. Report disagreements and new hypotheses separately. Use saved predictions for reanalysis before requesting new inference.
7. Follow this repository's actual integration state. The two reference histories and private deployment helpers solved local problems. Never infer remote permissions or copy a reference project's credentials, hooks, costs or thresholds.

## Handoff boundary

The research session specifies checks and audits the returned implementation and evidence. Registered participants exchange the handoff directly through a-talk. The coding session runs the checks and records results. Revisit these practices when local standards change.
