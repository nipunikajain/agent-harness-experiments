# MCP tools eat your context before you type a word — how much, and what fixes it

One experiment, one story: **the problem → how big it is → what it costs you → how it can be
solved → which solutions actually work when tested.** Written in plain language; technical
words are explained where they first appear.

---

## In one paragraph

When an AI assistant is connected to several MCP servers (plug-ins that give it tools like
"search Notion" or "query a database"), every server loads the full description of every tool
into the AI's memory up front — whether or not the tools get used. We connected 9 common
servers (115 tools) and measured it: **67,408 tokens** are spent before the first message,
about **a third of a 200,000-token memory**. Then we tested the fixes on a live model.
**Tool Search cut it to 701 tokens (−99%)**. **Code Execution cut it to 29,635 (−56%)**.
Both add a fraction of a second per request.

## Quick facts

| | |
|---|---|
| Setup | 9 MCP servers, 115 tools, all loaded |
| The problem, measured | **67,408 tokens** used before message #1 (Claude Haiku 5.5, real billing) |
| Share of a 200k memory | **~34%** |
| Fix 1: Tool Search | **701 tokens (−99.0%)**, +0.27 s per request |
| Fix 2: Code Execution | **29,635 tokens (−56.0%)**, +0.78 s per request |
| Fix 3: disconnect one unused server | **−40%** from removing Notion alone |
| Repeats | 3–5 per measurement; token counts identical every time |
| Total spend | about **$0.06** |
| Date | 8 December 2026 |

---

## 1. The problem

A few terms first:

- **MCP server** — a plug-in that gives an AI assistant tools. One server usually offers many
  tools ("create page", "delete row", …).
- **Tool definition** — the text that describes one tool to the AI: its name, a short
  description, and a detailed specification of every input it accepts (the **schema**).
- **Token** — the unit AI models count text in, roughly ¾ of a word. You are billed per token,
  and the model's memory is limited in tokens.
- **Context window** — the model's working memory. 200,000 tokens is a common size.

The problem: **when you connect MCP servers, every tool definition from every server is loaded
into the context window at the start, and stays there for every message.** It happens whether
you use one tool or none. Nothing on screen shows you how much space this takes.

## 2. How big is it? We measured.

We started all 9 servers, asked each one for its tool list, and counted.

```
Tokens per server (standard o200k token counter)

Notion              █████████████████████████████████████████████████  17,476   24 tools
MongoDB             ██████████████████████████████████                 12,095   25 tools
Playwright          █████████████                                        4,572   25 tools
Filesystem          ████████                                             2,853   14 tools
Memory              ███████                                              2,430    9 tools
Everything          █████                                                1,710   13 tools
Context7            ████                                                 1,304    2 tools
SequentialThinking  ███                                                  1,002    1 tool
Exa                 █                                                      497    2 tools
                                                                        ───────
                                                             TOTAL       43,939  115 tools
```

We counted two ways, and both numbers matter:

| How we counted | Result | What it means |
|---|---|---|
| Standard token counter (o200k, the GPT-family one) on the raw tool text | **43,939** | Good for comparing servers with each other |
| What Claude actually bills when the same 115 tools are sent to it | **67,408** | The real cost on Claude — **53% higher** |

The second number is the one you pay. Claude splits text into tokens differently, and the API
adds some packaging around each tool.

Three things the measurement showed:

```mermaid
pie showData
    title What the tool-definition text is made of
    "Input specifications (schema)" : 72.0
    "Punctuation and tool names" : 19.6
    "Human-readable descriptions" : 8.4
```

- **Most of it is schema.** 72% is machine-readable input specifications; only 8% is the
  descriptions.
- **A few servers dominate.** Notion and MongoDB together are two-thirds of the total.
- **Number of tools doesn't predict cost.** Exa's 2 tools cost half of SequentialThinking's 1.

## 3. The impact

**Memory.** 67,408 tokens is about 34% of a 200,000-token context window, gone before the
conversation starts. That space can't hold your documents, code, or chat history.

**Money.** Unless caching is on, those tokens are billed again on every message:

| Model (price per 1M input tokens) | Per message | 250 messages/day for a month |
|---|---|---|
| Haiku 5.5 ($0.10) | $0.007 | ~$51 |
| Sonnet 5.5 ($2) | $0.13 | ~$1,010 |
| Opus 5.5 ($4) | $0.27 | ~$2,020 |

