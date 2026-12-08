# MCP tool-definition token cost — replication

**Paper under test:** "How Much Context Do MCP Servers Actually Cost? We Measured 38,900
Tokens" — Decoding AI, Towards AI, 2026-09-07.
**Claim:** 9 MCP servers expose 116 tools costing **38,900 tokens** (o200k_base) = **19.4%**
of a 200k window; Notion is **45%** of that; schema ≫ description; zero exact name collisions;
median tool 215 tok; dropping Notion → 21,400 tok.

**Replication bar (per human):** directional + report drift. We reproduce the *method* on
today's npx-resolved server versions and judge the paper on its invariant structural claims,
not on hitting 38,900 exactly (the authors stamp that to 2026-09-03 and specific versions).

## Method

`probe.js` spawns each server over stdio, does MCP `initialize` + `tools/list`, and tokenizes
the verbatim tools JSON with `gpt-tokenizer`'s o200k_base — the same package and encoding the
article used. `intervention.py` runs it once per seed (= independent repeat) through the
shared runner, which logs git commit, pip freeze, python, platform, resolved config, and the
seeds. Per-server resolved versions (`serverInfo.version`) are recorded in each run's
`results/detail_*.json`.

- Baseline: `python -m shared.runner --experiment experiments/2026-12-mcp-token-cost`
- Intervention (drop Notion): add `--config config.intervention.yaml`

Single variable: `drop_servers` (`[]` vs `["notion"]`).

## Environment

- Apple Silicon Mac, macOS 15.5 (arm64), no GPU used (pure measurement).
- Node v22.12.0; `@modelcontextprotocol/sdk` 1.32.2; `gpt-tokenizer` 2.9.0.
- Python 3.11.0; runner git commit `718721810e00`.
- Measured 2026-12-08. Server versions are whatever `npx` resolved that day (see below).

## Results

Both arms are **perfectly deterministic**: std = 0 across seeds 0/1/2 (token counts of fixed
JSON do not vary), 0 server-boot failures. So the paper↔ours deltas below are **version drift,
not sampling noise** — there is no distribution to overlap.

### Headline (ours vs paper)

| Metric | Paper (2026-09-03) | Ours (2026-12-08) |
| --- | --- | --- |
| Servers booted | 9 / 9 | 9 / 9 |
| Tools | 116 | 115 |
| **Total tokens** | **38,900** | **43,939** |
| **% of 200k window** | **19.4%** | **21.97%** |
| Schema share overall | (per-server only) | 72.0% |
| Description share overall | (per-server only) | 8.4% |
| Top-1 server share | 45.0% (Notion) | 39.8% (Notion) |
| Top-3 server share | 75.7% | 77.7% |
| Median tool | 215 | 227 |
| Heaviest single tool | Notion `API-update-page-markdown` 1,282 | MongoDB `explain` 2,055 |
| Exact name collisions | 0 | 0 |
| Names w/ get · list · search · create | 12 · 8 · 6 · 7 | 12 · 7 · 6 · 7 |
| Drop Notion → total | 21,400 (10.7%) | 26,463 (13.2%) |

### Per-server (tools / tokens)

| Server | Version | Paper | Ours | schema% / desc% (ours) |
| --- | --- | --- | --- | --- |
| filesystem | 1.0.0 | 14 / 2,823 | 14 / 2,853 | 27.3 / 26.4 |
| memory | 1.0.0 | 9 / 2,378 | 9 / 2,430 | 29.0 / 5.7 |
| sequentialthinking | 1.0.0 | 1 / 1,003 | 1 / 1,002 | 26.8 / 56.5 |
| everything | 1.0.0 | 13 / 1,708 | 13 / 1,710 | 41.4 / 12.2 |
| playwright | 1.66.0-alpha-2026-11-18 | 24 / 4,024 | 25 / 4,572 | 71.0 / 8.6 |
| **notion** | 1.0.0 | **24 / 17,500** | **24 / 17,476** | **93.6 / 2.5** |
| mongodb | 1.12.0 | 27 / 7,926 | 25 / 12,095 | 73.0 / 3.5 |
| context7 | 4.9.7 | 2 / 1,052 | 2 / 1,304 | 42.5 / 46.3 |
| exa | 3.5.1 | 2 / 486 | 2 / 497 | 41.4 / 34.0 |

### Validity checks

- **Cross-tokenizer:** the Notion count under `gpt-tokenizer` o200k_base (17,476) is matched
  *exactly* by canonical Python `tiktoken` o200k_base (17,476); MongoDB agrees within 10 tok
  (0.08%). The numbers are not a tokenizer-library artifact. (Serialization matters: Python's
  default `json.dumps` inserts spaces and inflates the count ~25% — we and the paper both count
  the no-whitespace `JSON.stringify` wire form.)
