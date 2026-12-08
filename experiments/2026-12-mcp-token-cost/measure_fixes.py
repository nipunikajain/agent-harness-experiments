#!/usr/bin/env python3
"""
LLM experiment: measure the REAL token + latency cost of MCP context mitigations,
with a live model (Claude Haiku 5.5), across three arms.

Single variable = how the 115 tool definitions are presented to the model:
  A0 baseline     : all tools declared normally (specs resident in context)
  A1 tool_search  : all tools defer_loading=true + a tool_search tool (lazy load)
  A2 code_exec    : code_execution tool + tools callable from code (programmatic)

Ground-truth tokens come from the API's usage field, not our tokenizer.

Modes:
  --dry-run   build each arm's request and tokenize the tools block locally with
              tiktoken (o200k_base). NO API call, NO spend. Sanity floor only.
  --smoke     one real call per arm (cheapest possible), prints usage + latency.
  (default)   full M1: tasks x arms x repeats, writes results + mean/std table.

Needs ANTHROPIC_API_KEY (or `ant auth login`) for anything that calls the API.
"""
import argparse
import json
import os
import re
import statistics
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS_RAW = HERE / "tools_raw.json"
MODEL = "claude-haiku-5-5"

# Server tool / beta identifiers (from the claude-api skill, 2026-11).
TOOL_SEARCH_TOOL = {"type": "tool_search_tool_regex_20251119", "name": "tool_search_tool_regex"}
CODE_EXEC_TOOL = {"type": "code_execution_20260120", "name": "code_execution"}
CODE_EXEC_BETA = "code-execution-2025-08-25"

NAME_RE = re.compile(r"[^a-zA-Z0-9_-]")


def load_client_tools():
    """Convert the captured MCP tool specs into Anthropic client-tool dicts.
    Returns (tools, name_map) where name_map[new]=orig for any sanitized names."""
    raw = json.loads(TOOLS_RAW.read_text())
    tools, name_map, seen = [], {}, set()
    for server, info in raw["servers"].items():
        for t in info.get("tools", []):
            orig = t["name"]
            name = NAME_RE.sub("_", orig)[:128]
            # keep names unique after sanitizing
            base, i = name, 1
            while name in seen:
                name = f"{base}_{i}"[:128]
                i += 1
            seen.add(name)
            if name != orig:
                name_map[name] = orig
            tools.append({
                "name": name,
                "description": t.get("description", "") or "",
                "input_schema": t.get("inputSchema", {}) or {"type": "object", "properties": {}},
                "_server": server,  # stripped before sending
            })
    return tools, name_map, raw


def strip_meta(t):
    return {k: v for k, v in t.items() if not k.startswith("_")}


def build_arm(arm, client_tools):
    """Return (tools_param, extra_betas) for the given arm."""
    base = [strip_meta(t) for t in client_tools]
    if arm == "baseline":
        return base, []
    if arm == "tool_search":
        deferred = [{**t, "defer_loading": True} for t in base]
        return [TOOL_SEARCH_TOOL] + deferred, []
    if arm == "code_exec":
        callable_tools = [{**t, "allowed_callers": [CODE_EXEC_TOOL["type"]]} for t in base]
        return [CODE_EXEC_TOOL] + callable_tools, [CODE_EXEC_BETA]
    raise ValueError(arm)


ARMS = ["baseline", "tool_search", "code_exec"]

# M1 "definition tax" prompt: deliberately needs NO tool, so we isolate the cost
# of the tool definitions sitting in context.
M1_TASKS = {
    "no_tool_hello": "Reply with exactly the single word: READY. Do not use any tools.",
}


def dry_run(client_tools):
    import tiktoken
    enc = tiktoken.get_encoding("o200k_base")
    print(f"\nDRY RUN — local o200k estimate of each arm's tools block (NO API call)\n")
    print(f"{'arm':<14}{'#tool entries':>14}{'tools-block tok (est)':>24}")
    print("-" * 52)
    for arm in ARMS:
        tools_param, betas = build_arm(arm, client_tools)
        blob = json.dumps(tools_param, separators=(",", ":"))
        n = len(enc.encode(blob))
        print(f"{arm:<14}{len(tools_param):>14}{n:>24,}")
    print("\nNote: this is a local sanity floor. The real comparison is the API's")
    print("usage.input_tokens at run time (tool_search's deferred specs are NOT sent).")


