#!/usr/bin/env node
/**
 * struggle-monitor.js
 * Continuous local learning agent for the EAM Test Suite.
 *
 * Records struggle signals (skill failures, retries, HITL pauses, user corrections)
 * to a local gitignored log, distils patterns over time, and injects learned
 * context into every agent session so Dhruv gets better on repeated tasks.
 *
 * Storage:
 *   .claude/scripts/.struggle-log.json    — raw events (gitignored, personal)
 *   .claude/scripts/.learned-patterns.json — distilled patterns (gitignored)
 *
 * Upstream path:
 *   When a pattern has ≥N confirmed-good runs, flag it for /contribute to upstream.
 *
 * Usage:
 *   node struggle-monitor.js --record '{"type":"skill_fail",...}'  — append one event
 *   node struggle-monitor.js --summary                             — human-readable report
 *   node struggle-monitor.js --session                             — SESSION_CONTEXT injection
 *   node struggle-monitor.js --patterns                            — JSON pattern list
 *   node struggle-monitor.js --contribute-ready                    — patterns ready for upstream
 */

const fs   = require('fs');
const path = require('path');

const ROOT         = process.cwd();
const LOG_FILE     = path.join(ROOT, '.claude', 'scripts', '.struggle-log.json');
const PATTERNS_FILE = path.join(ROOT, '.claude', 'scripts', '.learned-patterns.json');

const MAX_LOG_EVENTS  = 500;  // rolling window
const PATTERN_PROMOTE = 3;    // confirmed-good runs before flagging for upstream
const STRUGGLE_TYPES  = ['skill_fail', 'retry', 'hitl', 'user_correction', 'llm_confusion'];

// ── Helpers ───────────────────────────────────────────────────────────────────

function now() { return new Date().toISOString(); }

function readJson(file, fallback) {
  try { return JSON.parse(fs.readFileSync(file, 'utf8')); }
  catch { return fallback; }
}

function writeJson(file, data) {
  try {
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, JSON.stringify(data, null, 2) + '\n', 'utf8');
  } catch (e) {
    process.stderr.write('struggle-monitor write error: ' + e.message + '\n');
  }
}

function loadLog()      { return readJson(LOG_FILE, []); }
function loadPatterns() { return readJson(PATTERNS_FILE, []); }

// ── Event recording ───────────────────────────────────────────────────────────

/**
 * Record a struggle event. Called by graph.py via subprocess.
 * event = {
 *   type:    'skill_fail' | 'retry' | 'hitl' | 'user_correction' | 'llm_confusion'
 *   skill:   string           — skill name or '' for agent-level
 *   input:   string           — user's original input (truncated)
 *   error:   string           — error message or correction text
 *   context: string           — extra context (step description, etc.)
 *   actor:   string           — i_number
 *   run_id:  string
 * }
 */
function recordEvent(event) {
  const log = loadLog();
  log.push({ ...event, ts: now() });
  // Rolling window
  const trimmed = log.slice(-MAX_LOG_EVENTS);
  writeJson(LOG_FILE, trimmed);
  // Immediately try to distil new patterns
  distilPatterns(trimmed);
}

// ── Pattern distillation ──────────────────────────────────────────────────────

/**
 * Scan the raw log and extract recurring patterns.
 * A pattern = same (skill + error_signature) seen ≥2 times.
 * Once confirmed good (user ran it successfully after the struggle), mark as learned.
 */
function distilPatterns(log) {
  const patterns = loadPatterns();
  const freq = {};  // key → { count, first_seen, last_seen, skill, sig, example_error, example_input }

  for (const ev of log) {
    if (!STRUGGLE_TYPES.includes(ev.type)) continue;
    const sig = _errorSig(ev.error || '');
    const key = `${ev.skill || 'agent'}::${sig}`;
    if (!freq[key]) {
      freq[key] = { count: 0, first_seen: ev.ts, skill: ev.skill || '', sig,
                    example_error: ev.error || '', example_input: ev.input || '',
                    example_context: ev.context || '', type: ev.type };
    }
    freq[key].count++;
    freq[key].last_seen = ev.ts;
  }

  // Merge with existing patterns, update counts
  const updated = [...patterns];
  for (const [key, info] of Object.entries(freq)) {
    if (info.count < 2) continue;  // not a pattern yet, just a one-off
    const existing = updated.find(p => p.key === key);
    if (existing) {
      existing.count = info.count;
      existing.last_seen = info.last_seen;
    } else {
      updated.push({
        key,
        skill:           info.skill,
        type:            info.type,
        error_sig:       info.sig,
        example_error:   info.example_error.slice(0, 300),
        example_input:   info.example_input.slice(0, 200),
        example_context: info.example_context.slice(0, 200),
        count:           info.count,
        first_seen:      info.first_seen,
        last_seen:       info.last_seen,
        good_runs:       0,       // confirmed successes after struggle
        learned:         false,   // promoted to inject into context
        contribute_ready: false,  // ready to push to upstream
        fix_hint:        '',      // filled in after a successful run resolves this pattern
      });
    }
  }

  writeJson(PATTERNS_FILE, updated);
}

/**
 * Reduce an error string to a short signature for grouping.
 * e.g. "Unknown column name AS4TEXT" → "unknown_column_AS4TEXT"
 */
function _errorSig(error) {
  return error
    .toLowerCase()
    .replace(/[^a-z0-9_]+/g, '_')
    .replace(/^_+|_+$/g, '')
    .slice(0, 60);
}

// ── Good-run recording ────────────────────────────────────────────────────────

/**
 * Called when a skill succeeds after a previous struggle for the same skill.
 * Increments good_runs and marks as learned once threshold is hit.
 */