- **Independent code/math audit:** a separate agent recomputed total = Σ per-server, the
  schema/desc fractions, median/heaviest tool, failure accounting, and the drop-Notion
  arithmetic (43,939 − 17,476 = 26,463) directly from the raw detail JSON. All checks pass; no
  correctness defect.

## Verdict

**Replicates (directional + structural); the headline integer runs a bit HIGHER today, and
the "one server = 45%" framing has softened.**

What held, cleanly:
- Tool definitions cost tens of thousands of tokens before the first user message — we measured
  **43,939 (22.0% of 200k)**, even more than the paper's 38,900.
- **Schema ≫ description** — 72.0% vs 8.4% overall; Notion reproduces the paper's
  **93.6% schema / 2.5% description to the decimal**.
- **Zero exact name collisions**; the same semantic overlap (get 12, search 6, create 7).
- **Tool count is a poor cost predictor** — MongoDB has ~the same tool count as Notion for far
  fewer tokens; one Sequential-Thinking tool (1,002) costs 2× Exa's two tools (497).
- The **drop-Notion lever** works exactly: removing one server cuts ~17.5k tokens.

What drifted (version, not method):
- Total is **+13% vs the paper** (43,939 vs 38,900), driven almost entirely by **MongoDB's
  per-tool schemas roughly doubling** since September (12,095 vs 7,926 for ~the same tools).
- Because MongoDB bloated, **Notion is now 40% of the stack, not 45%** — the paper's "one
  integration is 45%" is real but version-contingent; today *two* servers dominate, and the
  heaviest single tool is MongoDB's `explain`, not a Notion tool.
- Notion itself (the paper's star exhibit) is essentially frozen: same 24 tools, same 17.5k,
  same 93.6/2.5 split.

No claim was contradicted. The paper's core mechanism — invisible, schema-dominated,
few-servers-concentrated preamble cost — reproduces, and its most-quoted number (Notion) is
near-exact three months later.

## What this does NOT show

- Tool definitions only (not resources/prompts) — a floor, as the article says.
- o200k_base is the GPT family; Claude/Gemini tokenize a few % differently (ratios hold). Our
  tiktoken cross-check confirms the o200k_base number itself.
- Uncached list price; caching not measured (the paper's own strongest caveat).
- Versions are 2026-12-08 npx-resolved, which differ from the article's 2026-09-03 set — that
  difference is exactly what moved the total.
- 9 servers that boot without credentials; biased toward smaller/credential-free servers, same
  as the paper.

## PHASE 4 — draft post (my voice)

> **The viral "MCP costs 38,900 tokens" number still holds — I re-ran it and got 43,900.**
>
> In September, Decoding AI measured nine MCP servers and found their tool definitions burn
> 38,900 tokens — ~19% of a 200k window — before you type anything. I re-ran their exact method
> on 8 December: spawn each server, call `tools/list`, count the raw JSON with o200k_base. Same
> nine servers, today's `npx` versions. I got **43,939 tokens, 22% of the window** — the claim
> replicates, and if anything the problem got worse.
>
> The method is deterministic (std = 0 over three repeats; it's just tokenizing fixed JSON), and
> I cross-checked the counts with canonical `tiktoken` — the Notion number matched to the token.
> Notion is frozen since September: 24 tools, 17,476 tokens, **93.6% of them JSON Schema and
> 2.5% the description the model actually reads** — the paper's headline split, reproduced to
> the decimal. Schema ≫ prose everywhere; zero exact tool-name collisions; tool count barely
> predicts cost.
>
> The one thing that drifted is the paper's "one server is 45% of the bill" line. It's now ~40%
> — not because Notion shrank, but because **MongoDB's schemas roughly doubled** (7,926 →
> 12,095 tokens for about the same tools). The heaviest single tool in my run isn't a Notion
> tool anymore; it's MongoDB's `explain` at 2,055 tokens. So the real lesson is sharper than
> "audit your servers": this cost moves under you between versions, silently, and nobody's
> dashboard shows it.
>
> **Caveats, mine and theirs:** I measured tool definitions only (a floor), uncached (caching
> makes a warm prefix near-free — and is the right answer), with the nine servers that boot
> without credentials. o200k_base is the GPT tokenizer; Claude/Gemini move a few percent.
>
> **Final config / repro:** `experiments/2026-12-mcp-token-cost/` — `probe.js` (stdio +
> o200k_base), `config.yaml` (the 9 servers, unpinned), run with
> `python -m shared.runner --experiment experiments/2026-12-mcp-token-cost`. Drop-Notion arm:
> `config.intervention.yaml` → 26,463 tokens.