def call_once(client, arm, client_tools, prompt, max_tokens=64):
    tools_param, betas = build_arm(arm, client_tools)
    kwargs = dict(
        model=MODEL,
        max_tokens=max_tokens,
        tools=tools_param,
        messages=[{"role": "user", "content": prompt}],
    )
    t0 = time.time()
    if betas:
        resp = client.beta.messages.create(betas=betas, **kwargs)
    else:
        resp = client.messages.create(**kwargs)
    dt = time.time() - t0
    u = resp.usage
    n_tool_use = sum(1 for b in resp.content if getattr(b, "type", "") in
                     ("tool_use", "server_tool_use", "tool_search_tool_result",
                      "code_execution_tool_result", "bash_code_execution_tool_result"))
    return {
        "arm": arm,
        "input_tokens": u.input_tokens,
        "output_tokens": u.output_tokens,
        "cache_read": getattr(u, "cache_read_input_tokens", 0) or 0,
        "cache_write": getattr(u, "cache_creation_input_tokens", 0) or 0,
        "latency_s": round(dt, 3),
        "stop_reason": resp.stop_reason,
        "n_tool_blocks": n_tool_use,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--repeats", type=int, default=5)
    args = ap.parse_args()

    client_tools, name_map, raw = load_client_tools()
    print(f"loaded {len(client_tools)} client tools from {len(raw['servers'])} servers "
          f"({raw['total_tokens_o200k']:,} o200k tok); sanitized names: {len(name_map)}")

    if args.dry_run:
        dry_run(client_tools)
        return

    import anthropic
    client = anthropic.Anthropic()

    if args.smoke:
        print("\nSMOKE — one real call per arm (cheapest):\n")
        for arm in ARMS:
            try:
                r = call_once(client, arm, client_tools, M1_TASKS["no_tool_hello"])
                print(f"  {arm:<12} in={r['input_tokens']:>7,}  out={r['output_tokens']:>4}  "
                      f"{r['latency_s']:>6}s  stop={r['stop_reason']}  tool_blocks={r['n_tool_blocks']}")
            except Exception as e:
                print(f"  {arm:<12} ERROR: {type(e).__name__}: {e}")
        return

    # full M1
    rows = []
    for task_name, prompt in M1_TASKS.items():
        for arm in ARMS:
            for seed in range(args.repeats):
                try:
                    r = call_once(client, arm, client_tools, prompt)
                    r.update(task=task_name, seed=seed)
                    rows.append(r)
                    print(f"  {task_name}/{arm}/seed{seed}: in={r['input_tokens']:,} "
                          f"lat={r['latency_s']}s")
                except Exception as e:
                    print(f"  {task_name}/{arm}/seed{seed}: ERROR {type(e).__name__}: {e}")
    ts = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = HERE / "results" / f"m1_{ts}.json"
    out.write_text(json.dumps({"model": MODEL, "rows": rows}, indent=2))

    print(f"\n{'arm':<14}{'input tok (mean±std)':>26}{'latency s (mean±std)':>24}")
    print("-" * 64)
    for arm in ARMS:
        ins = [r["input_tokens"] for r in rows if r["arm"] == arm]
        lat = [r["latency_s"] for r in rows if r["arm"] == arm]
        if not ins:
            continue
        istd = statistics.pstdev(ins) if len(ins) > 1 else 0
        lstd = statistics.pstdev(lat) if len(lat) > 1 else 0
        print(f"{arm:<14}{f'{statistics.mean(ins):,.0f} ± {istd:,.0f}':>26}"
              f"{f'{statistics.mean(lat):.2f} ± {lstd:.2f}':>24}")
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
