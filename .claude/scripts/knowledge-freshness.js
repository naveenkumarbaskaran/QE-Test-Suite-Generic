#!/usr/bin/env node
/**
 * knowledge-freshness.js
 * Checks KNOWLEDGE-INDEX.md for stale entries (> STALE_DAYS old).
 * Called as a cron job. Outputs a warning systemMessage for Claude.
 *
 * Usage:
 *   node knowledge-freshness.js              — print human-readable report
 *   node knowledge-freshness.js --session    — {systemMessage} for cron tick
 *   node knowledge-freshness.js --json       — raw JSON
 *   node knowledge-freshness.js --register   — add default cron job to jobs.json
 */

const fs   = require('fs');
const path = require('path');

const ROOT          = process.cwd();
const INDEX_FILE    = path.join(ROOT, '.claude', 'knowledge', 'KNOWLEDGE-INDEX.md');
const JOBS_FILE     = path.join(ROOT, '.claude', 'scripts', 'cron', 'jobs.json');
const STALE_DAYS    = 30;
const WARN_DAYS     = 25; // soft warning before hard stale

function today() { return new Date().toISOString().slice(0, 10); }

function daysSince(dateStr) {
  if (!dateStr || dateStr === '—') return Infinity;
  const ms = Date.now() - new Date(dateStr).getTime();
  return Math.floor(ms / 86400000);
}

// ── Parse KNOWLEDGE-INDEX.md table rows ────────────────────────────────────────
// Matches: | `path/file.md` | description | 2026-04-09 | source |

function parseIndex() {
  if (!fs.existsSync(INDEX_FILE)) return [];
  const text  = fs.readFileSync(INDEX_FILE, 'utf8');
  const rows  = [];
  const re    = /^\|\s*`([^`]+)`\s*\|\s*([^|]*?)\s*\|\s*([^|]*?)\s*\|\s*([^|]*?)\s*\|/gm;
  let m;
  while ((m = re.exec(text)) !== null) {
    const file    = m[1].trim();
    const desc    = m[2].trim().slice(0, 60);
    const updated = m[3].trim().replace(/^[-—]$/, '');
    const age     = daysSince(updated || null);
    if (file.startsWith('File') || file.startsWith('─')) continue; // header/separator
    rows.push({ file, desc, updated: updated || null, age, unknown: age === Infinity });
  }
  return rows;
}

function classify(entries) {
  const stale   = entries.filter(e => e.age >= STALE_DAYS && !e.unknown);
  const warning = entries.filter(e => e.age >= WARN_DAYS && e.age < STALE_DAYS);
  const unknown = entries.filter(e => e.unknown);
  const fresh   = entries.filter(e => e.age < WARN_DAYS && !e.unknown);
  return { stale, warning, unknown, fresh };
}

// ── --register: add the default cron job if not present ──────────────────────

function registerCronJob() {
  const JOB_ID = 'knowledge-freshness';

  let data = { jobs: [] };
  if (fs.existsSync(JOBS_FILE)) {
    try { data = JSON.parse(fs.readFileSync(JOBS_FILE, 'utf8')); } catch {}
  }

  if (data.jobs.some(j => j.id === JOB_ID)) {
    console.log(`Cron job "${JOB_ID}" already registered.`);
    return;
  }

  const now = new Date();
  // Next Monday 9am
  const next = new Date(now);
  next.setDate(now.getDate() + ((1 + 7 - now.getDay()) % 7 || 7));
  next.setHours(9, 0, 0, 0);

  data.jobs.push({
    id:          JOB_ID,
    name:        'Knowledge Freshness Check',
    prompt:      'Check knowledge base staleness and warn about any files older than 30 days.',
    skill:       null,
    command:     'node .claude/scripts/knowledge-freshness.js --session',
    model:       null,
    schedule:    { kind: 'cron', expr: '0 9 * * 1', display: 'every Monday at 9am' },
    deliver:     'session-message',
    enabled:     true,
    state:       'scheduled',
    created_at:  now.toISOString(),
    next_run_at: next.toISOString(),
    last_run_at: null,
    last_status: null,
    run_count:   0,
  });

  fs.mkdirSync(path.dirname(JOBS_FILE), { recursive: true });
  fs.writeFileSync(JOBS_FILE, JSON.stringify(data, null, 2) + '\n');
  console.log(`✅ Registered cron job "${JOB_ID}" — runs every Monday at 9am.`);
}

// ── Output modes ──────────────────────────────────────────────────────────────

const args    = process.argv.slice(2);
const entries = parseIndex();
const { stale, warning, unknown, fresh } = classify(entries);

if (args.includes('--register')) {
  registerCronJob();
  process.exit(0);
}

if (args.includes('--json')) {
  console.log(JSON.stringify({ today: today(), stale, warning, unknown, fresh, total: entries.length }, null, 2));
  process.exit(0);
}

if (args.includes('--session')) {
  // Emit {systemMessage} for cron tick consumption
  const problems = [
    ...stale.map(e => `${path.basename(e.file)} (${e.age}d old)`),
    ...unknown.map(e => `${path.basename(e.file)} (no date)`),
  ];
  if (!problems.length) {
    // Silent — all fresh or only soft warnings
    if (warning.length) {
      const msg = `[Knowledge] ${warning.length} file(s) approaching stale (>${WARN_DAYS}d): ${warning.map(e => e.file.split('/').pop()).join(', ')} — refresh with /crawl-doc`;
      console.log(JSON.stringify({ systemMessage: msg }));
    }
  } else {
    const names = problems.slice(0, 4).join(', ');
    const extra = problems.length > 4 ? ` +${problems.length - 4} more` : '';
    const msg   = `[Knowledge Stale] ${problems.length} file(s) outdated (>${STALE_DAYS}d): ${names}${extra} — run /crawl-doc to refresh`;
    console.log(JSON.stringify({ systemMessage: msg }));
  }
  process.exit(0);
}

// Human-readable default output
console.log(`\nKnowledge Freshness — ${today()}\n`);
console.log(`Total: ${entries.length} files  |  Fresh: ${fresh.length}  |  Warning: ${warning.length}  |  Stale: ${stale.length}  |  Unknown: ${unknown.length}\n`);

if (stale.length) {
  console.log('🔴 Stale (> 30 days):');
  for (const e of stale) console.log(`  ${e.file.padEnd(45)} ${e.updated || '—'}  (${e.age}d ago)`);
  console.log('');
}
if (warning.length) {
  console.log('⚠️  Approaching stale (> 25 days):');
  for (const e of warning) console.log(`  ${e.file.padEnd(45)} ${e.updated}  (${e.age}d ago)`);
  console.log('');
}
if (unknown.length) {
  console.log('❓ Unknown date (treat as stale):');
  for (const e of unknown) console.log(`  ${e.file}`);
  console.log('');
}
if (fresh.length && !stale.length && !warning.length) {
  console.log('✅ All knowledge files fresh.');
}

console.log('Refresh: /crawl-doc <url>  or  node .claude/scripts/build-knowledge.js --topic <name>');
