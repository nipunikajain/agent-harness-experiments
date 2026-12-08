#!/usr/bin/env node
/**
 * MCP tool-definition token probe.
 *
 * For each server in the spec: spawn it over stdio, complete the MCP `initialize`
 * handshake, send `tools/list`, and capture the tools array it returns. Then count
 * tokens on the VERBATIM JSON with the o200k_base encoding (GPT-4o/5 family), exactly
 * as the article under test does:
 *
 *     total   = encode(JSON.stringify(tools)).length
 *     descTok = sum encode(t.description || '')
 *     schema  = sum encode(JSON.stringify(t.inputSchema || {}))
 *
 * (The article JSON.parses a captured file then JSON.stringifies it before encoding, so
 * re-serializing the SDK-parsed tools is the same operation — original whitespace is not
 * part of either measurement.)
 *
 * Usage:  node probe.js --spec <spec.json> --out <capture_dir>
 * Prints one JSON object (the full result) to stdout. Per-server raw tools arrays are
 * written to <capture_dir>/<server>.json.
 */

import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";
import { encode } from "gpt-tokenizer/encoding/o200k_base";
import { readFileSync, writeFileSync, mkdirSync, existsSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

function parseArgs(argv) {
  const out = {};
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === "--spec") out.spec = argv[++i];
    else if (argv[i] === "--out") out.out = argv[++i];
  }
  if (!out.spec || !out.out) {
    console.error("usage: node probe.js --spec <spec.json> --out <capture_dir>");
    process.exit(2);
  }
  return out;
}

function substituteTokens(s) {
  // Allow configs to reference a scratch directory without hard-coding a path.
  return s.replaceAll("{{TMPDIR}}", tmpdir());
}

function tok(s) {
  return encode(s).length;
}

async function withTimeout(promise, ms, onTimeout) {
  let timer;
  const timeout = new Promise((_, reject) => {
    timer = setTimeout(() => {
      try { onTimeout && onTimeout(); } catch {}
      reject(new Error(`timeout after ${ms} ms`));
    }, ms);
  });
  try {
    return await Promise.race([promise, timeout]);
  } finally {
    clearTimeout(timer);
  }
}

async function probeServer(server, timeoutMs) {
  const args = (server.args || []).map(substituteTokens);
  const env = { ...process.env, ...(server.env || {}) };
  const transport = new StdioClientTransport({
    command: server.cmd,
    args,
    env,
    stderr: "ignore",
  });
  const client = new Client(
    { name: "mcp-token-probe", version: "1.0.0" },
    { capabilities: {} }
  );

  const started = Date.now();
  let tools, serverInfo;
  try {
    await withTimeout(client.connect(transport), timeoutMs, () => {
      try { transport.close(); } catch {}
    });
    serverInfo = client.getServerVersion(); // {name, version} from initialize
    const res = await withTimeout(client.listTools(), timeoutMs, () => {
      try { transport.close(); } catch {}
    });
    tools = res.tools || [];
  } catch (e) {
    try { await client.close(); } catch {}
    try { await transport.close(); } catch {}
    return {
      name: server.name,
      ok: false,
      error: String(e && e.message ? e.message : e),
      elapsed_ms: Date.now() - started,
    };
  }
  try { await client.close(); } catch {}
  try { await transport.close(); } catch {}

  // --- tokenization (verbatim, o200k_base) ---
  const totalTokens = tok(JSON.stringify(tools));
  let descTokens = 0;
  let schemaTokens = 0;
  const perTool = tools.map((t) => {
    const d = tok(t.description || "");
    const s = tok(JSON.stringify(t.inputSchema || {}));
    descTokens += d;
    schemaTokens += s;
    return {
      name: t.name,
      tokens: tok(JSON.stringify(t)),
      desc_tokens: d,
      schema_tokens: s,
    };
  });

  return {
    name: server.name,
    ok: true,
    server_info: serverInfo || null,
    elapsed_ms: Date.now() - started,
    n_tools: tools.length,
    total_tokens: totalTokens,
    desc_tokens: descTokens,
    schema_tokens: schemaTokens,
    schema_frac: totalTokens ? schemaTokens / totalTokens : 0,
    desc_frac: totalTokens ? descTokens / totalTokens : 0,
    per_tool: perTool,
    tool_names: tools.map((t) => t.name),
  };
}

function median(nums) {
  if (!nums.length) return 0;
  const a = [...nums].sort((x, y) => x - y);
  const mid = Math.floor(a.length / 2);
  return a.length % 2 ? a[mid] : (a[mid - 1] + a[mid]) / 2;
}

