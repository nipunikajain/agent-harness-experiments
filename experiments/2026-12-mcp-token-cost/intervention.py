"""MCP tool-definition token-cost measurement.

Entrypoint the shared runner calls: ``run(config, seed) -> dict[str, float]``.

This is a *measurement* replication, not a model experiment. Each call spawns the configured
MCP servers over stdio (via ``probe.js``), completes the MCP ``initialize`` handshake, sends
``tools/list``, and counts tokens on the verbatim JSON with the o200k_base encoding — exactly
the method of the article under test ("How Much Context Do MCP Servers Actually Cost? We
Measured 38,900 Tokens", Towards AI, 2026-09-07).

The ``seed`` is used as an independent-repeat index: every seed re-spawns and re-probes every
server. Token counts of fixed JSON are deterministic, so across seeds we EXPECT std≈0; the
repeats exist to demonstrate that determinism and to surface any server-boot flakiness, not to
average sampling noise. The single variable under study (``drop_servers``) lets the baseline
(all servers) and intervention (Notion dropped) configs differ in exactly one field.
"""

from __future__ import annotations

import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

EXP_DIR = Path(__file__).resolve().parent


def _build_spec(config: dict) -> dict:
    drop = set(config.get("drop_servers", []) or [])
    servers = [s for s in config.get("servers", []) if s.get("name") not in drop]
    return {
        "servers": servers,
        "per_server_timeout_sec": int(config.get("per_server_timeout_sec", 60)),
        "context_window": int(config.get("context_window", 200000)),
        "keep_raw": bool(config.get("keep_raw", False)),
    }


def run(config: dict, seed: int) -> dict[str, float]:
    if not (EXP_DIR / "node_modules").exists():
        raise RuntimeError(
            "node_modules missing — run `npm install` in "
            f"{EXP_DIR} before running this experiment."
        )

    arm = "no_notion" if config.get("drop_servers") else "baseline"
    spec = _build_spec(config)

    captures = EXP_DIR / "captures" / f"{arm}_seed{seed}"
    captures.mkdir(parents=True, exist_ok=True)
    spec_path = captures / "spec.json"
    spec_path.write_text(json.dumps(spec, indent=2))

    proc = subprocess.run(
        ["node", "probe.js", "--spec", str(spec_path), "--out", str(captures)],
        cwd=EXP_DIR,
        capture_output=True,
        text=True,
        timeout=20 * 60,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"probe.js failed (rc={proc.returncode})\nstderr:\n{proc.stderr[-4000:]}"
        )

    payload = json.loads(proc.stdout)
    s = payload["summary"]

    # Persist the full, non-numeric detail (resolved versions, per-tool breakdown, collision
    # names, boot errors) alongside the runner's own manifest/results.
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    detail_path = EXP_DIR / "results" / f"detail_{arm}_seed{seed}_{ts}.json"
    detail_path.write_text(json.dumps(payload, indent=2))

    # Flat numeric metrics -> the runner aggregates these mean±std across seeds.
    metrics: dict[str, float] = {
        "total_tokens": s["total_tokens"],
        "window_pct": round(s["window_pct"], 3),
        "n_servers_booted": s["n_servers_booted"],
        "n_servers_failed": s["n_servers_failed"],
        "n_tools_total": s["n_tools_total"],
        "median_tool_tokens": s["median_tool_tokens"],
        "max_tool_tokens": s["max_tool_tokens"],
        "schema_frac_overall": round(s["schema_frac_overall"], 4),
        "desc_frac_overall": round(s["desc_frac_overall"], 4),
        "top1_server_share": round(s["top1_server_share"], 4),
        "top3_server_share": round(s["top3_server_share"], 4),
        "exact_name_collisions": s["exact_name_collisions"],
        "names_with_get": s["substring_counts"]["get"],
        "names_with_list": s["substring_counts"]["list"],
        "names_with_search": s["substring_counts"]["search"],
        "names_with_create": s["substring_counts"]["create"],
    }
    # per-server token totals (0 for a server that failed to boot this seed)
    for ps in s["per_server"]:
        metrics[f"tok__{ps['name']}"] = ps["total_tokens"]

    return metrics