*(List prices, no caching. We measured the 67,408 on Haiku 5.5; the other rows assume the same
count.)*

**How often it happens:**

| When | What happens |
|---|---|
| Every message | All tool definitions are sent and billed again |
| Every new conversation | They are loaded fresh before your first word |
| Every server update | The size can change without anyone noticing. A published measurement of these same servers from September had MongoDB at 7,926 tokens; ours is 12,095 |

## 4. How it can be solved

There are four ideas. The first two change *how* tools are loaded; the last two are simpler.

| Solution | The idea |
|---|---|
| **Tool Search** | Don't load the definitions. Give the model a search tool; it looks up and loads a tool's definition only when it needs that tool. |
| **Code Execution** | Give the model a "run code" tool and let it call the other tools from code it writes, instead of one definition-heavy call at a time. |
| **Disconnect what you don't use** | Fewer servers connected, fewer definitions loaded. |
| **Prompt caching** | The provider remembers the unchanged definitions so you aren't billed full price each message. Lowers the bill, but the definitions still fill the memory. |

Two products are built on the same ideas and were **not tested here** because they can't be
run outside their own platforms: Cloudflare's "Code Mode" (code execution; Cloudflare reports
−99.9%) and Cursor's "dynamic context discovery" (search; Cursor reports −46.9%). Those are the
vendors' own figures.

## 5. Testing the solutions

We sent the same 115 tool definitions to a live model (Claude Haiku 5.5) three ways and read
the token count off the bill. Only one thing changed between runs: how the tools were handed
over. The request itself was a trivial one that needs no tool ("reply READY"), so everything
measured is overhead from the tool definitions.

```
Tokens used before the first message (lower is better)

No fix            ████████████████████████████████████████████████  67,408
Code Execution    █████████████████████                             29,635   −56%
Tool Search       ▌                                                    701   −99%
```

