# ml-experiments

A monorepo for running **reproducible** ML/LLM research experiments.

> **Discovery layer:** `/scout-research` and `/scout-skills` (the `research-scout` / `skill-scout` subagents) propose new things to test into [`queue.md`](queue.md) — they only propose, never run. You pick from the queue and run `/test-paper` yourself. Pipeline and gates: [`CLAUDE.md`](CLAUDE.md).
>
> **Dashboard:** the queue is browsable as the *Agent Research Radar* at <https://nipunikajain.github.io/agent-harness-experiments/> — latest scout run up top, the rest stacked by category. Rebuilt from `queue.md` on every merge and once a day ([`dashboard/`](dashboard/)).

The core idea: an experiment is a folder under `experiments/` with a `config.yaml` and an
`intervention.py` exposing a `run(config, seed) -> dict` entrypoint. A shared runner executes
that entrypoint across multiple seeds, records everything needed to reproduce the run (git
commit + dirty flag, Python version, full `pip freeze`, resolved config), and writes
timestamped JSON results plus a mean±std summary.

The same experiment **debugs locally and runs scored on a Modal GPU** by flipping one field
(`compute.backend`) in `config.yaml`. Nothing about the experiment code changes.

## Layout

```
shared/            # reusable plumbing (runner, modal dispatch, seeding)
experiments/       # one folder per experiment
  example-lr-sweep/
    config.yaml
    intervention.py   # exposes run(config, seed) -> metrics dict
    results/          # timestamped manifests + results land here
    notes.md
publications/      # landing pages for published research; files are attached to GitHub Releases
```

## Quickstart

```bash
pip install -e .            # or: pip install torch numpy pyyaml modal

# Run the example across its seeds, locally:
python -m shared.runner --experiment experiments/example-lr-sweep

# Controlled comparison — same code, one field changed (the learning rate):
python -m shared.runner --experiment experiments/example-lr-sweep --config config.yaml
python -m shared.runner --experiment experiments/example-lr-sweep --config config.intervention.yaml
```

To run on a GPU instead, set `compute.backend: modal` and `compute.gpu: A10G` (etc.) in the
config. The runner ships the entrypoint to Modal using your existing `modal token` — no
secrets live in this repo.

## Writing a new experiment

1. `cp -r experiments/example-lr-sweep experiments/my-thing`
2. Edit `intervention.py` so `run(config, seed)` does your thing and returns a flat
   `dict[str, float]` of metrics.
3. Edit `config.yaml`. Keep a **baseline** config and an **intervention** config that differ
   in exactly one field, so the comparison is controlled.
4. `python -m shared.runner --experiment experiments/my-thing`

## Publications

- **Peira Research, Engineering Intelligence — Part 1:** [Your AI Coding Agent Passed All the Tests. Did It Meet All Your Requirements?](publications/engineering-intelligence/01-verification-integrity/README.md) — evidence and reproduction package for a controlled reproduction on Yoke's verification infrastructure.

## Results log

| Technique | Date | Result | Verdict | Link |
| --- | --- | --- | --- | --- |
| Long-running-agent harness: structured (1-feature/session, clean state) vs naive, Sonnet 4.6, 10-feature toy | 2026-06-15 | Both 10/10 (identical); structured cost 8.3× tokens / 10× turns for 0 quality gain | Null at tested scale — overhead-only; positive claim untestable on a toy budget | [notes](experiments/2026-06-agent-harness/notes.md) |
| Same harness, stress config: Haiku 4.5, 20 features, tight 80k-token budget | 2026-06-15 | Naive 20/20; structured 7.7/20 (exhausted budget on per-session overhead), 5.9× tokens | Negative — structured strictly dominated; task still one-shot-able so failure mode never engaged | [notes](experiments/2026-06-agent-harness-stress/notes.md) |
| Harness on a real non-one-shot task: ~500-line mini SQL engine, 30 interacting features, Haiku (n=4) + Sonnet (n=2) | 2026-06-16 | Sonnet: 30 vs 29.5 (structured 1.7× cost). Haiku: naive 19.2±11.5 (one catastrophic 0/30) vs structured 12.2±1.1 (token-starved). **0 regressions in all 12 runs** | No benefit reproduced — structured costs more per feature; regression-prevention mechanism produced zero signal. $11.46 spent | [notes](experiments/2026-06-db-harness/notes.md) |
| TokenPilot (cache-efficient context mgmt), Haiku 4.5, 4-hop referral-chain agent task, 3 arms, n=3 | 2026-07-08 | vs no-cache Vanilla: **−69.4%** (in paper's −56–87% band); but −57.4pts is just enabling prompt caching. TokenPilot's own net contribution over a cache-using baseline: **−28.1%** ($0.0650→0.0468/run, disjoint). Accuracy 1.0 across all arms; stress test: harsher reduction never breaks accuracy (recover() safety net) but reverses the cost win past a sweet spot. $1.64 spent | Replicates against the paper's own baseline, but ~⅘ of the headline is prompt caching, not context management; net context-mgmt win ~28%. Reverses to *more* expensive if the prefix falls below the provider cache threshold | [notes](experiments/2026-07-tokenpilot/notes.md) |
| MCP tool-definition token cost and its fixes: 9 stdio MCP servers (115 tools) all loaded; Part 1 counts the definitions (o200k, n=3), Part 2 tests fixes on live Haiku 5.5 (n=5 per arm) | 2026-12-08 | **Problem:** 43,939 tok by o200k count, **67,408 tok as billed by Claude** (~34% of 200k) before message 1; 72% schema / 8% descriptions; Notion + MongoDB = 67%. **Fixes (billed input tokens, no-tool prompt):** Tool Search **701 (−99.0%)**, Code Execution **29,635 (−56.0%)**; dropping Notion −39.8% (o200k). Token counts deterministic (std 0); latency 0.92 s → 1.19 s / 1.70 s. Part 1 also replicates the Towards AI "38,900 tokens" article (+13% drift, MongoDB schemas grew). ~$0.06 spent | **Problem confirmed; Tool Search removes nearly all of the standing overhead, raw-API code execution about half.** Fix numbers are for a prompt that uses no tools; an end-to-end task test is not done. Vendor's ~98% code-execution figure is for a hosted path not testable with local servers | [notes](experiments/2026-12-mcp-token-cost/notes.md) |
