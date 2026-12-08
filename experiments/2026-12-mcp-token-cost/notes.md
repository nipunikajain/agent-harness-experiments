# MCP tool-definition token cost and its fixes — lab notes

Plain-language write-up: [`EXPERIMENT.md`](EXPERIMENT.md). These are the technical notes.

**Question.** With several MCP servers connected, how many tokens do their tool definitions
occupy before the first message, and how much do the available fixes recover?

**Origin.** Started as a replication of "How Much Context Do MCP Servers Actually Cost? We
Measured 38,900 Tokens" (Decoding AI, Towards AI, 2026-09-07). Bar agreed up front:
directional + report drift. Part 2 (testing fixes on a live model) was added afterwards.

## Environment

- Apple Silicon Mac, macOS 15.5 (arm64), no GPU.
- Node v22.12.0; `@modelcontextprotocol/sdk` 1.32.2; `gpt-tokenizer` 2.9.0.
- Python 3.11.0; `anthropic` 0.92.0; `tiktoken` 0.8.0 (cross-check only).
- Measured 2026-12-08. Server versions are whatever `npx` resolved that day.

---

## Part 1 — measuring the problem (no model)

`probe.js` spawns each server over stdio, does MCP `initialize` + `tools/list`, and tokenizes
the verbatim tools JSON with `gpt-tokenizer` o200k_base. `intervention.py` runs it once per
seed through the shared runner.

- Baseline: `config.yaml` (all 9 servers).
- Intervention: `config.intervention.yaml`. Single variable: `drop_servers` (`[]` vs `["notion"]`).

Both arms deterministic: std = 0 over seeds 0/1/2, 0 boot failures.

| Metric | Article (2026-09-03) | Ours (2026-12-08) |
| --- | --- | --- |
| Servers booted | 9 / 9 | 9 / 9 |
| Tools | 116 | 115 |
| **Total tokens (o200k)** | **38,900** | **43,939** |
| % of 200k window | 19.4% | 21.97% |
| Schema / description share | per-server only | 72.0% / 8.4% |
| Top-1 server share | 45.0% (Notion) | 39.8% (Notion) |
| Top-3 server share | 75.7% | 77.7% |
| Median tool | 215 | 227 |
| Heaviest tool | Notion `API-update-page-markdown` 1,282 | MongoDB `explain` 2,055 |
| Exact name collisions | 0 | 0 |
| Drop Notion → total | 21,400 | 26,463 |

| Server | Version | Article tools / tok | Ours tools / tok | schema% / desc% |
| --- | --- | --- | --- | --- |
| filesystem | 1.0.0 | 14 / 2,823 | 14 / 2,853 | 27.3 / 26.4 |
| memory | 1.0.0 | 9 / 2,378 | 9 / 2,430 | 29.0 / 5.7 |
| sequentialthinking | 1.0.0 | 1 / 1,003 | 1 / 1,002 | 26.8 / 56.5 |
| everything | 1.0.0 | 13 / 1,708 | 13 / 1,710 | 41.4 / 12.2 |
| playwright | 1.66.0-alpha-2026-11-18 | 24 / 4,024 | 25 / 4,572 | 71.0 / 8.6 |
| notion | 1.0.0 | 24 / 17,500 | 24 / 17,476 | 93.6 / 2.5 |
| mongodb | 1.12.0 | 27 / 7,926 | 25 / 12,095 | 73.0 / 3.5 |
| context7 | 4.9.7 | 2 / 1,052 | 2 / 1,304 | 42.5 / 46.3 |
| exa | 3.5.1 | 2 / 486 | 2 / 497 | 41.4 / 34.0 |

Replication verdict: holds directionally and structurally. Total is +13% (MongoDB's schemas
grew from 7,926 to 12,095), which moved Notion's share from 45% to 40%. No claim contradicted.

Checks: `tiktoken` o200k_base matches `gpt-tokenizer` exactly on Notion (17,476) and within 10
tokens on MongoDB. Python's default `json.dumps` adds whitespace and inflates counts ~25%; use
`separators=(",", ":")`. A separate agent recomputed all Part 1 arithmetic from the detail
JSON; no defects.

---

