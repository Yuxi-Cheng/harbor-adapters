# PlanBench → Harbor Adapter

## Overview

This adapter converts [PlanBench](https://github.com/karthikv792/LLMs-Planning) into Harbor tasks for planning evaluation.

- **Adapter input:** [Repaired PlanBench checkout](https://github.com/Yuxi-Cheng/LLMs-Planning/tree/2fcb0c836cd66e5d006afed0bab9266e334c8851)
- **Pinned revision:** `2fcb0c836cd66e5d006afed0bab9266e334c8851`
- **Adapted size:** 15,568 tasks from 53 domain/task prompt files
- **Metric:** Accuracy for non-verification tasks and three metrics for plan verification

Harbor runs Codex CLI and the verifier in the same task container. Codex writes its response to `/app/answer.txt`, and the verifier scores it after the agent finishes. For formal parity, the original runner and Harbor used the same pinned agent image (`sha256:22cfc6c9fb5236309000d54328a13244f3066fa0922c2de77d03f85f67eb2fdc`), which includes the VAL `validate` binary and the `tarski` Python package.

## What is PlanBench?

[PlanBench](https://github.com/karthikv792/LLMs-Planning) evaluates planning and reasoning about state changes. Domains include Blocksworld, Logistics, Depots, and obfuscated variants. This adapter uses the original multi-task benchmark, not the separate static planning leaderboard datasets.

## Adapter Features

- All 53 checked-in domain/task prompt files, retaining the source configuration variants and stable instance IDs.
- Original natural-language prompts with matching file-output instructions before and after the query on both sides.
- VAL plan validation; exact state comparison for execution; three original verification metrics.
- Independently recomputed optimal costs using Fast Downward A* with LM-cut.
- A deterministic stratified parity subset: rank IDs within each domain/task file of `planbench-parity-42:{domain}:{file_stem}:{instance_id}`, retaining `ceil(N/10)`. This selects 1,563 tasks.

## Generated Task Structure

```text
datasets/planbench/
├── planbench-blocksworld-task-1-plan-generation-1/  (example layout)
│   ├── instruction.md
│   ├── task.toml
│   ├── environment/Dockerfile
│   ├── solution/
│   │   ├── answer.txt
│   │   └── solve.sh
│   └── tests/
│       ├── domain.pddl
│       ├── instance.pddl
│       ├── score.py
│       └── test.sh
└── ...
```

The verifier reads the collected answer and the task-specific planning data.

## Run Evaluation / Harness

Run the generated tasks locally:

```bash
harbor run -p /path/to/tasks -a oracle
```

The reference `run_planbench.yaml` defaults to oracle with four concurrent trials.

For model evaluation, point `PARITY_TASKS` to the matched-image task copies and `CODEX_CONFIG` to the provider configuration used by the original runner. Use a separate job for each round.

```bash
harbor run -p "$PARITY_TASKS" -a codex -m openai/gpt-6-luna \
  --ak version=0.118.0 --ak config="$CODEX_CONFIG" \
  --ak reasoning_effort=low --ak web_search=disabled
```

## Usage: Create Task Directories

From the adapters checkout, generate the benchmark tasks with:

```bash
git clone https://github.com/Yuxi-Cheng/LLMs-Planning.git /path/to/prepared-upstream
git -C /path/to/prepared-upstream checkout 2fcb0c836cd66e5d006afed0bab9266e334c8851
```

```bash
cd src/planbench
uv sync
uv run planbench --source-dir /path/to/prepared-upstream \
  --output-dir /path/to/tasks
```

Supported options include:

- `--overwrite` — replace existing generated tasks
- `--limit N` — generate a small sample
- `--task-ids ...` — generate selected task IDs
- `--source-dir PATH` — use a local upstream checkout
- `--split parity` — generate the deterministic 1,563-task subset

## Comparison with Original Benchmark (Parity)

Both sides used Codex CLI 0.118.0 with low reasoning effort, web search disabled and a 1,800-second timeout. The original runner and Harbor received matching task prompts. Results are mean +/- sample SEM across three runs per side.

| Agent | Model | Metric | Number of Runs | Dataset Size | Original Benchmark Performance | Harbor Adapter Performance |
|-------|-------|--------|----------------|--------------|--------------------------------|----------------------------|
| codex@0.118.0 | gpt-6-luna | accuracy (%) | 3 | 1403 tasks | 59.85% +/- 1.36% | 59.78% +/- 0.12% |
| codex@0.118.0 | gpt-6-luna | binary (%) | 3 | 159 tasks | 74.00% +/- 1.64% | 77.99% +/- 1.31% |
| codex@0.118.0 | gpt-6-luna | with_type (%) | 3 | 159 tasks | 66.88% +/- 1.17% | 71.49% +/- 1.37% |
| codex@0.118.0 | gpt-6-luna | with_explanation (%) | 3 | 159 tasks | 59.12% +/- 0.36% | 62.89% +/- 1.31% |

The frozen sample contained 1,563 tasks. The original runner timed out on Blocksworld partial-to-full instance 74 in round two. The table uses the 1,562 tasks with scored pairs in all three rounds. Verification metrics each cover the same 159 tasks. Repeat the Harbor invocation above and use a fresh original-side output directory for each round.

**Non-verification accuracy by task type**

Each row pools the represented domains. Scores are mean accuracy ± SEM across three runs per side.

| Task type | Tasks per run | Original | Harbor |
|---|---:|---:|---:|
| Plan generation | 228 | 52.92% ± 2.85% | 52.78% ± 0.15% |
| Plan optimality | 170 | 42.94% ± 1.80% | 45.49% ± 1.74% |
| Plan reuse | 149 | 71.36% ± 1.47% | 70.02% ± 1.36% |
| Plan generalization | 112 | 68.45% ± 0.79% | 65.18% ± 0.89% |
| Replanning | 149 | 72.48% ± 1.40% | 73.83% ± 0.77% |
| Plan execution | 149 | 48.77% ± 2.93% | 50.56% ± 1.25% |
| Goal shuffling | 149 | 60.63% ± 4.69% | 59.96% ± 1.47% |
| Full to partial | 149 | 63.31% ± 2.13% | 59.51% ± 0.98% |
| Partial to full | 148 | 65.99% ± 1.76% | 67.79% ± 0.23% |

Original-side reproduction:

The formal runs used frozen inputs from revision `71dc1e42687802c1dd1d76f02a6d12e76b47c6ac`. Set `MATCHED_AGENT_IMAGE` to the same local image used for the Harbor trials.

```bash
cd /path/to/prepared-upstream
python harbor_parity/prepare.py --split parity --output /tmp/planbench-inputs.json
python harbor_parity/run_codex.py --inputs /tmp/planbench-inputs.json \
  --output-dir /tmp/planbench-original-run-1 --image "$MATCHED_AGENT_IMAGE" \
  --codex-version 0.118.0 --model gpt-6-luna --reasoning-effort low \
  --web-search disabled --answer-file answer.txt --timeout 1800
```

## Notes & Caveats

- Both parity runners use the same repaired upstream reference data and parsing code.
- The full Harbor oracle run passed all 15,568 tasks with zero exceptions.

- [Parity artifacts](https://huggingface.co/datasets/Yuxi-Cheng/planbench-parity-evidence/tree/355fbe28708d8fb4d3f1111393744c1f8c6a325f/adapters/planbench/parity/final) and [oracle evidence](https://huggingface.co/datasets/Yuxi-Cheng/planbench-parity-evidence/tree/9425b2b1ca3286cefebbf4e57a44f20ea2f7e8fe/adapters/planbench/oracle) (Yuxi-Cheng)
- [Dataset PR #343](https://github.com/harbor-framework/harbor-datasets/pull/343)

## Installation / Prerequisites

- Python 3.13+
- `uv` and Git
- Harbor CLI (`uv tool install harbor`)
- Docker
- Provider credentials for model parity runs

## Troubleshooting

- For null references, check that the input checkout includes the documented repairs. For missing optimal costs, check that the cost summary covers the selected task. Inspect `/logs/verifier/val.txt` for plan validation failures.

## Citation

```bibtex
@article{valmeekam2023planbench,
  title={PlanBench: An Extensible Benchmark for Evaluating Large Language Models on Planning and Reasoning about Change},
  author={Valmeekam, Karthik and Marquez, Matthew and Olmo, Alberto and Sreedharan, Sarath and Kambhampati, Subbarao},
  journal={Advances in Neural Information Processing Systems},
  volume={36},
  pages={38975--38987},
  year={2023}
}
```

## Authors & Contributions

Yuxi Cheng developed the Harbor adapter.

## Acknowledgement

We thank the PlanBench authors for releasing the benchmark and evaluation code.
