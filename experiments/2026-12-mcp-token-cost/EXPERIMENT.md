# Experiment: How Much Context Do MCP Servers Actually Cost?

A full, self-contained record of the replication — what the claim was, how it was tested,
what was used, what was found, and how to reproduce it exactly.

- **Paper under test:** *"How Much Context Do MCP Servers Actually Cost? We Measured 38,900
  Tokens"* — Decoding AI, Towards AI, published 2026-09-07, measured 2026-09-03.
- **This replication:** measured **2026-12-08** (≈3 months later) on today's server versions.
- **Verdict:** ✅ **Replicates (directional + structural).** Core finding holds; the headline
  total is actually a bit *higher* now; one sub-claim ("one server = 45%") has softened.
- **Cost of running this:** **$0** — no GPU, no paid API, no rented compute.

---

## 1. At a glance

| | Paper (2026-09-03) | This replication (2026-12-08) |
|---|---|---|
| Servers probed / booted | 9 / 9 | 9 / 9 |
| Tools | 116 | 115 |
| **Total tokens (o200k_base)** | **38,900** | **43,939** |
| **Share of a 200k window** | **19.4%** | **21.97%** |
| Dominated by | JSON Schema, not descriptions | JSON Schema (72%) vs desc (8%) |
| Biggest single server | Notion, 45.0% | Notion, 39.8% |
| Exact tool-name collisions | 0 | 0 |
| Drop Notion → total | 21,400 (10.7%) | 26,463 (13.2%) |
| Variance across repeats | (not reported) | **0** (deterministic) |

---

## 2. The problem (plain words)

When you connect an **MCP server** (Model Context Protocol — the plug-in standard that gives an
AI agent tools like "search Notion" or "query MongoDB") to an agent, the server hands the model
a **list of every tool it offers**, including the full specification of each tool's arguments.
The model has to **re-read that entire list on every turn**, before the user has said anything.

That text is invisible in normal use and nobody measures it. The question the paper asked, and
this experiment re-asks, is simply: **how many tokens is it, really?**

## 3. The impact (why it matters)

- **Context:** those tokens are permanently subtracted from the usable context window. At
  ~44k tokens that is ~22% of a 200k window *gone before the conversation starts* — 44k tokens
  of conversation history you can no longer keep.
- **Money:** on an uncached call you pay for that block **every single turn**, whether or not
  any tool is used. (See the money math in the Appendix.)
- **Invisibility:** no dashboard shows it. It arrives when someone adds a server and nobody
  revisits it — and, as this replication shows, it **grows silently** when servers update.

## 4. What "replicate" meant here

The number is explicitly stamped to a date and to specific server versions the authors could
not pin (they used `npx`, which resolves "latest"). Three months on, those versions have moved.
So the bar for this replication (agreed up front) was **directional + report drift**:

> Reproduce the *method* faithfully on today's servers, report our fresh numbers, and judge the
> paper on its **invariant structural claims** — not on hitting 38,900 exactly.

The invariant claims tested: (a) tool definitions cost tens of thousands of tokens; (b) the cost
is dominated by JSON Schema, not descriptions; (c) cost is concentrated in a few servers;
(d) tool *count* poorly predicts cost; (e) zero exact name collisions but heavy semantic overlap.

---

## 5. How the experiment is built (architecture)

### 5.1 Pipeline

```mermaid
flowchart LR
    A[config.yaml<br/>9 servers, o200k_base,<br/>200k window] --> B[shared/runner.py<br/>runs 3 seeds,<br/>logs provenance]
    B --> C[intervention.py<br/>run config, seed]
    C -->|spawns, once per seed| D[probe.js]
    D -->|stdio JSON-RPC| E[(9 MCP servers<br/>via npx)]
    E -->|tools/list response| D
    D -->|encode with o200k_base| F[token counts<br/>total / schema / desc]
    F --> G[results/*.json<br/>manifest + per-seed + detail]
    B --> H[mean ± std table<br/>to stdout]
```

The single reusable piece is `shared/runner.py` (already in the repo): it runs any experiment's
`run(config, seed)` entrypoint across seeds and records everything needed to reproduce the run
(git commit, full `pip freeze`, Python version, platform, resolved config, the seeds). This
experiment only contributes the **swappable component** (`probe.js`) and its config.

### 5.2 What one measurement does (per server)

```mermaid
sequenceDiagram
    participant P as probe.js
    participant S as MCP server (npx child process)
    P->>S: spawn over stdio
    P->>S: initialize (handshake)
    S-->>P: serverInfo {name, version}
    P->>S: tools/list
    S-->>P: [ {name, description, inputSchema}, ... ]
    P->>P: encode(JSON.stringify(tools)) with o200k_base
    P->>P: per tool: encode(description), encode(JSON.stringify(inputSchema))
    P->>S: close (kill child)
```