## Part 2 — testing the fixes (live model)

`dump_tools.mjs` saves the full tool definitions to `tools_raw.json` (re-measured at dump:
115 tools, 43,939 o200k tokens, same versions — no drift from Part 1). `measure_fixes.py`
sends them to the Messages API as client-defined tools; `fixes_intervention.py` exposes one
arm per config to the shared runner (`entrypoint: fixes_intervention.py`).

Single variable: `arm`. Fixed: `claude-haiku-5-5`, `max_tokens: 64`, prompt "Reply with exactly
the single word: READY. Do not use any tools." Metric: `usage.input_tokens` and wall-clock per
request. 5 seeds per arm, uncached.

| Arm | Request shape | input_tokens | vs baseline | latency s |
| --- | --- | --- | --- | --- |
| `baseline` | 115 tools in `tools` | 67,408 ± 0 | — | 0.916 ± 0.071 |
| `tool_search` | 115 tools with `defer_loading: true` + `tool_search_tool_regex_20251119` | 701 ± 0 | −99.0% | 1.186 ± 0.092 |
| `code_exec` | `code_execution_20260120` + 115 tools with `allowed_callers`, beta `code-execution-2025-08-25` | 29,635 ± 0 | −56.0% | 1.701 ± 0.347 |

All 15 calls: `stop_reason: end_turn`, 4 output tokens, no tool blocks. Spend ≈ $0.06
including the 3-call smoke test. Manifests: `results/manifest_20261208T0920*.json`.

Latency ranges: baseline 0.84–1.02, tool_search 1.08–1.35, code_exec 1.28–2.22. Baseline is
separated from both fixes; the two fixes overlap each other.

### Things that changed the design or the conclusion

- **Why client tools.** The servers are local stdio processes. The API's MCP connector
  (`mcp_toolset`) only attaches to URL-hosted servers, so the captured definitions are passed
  as client-defined tools instead.
- **67,408 vs 43,939.** Claude bills the same 115 definitions 53% higher than the o200k count.
  The Part 1 number understates the cost on Claude. Per-server shares were only measured in
  o200k.
- **code_exec prediction was wrong.** Before running I expected little or no drop, since the
  definitions are still declared in `tools`. It dropped 56%. Why the programmatic-calling form
  is billed lower is not explained here.
- **Not the −98.7% figure.** Anthropic's 150K→2K code-execution number is for the MCP
  connector + managed sandbox path, where definitions never enter `tools`. That path was not
  testable with stdio servers.

### Not tested

- End-to-end tasks with real tool calls (round-trips, wall-clock, success). With tool_search
  the model would load definitions on demand, so the saving on a working task will be below
  the 99% measured on a no-tool prompt.
- Prompt caching. Cloudflare Code Mode and Cursor dynamic context discovery (not runnable
  outside their platforms; vendor figures −99.9% and −46.9%).
- Any model other than Haiku 5.5.

---

## Draft post (my voice)

> **Nine MCP servers cost me 67,408 tokens before I typed anything. One setting took that to 701.**
>
> I connected nine common MCP servers — 115 tools — and measured what their tool definitions
> cost. With the standard o200k counter it's 43,939 tokens. Sent to Claude Haiku 5.5, the same
> definitions are billed at 67,408: a third of a 200k window, on every message, used or not.
> 72% of it is JSON Schema; Notion and MongoDB are two-thirds of the total.
>
> Then I tested the fixes on the live API, same tools, one variable changed, five runs each:
> Tool Search (deferred loading) brought it to **701 tokens, −99%**. Code execution brought it
> to **29,635, −56%**. Dropping the Notion server alone is −40%. The fixes added 0.3–0.8 s per
> request.
>
> **Caveats:** the fix numbers are for a prompt that uses no tools, so they measure the
> standing overhead, not a working task — with Tool Search the model loads definitions back as
> it needs them. Code execution here is the raw-API form; Anthropic's ~98% figure is for a
> hosted path I couldn't use with local servers. One model, one day, uncached.
>
> **Repro:** `experiments/2026-12-mcp-token-cost/` — `config.yaml` for the measurement,
> `config.fix_*.yaml` for the three arms.