async function main() {
  const { spec: specPath, out: outDir } = parseArgs(process.argv.slice(2));
  const spec = JSON.parse(readFileSync(specPath, "utf8"));
  const servers = spec.servers || [];
  const timeoutMs = (spec.per_server_timeout_sec || 60) * 1000;
  const contextWindow = spec.context_window || 200000;
  if (!existsSync(outDir)) mkdirSync(outDir, { recursive: true });

  const results = [];
  for (const server of servers) {
    process.stderr.write(`  probing ${server.name} … `);
    const r = await probeServer(server, timeoutMs);
    process.stderr.write(r.ok ? `${r.n_tools} tools, ${r.total_tokens} tok\n` : `FAILED (${r.error})\n`);
    if (r.ok) {
      writeFileSync(join(outDir, `${server.name}.json`),
        JSON.stringify(spec.keep_raw ? r : { name: r.name, tool_names: r.tool_names }, null, 2));
    }
    results.push(r);
  }

  const booted = results.filter((r) => r.ok);
  const allPerTool = booted.flatMap((r) => r.per_tool.map((t) => ({ ...t, server: r.name })));
  const allNames = booted.flatMap((r) => r.tool_names);

  // exact name collisions: names that appear more than once across all booted servers
  const nameCounts = {};
  for (const n of allNames) nameCounts[n] = (nameCounts[n] || 0) + 1;
  const exactCollisions = Object.entries(nameCounts).filter(([, c]) => c > 1);

  const substr = (needle) =>
    allNames.filter((n) => n.toLowerCase().includes(needle)).length;

  const totalTokens = booted.reduce((a, r) => a + r.total_tokens, 0);
  const totalSchema = booted.reduce((a, r) => a + r.schema_tokens, 0);
  const totalDesc = booted.reduce((a, r) => a + r.desc_tokens, 0);
  const perToolTokens = allPerTool.map((t) => t.tokens);
  const serverTokens = booted.map((r) => ({ name: r.name, tokens: r.total_tokens }))
    .sort((a, b) => b.tokens - a.tokens);
  const heaviestTool = allPerTool.slice().sort((a, b) => b.tokens - a.tokens)[0] || null;

  const summary = {
    context_window: contextWindow,
    n_servers_requested: servers.length,
    n_servers_booted: booted.length,
    n_servers_failed: results.length - booted.length,
    n_tools_total: allNames.length,
    total_tokens: totalTokens,
    window_pct: (100 * totalTokens) / contextWindow,
    total_schema_tokens: totalSchema,
    total_desc_tokens: totalDesc,
    schema_frac_overall: totalTokens ? totalSchema / totalTokens : 0,
    desc_frac_overall: totalTokens ? totalDesc / totalTokens : 0,
    median_tool_tokens: median(perToolTokens),
    max_tool_tokens: heaviestTool ? heaviestTool.tokens : 0,
    heaviest_tool: heaviestTool ? { server: heaviestTool.server, name: heaviestTool.name, tokens: heaviestTool.tokens } : null,
    top1_server_share: totalTokens ? (serverTokens[0]?.tokens || 0) / totalTokens : 0,
    top3_server_share: totalTokens ? serverTokens.slice(0, 3).reduce((a, s) => a + s.tokens, 0) / totalTokens : 0,
    exact_name_collisions: exactCollisions.length,
    exact_collision_names: exactCollisions.map(([n, c]) => ({ name: n, count: c })),
    substring_counts: {
      get: substr("get"),
      list: substr("list"),
      search: substr("search"),
      create: substr("create"),
    },
    servers_ranked: serverTokens,
    per_server: results.map((r) => ({
      name: r.name,
      ok: r.ok,
      error: r.ok ? null : r.error,
      server_info: r.ok ? r.server_info : null,
      n_tools: r.ok ? r.n_tools : 0,
      total_tokens: r.ok ? r.total_tokens : 0,
      per_tool_tokens: r.ok ? Math.round(r.total_tokens / Math.max(1, r.n_tools)) : 0,
      schema_frac: r.ok ? r.schema_frac : null,
      desc_frac: r.ok ? r.desc_frac : null,
    })),
  };

  // full detail (incl. per-tool) goes to the capture dir; stdout gets the whole object too
  const full = { summary, per_server_detail: results };
  writeFileSync(join(outDir, "_detail.json"), JSON.stringify(full, null, 2));
  process.stdout.write(JSON.stringify(full));
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