function recordGoodRun(skill, fixHint) {
  const patterns = loadPatterns();
  let changed = false;
  for (const p of patterns) {
    if (p.skill !== skill) continue;
    p.good_runs = (p.good_runs || 0) + 1;
    if (fixHint && !p.fix_hint) p.fix_hint = fixHint.slice(0, 300);
    if (p.good_runs >= PATTERN_PROMOTE && !p.learned) {
      p.learned = true;
      p.contribute_ready = true;
    }
    changed = true;
  }
  if (changed) writeJson(PATTERNS_FILE, patterns);
}

// ── Session context injection ─────────────────────────────────────────────────

/**
 * Build a session message: top 5 learned patterns as concise hints.
 * These inject into the agent's planning context automatically.
 */
function buildSessionMessage() {
  const patterns = loadPatterns().filter(p => p.learned && p.fix_hint);
  if (!patterns.length) return null;

  // Sort by most recent + most failed
  patterns.sort((a, b) => b.count - a.count || new Date(b.last_seen) - new Date(a.last_seen));
  const top = patterns.slice(0, 5);

  const lines = top.map(p => {
    const skill = p.skill ? `/${p.skill}` : 'agent';
    return `- ${skill}: ${p.fix_hint}`;
  });

  return `[Learned Patterns]\nApply these when planning — they resolved past failures:\n${lines.join('\n')}`;
}

// ── Summary ───────────────────────────────────────────────────────────────────

function printSummary() {
  const log      = loadLog();
  const patterns = loadPatterns();

  if (!log.length && !patterns.length) {
    console.log('\nNo struggle events recorded yet.\n');
    return;
  }

  const typeCount = {};
  for (const ev of log) typeCount[ev.type] = (typeCount[ev.type] || 0) + 1;

  console.log(`\nStruggle Monitor — ${log.length} events, ${patterns.length} patterns\n`);

  if (Object.keys(typeCount).length) {
    console.log('Event breakdown:');
    for (const [t, n] of Object.entries(typeCount)) console.log(`  ${t}: ${n}`);
    console.log('');
  }

  const learned   = patterns.filter(p => p.learned);
  const pending   = patterns.filter(p => !p.learned && p.count >= 2);
  const contribs  = patterns.filter(p => p.contribute_ready);

  if (pending.length) {
    console.log('Recurring patterns (still failing):');
    for (const p of pending.slice(0, 5)) {
      console.log(`  🔴 ${p.skill || 'agent'} — "${p.error_sig}" (×${p.count})`);
      if (p.example_error) console.log(`     Example: ${p.example_error.slice(0, 100)}`);
    }
    console.log('');
  }

  if (learned.length) {
    console.log('Learned patterns (injected into agent):');
    for (const p of learned.slice(0, 5)) {
      console.log(`  ✅ ${p.skill || 'agent'}: ${p.fix_hint}`);
    }
    console.log('');
  }

  if (contribs.length) {
    console.log(`${contribs.length} pattern(s) ready to share with the team → /contribute`);
  }
}

// ── Contribute-ready export ───────────────────────────────────────────────────

function contributeReady() {
  const patterns = loadPatterns().filter(p => p.contribute_ready);
  if (!patterns.length) { console.log(JSON.stringify({ ready: [], count: 0 })); return; }
  const ready = patterns.map(p => ({
    skill:      p.skill,
    type:       p.type,
    error_sig:  p.error_sig,
    fix_hint:   p.fix_hint,
    count:      p.count,
    good_runs:  p.good_runs,
    last_seen:  p.last_seen,
  }));
  console.log(JSON.stringify({ ready, count: ready.length }));
}

// ── Mark contributed ──────────────────────────────────────────────────────────

function markContributed(key) {
  const patterns = loadPatterns();
  const p = patterns.find(x => x.key === key);
  if (p) {
    p.contribute_ready = false;
    p.contributed_at   = now();
    writeJson(PATTERNS_FILE, patterns);
  }
}

// ── Main ──────────────────────────────────────────────────────────────────────

const args = process.argv.slice(2);

if (args.includes('--record')) {
  const idx = args.indexOf('--record');
  const raw = args[idx + 1] || '{}';
  try {
    const event = JSON.parse(raw);
    recordEvent(event);
    process.stdout.write('ok\n');
  } catch (e) {
    process.stderr.write('bad JSON: ' + e.message + '\n');
    process.exit(1);
  }
  process.exit(0);
}

if (args.includes('--good-run')) {
  const idx     = args.indexOf('--good-run');
  const skill   = args[idx + 1] || '';
  const hintIdx = args.indexOf('--hint');
  const hint    = hintIdx !== -1 ? (args[hintIdx + 1] || '') : '';
  recordGoodRun(skill, hint);
  process.stdout.write('ok\n');
  process.exit(0);
}

if (args.includes('--summary')) {
  printSummary();
  process.exit(0);
}

if (args.includes('--patterns')) {
  console.log(JSON.stringify(loadPatterns(), null, 2));
  process.exit(0);
}

if (args.includes('--contribute-ready')) {
  contributeReady();
  process.exit(0);
}

if (args.includes('--mark-contributed')) {
  const idx = args.indexOf('--mark-contributed');
  markContributed(args[idx + 1] || '');
  process.stdout.write('ok\n');
  process.exit(0);
}

if (args.includes('--session')) {
  const msg = buildSessionMessage();
  if (msg) {
    // Emit as SESSION_CONTEXT line (same format as session-context.js)
    process.stdout.write('[Learned Patterns] ' + msg.split('\n').slice(1).join(' | ') + '\n');
  }
  process.exit(0);
}

// Default: summary
printSummary();