### 5.3 Where the tokens go (this run)

```mermaid
pie showData
    title 43,939 tokens by kind
    "JSON Schema (argument specs)" : 72.0
    "JSON structure + tool names" : 19.6
    "Descriptions (model reads these)" : 8.4
```

---

## 6. Requirements & environment

### 6.1 Hardware / OS

- Apple Silicon Mac, **macOS 15.5 (arm64)**.
- **No GPU used.** This is a pure measurement — no model inference, no training.

### 6.2 Runtimes & packages (exact versions used)

| Component | Version | Role |
|---|---|---|
| Node.js | v22.12.0 | runs `probe.js` |
| `@modelcontextprotocol/sdk` | 1.32.2 | MCP stdio client (handshake + `tools/list`) |
| `gpt-tokenizer` | 2.9.0 | o200k_base tokenizer (same package the paper used) |
| Python | 3.11.0 | runs the shared runner + `intervention.py` |
| `pyyaml` | (repo pin) | reads config |
| `tiktoken` | 0.8.0 | **validation only** — independent o200k_base cross-check |
| `npx` (npm) | 10.9.0 | resolves + launches each MCP server at "latest" |

- **Network:** required, to let `npx` download each server package and `gpt-tokenizer` (ships
  the encoding inline; no runtime network fetch — deliberately, since the paper noted `tiktoken`
  can silently fail when its encoding download is blocked).
- **Credentials:** none. All 9 servers list their tools without secrets. Servers that *require*
  credentials just to list (the paper lost Sentry/Stripe/Supabase this way) would be recorded as
  failures and contribute 0 — none did here.

### 6.3 The 9 servers probed

