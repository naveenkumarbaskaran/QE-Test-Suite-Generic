#!/usr/bin/env node
/**
 * compress-context.js
 * Called by the PreCompact hook before Claude Code compacts the conversation.
 * Reads local state and outputs a structured summary that Claude should preserve
 * across the compaction boundary.
 *
 * Borrowed structure from Hermes Agent context_compressor.py summary template.
 *
 * Usage:
 *   node compress-context.js
 *
 * Output: JSON { systemMessage: "<markdown summary>" }
 * Exit 0 always — hook must not fail.
 */

const fs   = require('fs');
const path = require('path');

const ROOT         = process.cwd();
const PROFILE_PATH = path.join(ROOT, '.claude', 'user-profile.local.json');
const MEMORY_PATH  = path.join(ROOT, '.claude', 'user-memory.local.md');
const FOCUS_PATH   = path.join(ROOT, 'workspace', 'focus.local.json');
const REPORTS_DIR  = path.join(ROOT, 'workspace', 'reports');
const CRON_MANAGER = path.join(ROOT, '.claude', 'scripts', 'cron-manager.js');

function today() {
  return new Date().toISOString().slice(0, 10);
}

function safeRead(file) {
  try { return fs.readFileSync(file, 'utf8'); } catch { return null; }
}

function safeJSON(file) {
  const raw = safeRead(file);
  if (!raw) return null;
  try { return JSON.parse(raw); } catch { return null; }
}

function todaysReports() {
  const dir = path.join(REPORTS_DIR, today());
  if (!fs.existsSync(dir)) return [];
  return fs.readdirSync(dir)
    .filter(f => f.endsWith('.md'))
    .sort()
    .map(f => `workspace/reports/${today()}/${f}`);
}

function activeCronJobs() {
  try {
    const { execSync } = require('child_process');
    const out = execSync(`node "${CRON_MANAGER}" --list`, { timeout: 3000 }).toString();
    const data = JSON.parse(out);
    const active = (data.jobs || []).filter(j => j.enabled && j.state !== 'completed');
    return active.map(j => ({
      id:       j.id,
      name:     j.name,
      schedule: j.schedule.display || j.schedule.kind,
      next_run: j.next_run_at ? j.next_run_at.slice(0, 16).replace('T', ' ') : 'unknown',
    }));
  } catch {
    return [];
  }
}

function memorySnippet() {
  const raw = safeRead(MEMORY_PATH);
  if (!raw) return null;
  // Extract top 5 non-empty lines after headings
  const bullets = raw.split('\n')
    .filter(l => l.trim() && !l.startsWith('#') && !l.startsWith('---'))
    .slice(0, 5)
    .map(l => l.trim());
  return bullets.length ? bullets.join('\n') : null;
}

function main() {
  const profile = safeJSON(PROFILE_PATH) || {};
  const focus   = safeJSON(FOCUS_PATH) || {};
  const reports = todaysReports();
  const jobs    = activeCronJobs();
  const memory  = memorySnippet();

  const user  = profile.first_name || profile.name || 'unknown';
  const iNum  = profile.i_number || '';
  const team  = profile.team || profile.team_focus || '';
  const focusLabel = focus.delivery || focus.label || focus.name || '';

  const lines = [
    '## Pre-Compaction Context Snapshot',
    '',
    '### Session Identity',
    `- User: ${user}${iNum ? ` (${iNum})` : ''}${team ? ` | Team: ${team}` : ''}${focusLabel ? ` | Focus: ${focusLabel}` : ''}`,
    `- Date: ${today()}`,
    '',
    '### Active Work',
    '[Claude: fill from conversation — current task/request being worked on]',
    '',
    '### Completed This Session',
    '[Claude: fill from conversation — actions taken, tools called, key results]',
    '',
    '### Open Items',
    '[Claude: fill from conversation — unresolved tasks, pending decisions, blockers]',
    '',
    '### Key Facts Established',
    '[Claude: fill from conversation — test case IDs, SAP system values, field names, decisions made]',
    '',
  ];

  if (memory) {
    lines.push('### Persistent Memory (user-memory.local.md)');
    lines.push(memory);
    lines.push('');
  }

  if (reports.length > 0) {
    lines.push('### Reports Generated Today');
    for (const r of reports) lines.push(`- ${r}`);
    lines.push('');
  }

  if (jobs.length > 0) {
    lines.push('### Active Cron Jobs');
    for (const j of jobs) lines.push(`- ${j.name} (${j.schedule}) — next: ${j.next_run}`);
    lines.push('');
  }

  lines.push('### Skills Available');
  lines.push('78 skills loaded — run /cron-jobs, /my-routines, /memory for system state');

  const summary = lines.join('\n');

  console.log(JSON.stringify({ systemMessage: summary }));
}

main();
