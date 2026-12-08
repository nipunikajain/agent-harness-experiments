#!/usr/bin/env node
/**
 * Dump the FULL tool definitions (name + description + inputSchema) for each server
 * in the spec, so the LLM experiment can pass them to the Messages API as
 * client-defined tools. The token probe only saved names + counts; this saves the
 * raw specs.
 *
 * Also re-measures the o200k_base token total at dump time so the LLM experiment is
 * internally consistent and any drift from the 43,939 baseline is visible.
 *
 * Usage: node dump_tools.mjs --spec <spec.json> --out <tools_raw.json>
 * Run from this directory (needs its node_modules).
 */
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";
import { encode } from "gpt-tokenizer/encoding/o200k_base";
import { readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";

function parseArgs(argv) {
  const out = {};
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === "--spec") out.spec = argv[++i];
    else if (argv[i] === "--out") out.out = argv[++i];
  }
  if (!out.spec || !out.out) {
    console.error("usage: node dump_tools.mjs --spec <spec.json> --out <tools_raw.json>");
    process.exit(2);
  }
  return out;
}
const sub = (s) => s.replaceAll("{{TMPDIR}}", tmpdir());
const tok = (s) => encode(s).length;

async function withTimeout(promise, ms, onTimeout) {
  let timer;
  const timeout = new Promise((_, reject) => {
    timer = setTimeout(() => { try { onTimeout && onTimeout(); } catch {} reject(new Error(`timeout ${ms}ms`)); }, ms);
  });
  try { return await Promise.race([promise, timeout]); } finally { clearTimeout(timer); }
}

async function dumpServer(server, timeoutMs) {
  const transport = new StdioClientTransport({
    command: server.cmd, args: (server.args || []).map(sub),
    env: { ...process.env, ...(server.env || {}) }, stderr: "ignore",
  });
  const client = new Client({ name: "tool-dumper", version: "1.0.0" }, { capabilities: {} });
  try {
    await withTimeout(client.connect(transport), timeoutMs, () => { try { transport.close(); } catch {} });
    const info = client.getServerVersion();
    const res = await withTimeout(client.listTools(), timeoutMs, () => { try { transport.close(); } catch {} });
    const tools = res.tools || [];
    try { await client.close(); } catch {}
    try { await transport.close(); } catch {}
    return { name: server.name, ok: true, version: info?.version || null, tools };
  } catch (e) {
    try { await client.close(); } catch {}
    try { await transport.close(); } catch {}
    return { name: server.name, ok: false, error: String(e?.message || e), tools: [] };
  }
}

async function main() {
  const { spec: specPath, out } = parseArgs(process.argv.slice(2));
  const spec = JSON.parse(readFileSync(specPath, "utf8"));
  const timeoutMs = (spec.per_server_timeout_sec || 60) * 1000;
  const servers = {};
  let total = 0, nTools = 0;
  for (const s of spec.servers || []) {
    process.stderr.write(`  dumping ${s.name} … `);
    const r = await dumpServer(s, timeoutMs);
    if (r.ok) {
      const t = tok(JSON.stringify(r.tools));
      total += t; nTools += r.tools.length;
      process.stderr.write(`${r.tools.length} tools, ${t} tok (v${r.version})\n`);
      servers[s.name] = { version: r.version, n_tools: r.tools.length, total_tokens: t, tools: r.tools };
    } else {
      process.stderr.write(`FAILED (${r.error})\n`);
      servers[s.name] = { ok: false, error: r.error, tools: [] };
    }
  }
  const outObj = {
    measured_at: new Date().toISOString(),
    tokenizer: "o200k_base",
    n_servers: Object.keys(servers).length,
    n_tools_total: nTools,
    total_tokens_o200k: total,
    note: "Full client-tool specs for the LLM experiment. total_tokens_o200k is our own tokenizer estimate; the API's usage.input_tokens is the ground truth at run time.",
    servers,
  };
  writeFileSync(out, JSON.stringify(outObj, null, 2));
  process.stderr.write(`\nTOTAL: ${nTools} tools, ${total} o200k tokens -> ${out}\n`);
}
main().catch((e) => { console.error(e); process.exit(1); });