| Solution | Tokens before message #1 | Saved | Response time | Tested how |
|---|---|---|---|---|
| No fix (baseline) | **67,408** | — | 0.92 s | live model, 5 runs |
| **Tool Search** | **701** | **−99.0%** | 1.19 s (+0.27 s) | live model, 5 runs |
| **Code Execution** | **29,635** | **−56.0%** | 1.70 s (+0.78 s) | live model, 5 runs |
| **Disconnect Notion** | 26,463 of 43,939 | **−39.8%** | not measured | token counter, 3 runs |
| Prompt caching | unchanged | 0% of memory | not measured | not tested |
| Cloudflare Code Mode | — | −99.9% (vendor's figure) | — | not tested |
| Cursor dynamic discovery | — | −46.9% (vendor's figure) | — | not tested |

Token counts were identical on every repeat. Response times varied a little between runs
(±0.07 s to ±0.35 s). Every run with a fix was slower than every run without one; the two
fixes' times overlapped each other, so "Code Execution is slower than Tool Search" is a
tendency in 5 runs, not a firm result.

**What the results say:**

1. **Tool Search removes almost all of it.** 67,408 → 701. The definitions really are kept out
   of memory until needed.
2. **Code Execution removes about half.** 67,408 → 29,635. Anthropic quotes about −98% for code
   execution, but that figure is for a hosted setup that only works with web-hosted MCP
   servers. Ours run locally, so we tested the version that works locally, and it gives −56%.
3. **Disconnecting one heavy server is a big, free win.** Removing Notion alone takes out 40%.
4. **Each fix costs a little time.** A quarter of a second for Tool Search, three-quarters for
   Code Execution, on this trivial request.

## 6. What to do about it

| Your situation | Do this |
|---|---|
| Many MCP servers connected | Turn on **Tool Search**. It recovered 99% of the lost memory here. |
| A server you rarely use | **Disconnect it.** Costs nothing. |
| Bill is the main concern | Turn on **prompt caching** as well. |
| Only a handful of small tools | Leave it. The overhead is small and the fixes add delay. |

## 7. How the experiment was run

```mermaid
flowchart TB
    A["Start 9 MCP servers<br/>ask each: 'what tools do you offer?'"] --> B["115 tool definitions"]
    B --> C["Part 1: count the tokens<br/>43,939 (token counter)"]
    C --> C2["Repeat with Notion removed<br/>26,463"]
    B --> D["Part 2: send them to a live model, 3 ways"]
    D --> E["No fix: 67,408"]
    D --> F["Tool Search: 701"]
    D --> G["Code Execution: 29,635"]
```

**Part 1 — measure the problem** (no AI model needed, costs nothing)

1. Start each of the 9 servers and do the standard MCP handshake.
2. Ask each for its tool list and save the answer exactly as received.
3. Count the tokens. Repeat 3 times; the count was identical each time.
4. Run again with Notion removed, changing nothing else.

**Part 2 — test the fixes** (live model, about $0.06)

1. Take the same 115 tool definitions from Part 1.
2. Send them to Claude Haiku 5.5 with a trivial request, three ways: as-is, with Tool Search,
   with Code Execution.
3. Read the token count and response time from each reply.
4. Repeat each 5 times.

**The 9 servers** (latest versions on 8 Dec 2026): filesystem 1.0.0, memory 1.0.0,
sequentialthinking 1.0.0, everything 1.0.0, playwright 1.66.0-alpha, notion 1.0.0,
mongodb 1.12.0, context7 4.9.7, exa 3.5.1.

## 8. How we checked the numbers

- **Second token counter.** Recounting with OpenAI's own `tiktoken` matched exactly on Notion
  (17,476) and within 0.08% on MongoDB.
- **Independent arithmetic check.** A separate AI reviewer recomputed every Part 1 total and
  percentage from the raw data; no errors.
- **Same tools in both parts.** The tool definitions were captured again for Part 2 and came
  to the same 43,939 tokens across the same 115 tools.
- **One-call trial first.** Each fix was tried with a single call before the full run.

## 9. Limits

- **Response time was measured on a trivial request.** It shows per-request overhead, not how
  the fixes behave on a long task where the model actually searches for and calls tools. With
  Tool Search the model would load some definitions back in as it works, so the real saving on
  a working task will be below 99%. That end-to-end test has not been run yet.
- **Tool definitions only.** MCP servers can also add "resources" and "prompts", so the true
  overhead is at least this much.
- **One model, one day.** Haiku 5.5 on 8 Dec 2026. Other models count tokens a little
  differently, and server updates will move the numbers.
- **Servers that need no login.** All 9 list their tools without credentials, which leans
  toward smaller servers.
- **Caching and the two vendor products were not tested.**

## 10. Files and how to reproduce

```
experiments/2026-12-mcp-token-cost/
├── EXPERIMENT.md              ← this document
├── notes.md                   ← technical lab notes
│
│   Part 1 — measure the problem
├── probe.js                   ← starts servers, collects tool lists, counts tokens
├── intervention.py            ← runs probe.js under the shared test runner
├── config.yaml                ← all 9 servers
├── config.intervention.yaml   ← same, with Notion removed
├── package.json               ← Node libraries probe.js needs
│
│   Part 2 — test the fixes
├── dump_tools.mjs             ← saves the full tool definitions to tools_raw.json
├── tools_raw.json             ← the 115 tool definitions
├── measure_fixes.py           ← sends them to the model three ways
├── fixes_intervention.py      ← runs one fix under the shared test runner
├── config.fix_baseline.yaml   ← no fix
├── config.fix_tool_search.yaml
├── config.fix_code_exec.yaml
│
└── results/                   ← saved numbers and run details for every run
```

Part 1 (free; needs Node 22, Python 3.11, internet):

```bash
cd experiments/2026-12-mcp-token-cost && npm install && cd -
```

```bash
python -m shared.runner --experiment experiments/2026-12-mcp-token-cost
```

```bash
python -m shared.runner --experiment experiments/2026-12-mcp-token-cost --config config.intervention.yaml
```

Part 2 (needs an Anthropic API key in `ANTHROPIC_API_KEY`; a few cents in total):

```bash
python -m shared.runner --experiment experiments/2026-12-mcp-token-cost --config config.fix_baseline.yaml
```

```bash
python -m shared.runner --experiment experiments/2026-12-mcp-token-cost --config config.fix_tool_search.yaml
```

```bash
python -m shared.runner --experiment experiments/2026-12-mcp-token-cost --config config.fix_code_exec.yaml
```

---

*Background: this cost was first written up by Decoding AI on Towards AI (September 2026),
which counted 38,900 tokens for a similar set of 9 servers. Our Part 1 repeated that
measurement three months later and got 43,939.*