Versions are whatever `npx` resolved on 2026-12-08 (unpinned, matching the paper's method). The
probe records each server's `serverInfo.version` so drift is always visible.

| Server | Launch command | Resolved version | Tools | Tokens |
|---|---|---|---|---|
| filesystem | `npx -y @modelcontextprotocol/server-filesystem {{TMPDIR}}` | 1.0.0 | 14 | 2,853 |
| memory | `npx -y @modelcontextprotocol/server-memory` | 1.0.0 | 9 | 2,430 |
| sequentialthinking | `npx -y @modelcontextprotocol/server-sequential-thinking` | 1.0.0 | 1 | 1,002 |
| everything | `npx -y @modelcontextprotocol/server-everything` | 1.0.0 | 13 | 1,710 |
| playwright | `npx -y @playwright/mcp@latest` | 1.66.0-alpha-2026-11-18 | 25 | 4,572 |
| notion | `npx -y @notionhq/notion-mcp-server` | 1.0.0 | 24 | 17,476 |
| mongodb | `npx -y mongodb-mcp-server` | 1.12.0 | 25 | 12,095 |
| context7 | `npx -y @upstash/context7-mcp` | 4.9.7 | 2 | 1,304 |
| exa | `npx -y exa-mcp-server` | 3.5.1 | 2 | 497 |

(`{{TMPDIR}}` is substituted at runtime with the OS temp dir — the filesystem server needs an
allowed directory argument but its tool list does not depend on which one.)

---

## 7. Method, step by step

1. **Build the server spec** from `config.yaml` (optionally dropping servers named in
   `drop_servers`).
2. For each server: **spawn** it over stdio via `npx`, complete the MCP **`initialize`**
   handshake, and record its `serverInfo.version`.
3. Send **`tools/list`** and capture the returned tools array verbatim. A server that does not
   finish within `per_server_timeout_sec` (60 s) is recorded as **failed** (0 tokens, counted
   in `n_servers_failed`), exactly as the paper dropped the three that needed credentials.
4. **Count tokens** with the `o200k_base` encoding (GPT-4o/5 family), identically to the paper:
   ```js
   total   = encode(JSON.stringify(tools)).length;          // the whole array, verbatim
   descTok = Σ encode(tool.description || '');               // per tool
   schema  = Σ encode(JSON.stringify(tool.inputSchema||{})); // per tool
   ```
   (`schema` + `desc` do **not** sum to `total`; the remainder is JSON punctuation + tool names.)
5. **Aggregate:** total across booted servers, per-server totals, schema/description fractions,
   per-tool median & max, top-1 / top-3 server shares, exact name collisions, and substring
   counts for `get`/`list`/`search`/`create`.
6. **Repeat** for seeds 0, 1, 2 — each seed re-spawns and re-probes every server from scratch.
7. The runner writes a timestamped **manifest** (provenance) and **results** JSON, a per-seed
   **detail** JSON (versions, per-tool breakdown, collisions, errors), and prints a mean±std
   table.

### 7.1 Experiment design — the controlled comparison

The shared harness is built around a **single variable** between a baseline and an intervention
config. Here:

- **Baseline** (`config.yaml`): all 9 servers. `drop_servers: []`.
- **Intervention** (`config.intervention.yaml`): identical except `drop_servers: ["notion"]`.

The *only* field that differs is `drop_servers`, so the difference in total tokens is
attributable to Notion alone — a direct test of the paper's "drop Notion → 21,400" lever.

### 7.2 On "seeds" and determinism

Token counts of fixed JSON are **deterministic**, so across seeds we *expect* std ≈ 0. The three
"seeds" are therefore **independent repeats** that (a) prove the measurement is reproducible and
(b) would catch any server-boot flakiness — they are not averaging random noise. Observed std was
exactly **0** in both arms.

### 7.3 How to run it

```bash
# from the repo root (ml-experiments/)
cd experiments/2026-12-mcp-token-cost && npm install && cd -   # one-time: Node deps

# baseline (all 9 servers)
python -m shared.runner --experiment experiments/2026-12-mcp-token-cost

# intervention (drop Notion)
python -m shared.runner --experiment experiments/2026-12-mcp-token-cost --config config.intervention.yaml
```

---

## 8. Results

Both arms were **perfectly deterministic**: std = 0 across seeds 0/1/2, with 0 boot failures.
The differences from the paper are therefore **version drift, not noise** — there is no
distribution to overlap.

### 8.1 Per-server token cost (baseline)

```
Notion              █████████████████████████████████████████████████  17,476  (24 tools)
MongoDB             ██████████████████████████████████                 12,095  (25 tools)
Playwright          █████████████                                        4,572  (25 tools)
Filesystem          ████████                                             2,853  (14 tools)
Memory              ███████                                              2,430  ( 9 tools)
Everything          █████                                                1,710  (13 tools)
Context7            ████                                                 1,304  ( 2 tools)
SequentialThinking  ███                                                  1,002  ( 1 tool )
Exa                 █                                                      497  ( 2 tools)
                                                                        ───────
                                                            TOTAL        43,939  (115 tools)
```

### 8.2 Ours vs paper, per server

| Server | Paper tools / tok | Ours tools / tok | schema% / desc% (ours) |
|---|---|---|---|
| filesystem | 14 / 2,823 | 14 / 2,853 | 27.3 / 26.4 |
| memory | 9 / 2,378 | 9 / 2,430 | 29.0 / 5.7 |
| sequentialthinking | 1 / 1,003 | 1 / 1,002 | 26.8 / 56.5 |
| everything | 13 / 1,708 | 13 / 1,710 | 41.4 / 12.2 |
| playwright | 24 / 4,024 | 25 / 4,572 | 71.0 / 8.6 |
| **notion** | **24 / 17,500** | **24 / 17,476** | **93.6 / 2.5** |
| mongodb | 27 / 7,926 | 25 / 12,095 | 73.0 / 3.5 |
| context7 | 2 / 1,052 | 2 / 1,304 | 42.5 / 46.3 |
| exa | 2 / 486 | 2 / 497 | 41.4 / 34.0 |

### 8.3 Structural claims

| Claim | Paper | Ours | Holds? |
|---|---|---|---|
| Total is tens of thousands of tokens | 38,900 | 43,939 | ✅ (higher) |
| Schema ≫ description | Notion 93.6% / 2.5% | 72% / 8% overall; Notion **93.6% / 2.5%** | ✅ (Notion exact) |
| Cost concentrated in few servers | top-1 45%, top-3 76% | top-1 40%, top-3 78% | ✅ (top-1 softened) |
| Tool count poorly predicts cost | MongoDB >tools, <cost than Notion | same pattern; Exa 2 tools < SeqThinking 1 tool | ✅ |
| Zero exact name collisions | 0 | 0 | ✅ |
| Semantic overlap (get/list/search/create) | 12 / 8 / 6 / 7 | 12 / 7 / 6 / 7 | ✅ |
| Heaviest single tool | Notion `API-update-page-markdown` 1,282 | MongoDB `explain` **2,055** | changed (heavier) |
| Median tool | 215 | 227 | ✅ |

### 8.4 Intervention — drop Notion

| | Tokens | % of 200k | Servers | Tools |
|---|---|---|---|---|
| Baseline (all 9) | 43,939 | 21.97% | 9 | 115 |
| Drop Notion | 26,463 | 13.23% | 8 | 91 |
| Difference | −17,476 | −8.74 pts | −1 | −24 |

`43,939 − 17,476 = 26,463` exactly — confirming the single-variable design and reproducing the
paper's "removing one server cuts ~17.5k tokens" lever (paper: 38,900 → 21,400, i.e. −17,500).

---

## 9. Validity checks

Two independent checks, both run and both passing:

### 9.1 Cross-tokenizer (is the number a library artifact?)

The same captured JSON was re-counted with canonical Python `tiktoken` o200k_base:

| Server | `gpt-tokenizer` (used) | `tiktoken` (canonical) | Agreement |
|---|---|---|---|
| notion | 17,476 | 17,476 | **exact** |
| mongodb | 12,095 | 12,085 | within 10 tok (0.08%) |

> Note on serialization: Python's default `json.dumps` inserts spaces after `,`/`:` and inflates
> the count ~25% (notion → 21,913). The correct comparison is the no-whitespace `JSON.stringify`
> wire form — which both the paper and this experiment count. This incidentally shows how much
> serialization choices alone move the number.

### 9.2 Independent code/math audit

A separate agent recomputed, directly from the raw detail JSON: total = Σ per-server; the
schema/desc fractions; median & heaviest tool; failure accounting; and the drop-Notion
arithmetic. **All checks passed; no correctness defect.** It also noted the substring counter is
substring- not word-based (`.includes`) — which matches the paper's own wording ("names
*contain* 'get'"), and all 12 "get" hits here are genuine.

---

## 10. Verdict

**✅ Replicates (directional + structural). The headline integer runs a bit HIGHER today, and
the "one server = 45%" framing has softened — but no claim was contradicted.**

- The core mechanism — an **invisible, schema-dominated, few-servers-concentrated preamble** —
  reproduces cleanly.
- The paper's star exhibit, **Notion, is near-frozen**: same 24 tools, 17,476 vs 17,500 tokens,
  and the **93.6% schema / 2.5% description split to the decimal**, three months on.
- The one real drift: **MongoDB's per-tool schemas roughly doubled** (7,926 → 12,095) for about
  the same number of tools, pushing the total +13% and diluting Notion's share from 45% to 40%.
  The heaviest single tool is now MongoDB's `explain`, not a Notion tool.

The deeper lesson is sharper than "audit your servers": this cost **moves under you between
versions, silently**, and nothing surfaces it.

---

## 11. Caveats — what this does NOT show

- **Tool definitions only.** MCP servers also expose *resources* and *prompts*, which add more.
  This is a floor, not a ceiling (same scope as the paper).
- **Uncached, list price.** Prompt caching makes a stable preamble near-free and is the right
  mitigation; caching was not measured. The dollar figures are worst-case.
- **o200k_base is the GPT family.** Claude/Gemini tokenize a few % differently; the *ratios*
  between servers hold. The tiktoken cross-check validates the o200k_base number itself.
- **Credential-free servers only.** The 9 that boot without secrets are biased toward smaller
  servers (same bias the paper acknowledged).
- **Versions are 2026-12-08's.** They differ from the paper's 2026-09-03 set — and that
  difference is exactly what moved the total.

---

## 12. File manifest

```
experiments/2026-12-mcp-token-cost/
├── EXPERIMENT.md            # this document
├── notes.md                 # condensed lab notes + draft post
├── config.yaml              # BASELINE: 9 servers, drop_servers: []
├── config.intervention.yaml # INTERVENTION: identical but drop_servers: ["notion"]
├── probe.js                 # the swappable component: stdio MCP client + o200k_base counter
├── intervention.py          # run(config, seed) entrypoint the shared runner calls
├── package.json             # Node deps (@modelcontextprotocol/sdk, gpt-tokenizer)
├── results/                 # timestamped manifests, per-seed results, detail JSONs, run logs
├── captures/     (gitignored) # per-run spec + tool-name captures
└── node_modules/ (gitignored) # installed Node deps
```

Reusable harness imported (not copied): `shared/runner.py`, `shared/modal_runner.py`,
`shared/seeds.py`.

## 13. Reproducibility / provenance

Every run writes `results/manifest_<timestamp>.json` with the git commit (+ dirty flag), full
`pip freeze`, Python version, platform, the resolved config, and the seeds. Per-server resolved
versions live in `results/detail_<arm>_seed<N>_<timestamp>.json`. Re-running on the same server
versions reproduces the numbers to the token; re-running later will drift as `npx` resolves newer
versions — which is the point.

## 14. Appendix — the money math (reproducing the paper's framing)

At the paper's quoted Gemini 3.8 Flash rate of **$0.75 per million input tokens** (introductory,
through 2026-12-31):

| | Paper (38,900 tok) | Ours (43,939 tok) |
|---|---|---|
| Per uncached turn | $0.0292 | $0.0330 |
| Per 1,000 turns | $29.18 | $32.95 |
| 1,000 turns/day for a month | $875 | $989 |
| After rate doubles to $1.50/M (2027-01-01) | $1,751/mo | $1,978/mo |

Prompt caching collapses these to near-zero for a stable prefix — but only if someone has looked
at the prefix at least once. This experiment is that look.
