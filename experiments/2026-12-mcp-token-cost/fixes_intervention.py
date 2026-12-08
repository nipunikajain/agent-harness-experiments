"""Part 2 entrypoint: test the fixes on a live model.

The shared runner calls ``run(config, seed)`` once per seed (= independent repeat). Each call
makes ONE live Claude request with the 115 tool definitions presented the way ``config["arm"]``
says, and returns the real billed token usage + latency. The only field that differs between
the config.fix_*.yaml files is ``arm``.

Selected by ``entrypoint: fixes_intervention.py`` in those configs (Part 1, measuring the
problem, uses the default ``intervention.py``).

Needs ANTHROPIC_API_KEY (or an `ant auth login` profile). Tool definitions come from
``tools_raw.json`` (dumped from the 9 MCP servers by ``dump_tools.mjs``). The request-building
and API call live in ``measure_fixes.py`` so the CLI and this entrypoint share one implementation.
"""
from __future__ import annotations

import measure_fixes  # sibling module; the runner puts this dir on sys.path


def run(config: dict, seed: int) -> dict:
    arm = config.get("arm", "baseline")
    prompt = config["prompt"]
    max_tokens = int(config.get("max_tokens", 64))

    client_tools, _name_map, _raw = measure_fixes.load_client_tools()

    import anthropic
    client = anthropic.Anthropic()

    r = measure_fixes.call_once(client, arm, client_tools, prompt, max_tokens=max_tokens)

    # Numeric metrics are summarized as mean±std by the runner; strings are shown, not averaged.
    return {
        "input_tokens": r["input_tokens"],
        "output_tokens": r["output_tokens"],
        "cache_read": r["cache_read"],
        "cache_write": r["cache_write"],
        "latency_s": r["latency_s"],
        "n_tool_blocks": r["n_tool_blocks"],
        "n_client_tools": len(client_tools),
        "arm": arm,
        "stop_reason": r["stop_reason"],
    }
