#!/usr/bin/env node
/**
 * nudge-engine.js
 * Personalized nudge engine — reads memory, last work, cron schedule, and profile
 * to surface 1-3 ranked proactive suggestions for the current user.
 *
 * Usage:
 *   node nudge-engine.js              — print human-readable nudges
 *   node nudge-engine.js --json       — raw JSON
 *   node nudge-engine.js --session    — {systemMessage} for SessionStart hook
 *   node nudge-engine.js --context    — full context dump (debug)
 */

const fs   = require('fs');
const path = require('path');

const ROOT         = process.cwd();
const PROFILE_FILE = path.join(ROOT, '.claude', 'user-profile.local.json');
const MEMORY_FILE  = path.join(ROOT, '.claude', 'user-memory.local.md');
const FOCUS_FILE   = path.join(ROOT, 'workspace', 'focus.local.json');
const REPORTS_DIR  = path.join(ROOT, 'workspace', 'reports');
const CRON_DIR     = path.join(ROOT, '.claude', 'scripts', 'cron');
const JOBS_FILE    = path.join(CRON_DIR, 'jobs.json');
const STATE_FILE   = path.join(CRON_DIR, '.nudge-state.json');

const NUDGE_COOLDOWN_HOURS = 6; // don't repeat same nudge within N hours

// ── Helpers ───────────────────────────────────────────────────────────────────

function today() { return new Date().toISOString().slice(0, 10); }

function hoursSince(isoStr) {
  if (!isoStr) return Infinity;
  return (Date.now() - new Date(isoStr).getTime()) / 3600000;
}

function daysSince(isoStr) {
  if (!isoStr) return Infinity;
  return Math.floor((Date.now() - new Date(isoStr).getTime()) / 86400000);
}

function readJson(file) {
  try { return JSON.parse(fs.readFileSync(file, 'utf8')); } catch { return null; }
}

function writeJson(file, data) {
  try { fs.writeFileSync(file, JSON.stringify(data, null, 2) + '\n', 'utf8'); } catch {}
}

// ── Context loading ───────────────────────────────────────────────────────────

function loadProfile() { return readJson(PROFILE_FILE) || {}; }
function loadFocus()   { return readJson(FOCUS_FILE) || {}; }

function loadMemory() {
  try {
    const text = fs.readFileSync(MEMORY_FILE, 'utf8');
    const sections = {};
    let current = null;
    for (const line of text.split('\n')) {
      const h = line.match(/^##\s+(.+)/);
      if (h) { current = h[1].trim(); sections[current] = []; continue; }
      if (current && line.trim().startsWith('- ')) {
        sections[current].push(line.trim().slice(2).trim());
      }
    }
    return sections;
  } catch { return {}; }
}

function loadCronJobs() {
  const data = readJson(JOBS_FILE);
  return data ? data.jobs || [] : [];
}

function loadRecentReports(days = 7) {
  const reports = [];
  if (!fs.existsSync(REPORTS_DIR)) return reports;
  const dirs = fs.readdirSync(REPORTS_DIR)
    .filter(d => /^\d{4}-\d{2}-\d{2}$/.test(d) && daysSince(d) <= days)
    .sort().reverse();
  for (const dir of dirs) {
    const full = path.join(REPORTS_DIR, dir);
    const files = fs.readdirSync(full).filter(f => f.endsWith('.md')).map(f => ({
      date: dir,
      name: f.replace(/[-_]\w{6}\.md$/, '').replace(/[-_]/g, ' ').replace(/\d{4}$/, '').trim(),
      skill: f.split('-')[0] || f.split('_')[0],
      path: path.join('workspace', 'reports', dir, f),
    }));
    reports.push(...files);
  }
  return reports;
}

function loadNudgeState() {
  return readJson(STATE_FILE) || { shown: {} };
}

function saveNudgeState(state) {
  fs.mkdirSync(path.dirname(STATE_FILE), { recursive: true });
  writeJson(STATE_FILE, state);
}

// ── Nudge scoring ─────────────────────────────────────────────────────────────

/**
 * Each nudge: { id, priority, title, reason, skill, args, category }
 * priority: 1 (highest) → 5 (lowest)
 * category: 'quality' | 'cadence' | 'workflow' | 'knowledge' | 'health'
 */
function generateNudges(ctx) {
  const { profile, memory, focus, jobs, reports, state, analytics } = ctx;
  const nudges = [];

  const team     = profile.team || '';
  const role     = profile.role || '';
  const lastRuns = {};
  for (const r of reports) lastRuns[r.skill] = r.date;

  // ── 1. Overdue recurring reports ─────────────────────────────────────────
  const qualitySkill = 'team-vayu-quality-status';
  if (team === 'Vayu' && (!lastRuns[qualitySkill] || daysSince(lastRuns[qualitySkill]) >= 1)) {
    nudges.push({
      id: 'daily-quality',
      priority: 1,
      title: 'Quality status not checked today',
      reason: 'Your daily quality check hasn\'t run yet.',
      skill: qualitySkill,
      args: '',
      category: 'quality',
    });
  }

  // ── 2. Standup prep on weekday mornings ───────────────────────────────────
  const hour = new Date().getHours();
  const dow  = new Date().getDay(); // 0=Sun, 6=Sat
  const isWeekday = dow >= 1 && dow <= 5;
  if (isWeekday && hour >= 7 && hour <= 10 && (!lastRuns['standup-prep'] || daysSince(lastRuns['standup-prep']) >= 1)) {
    nudges.push({
      id: 'standup-prep',
      priority: 2,
      title: 'Standup prep not done today',
      reason: `It's ${hour < 10 ? 'early' : ''} ${['','Monday','Tuesday','Wednesday','Thursday','Friday'][dow]} morning — prep is quick.`,
      skill: 'standup-prep',
      args: '',
      category: 'cadence',
    });
  }

  // ── 3. End-of-day on weekday evenings ────────────────────────────────────
  if (isWeekday && hour >= 16 && hour <= 19 && (!lastRuns['end-of-day'] || daysSince(lastRuns['end-of-day']) >= 1)) {
    nudges.push({
      id: 'end-of-day',
      priority: 3,
      title: 'End-of-day summary not done',
      reason: 'Good time to log what you covered and plan tomorrow.',
      skill: 'end-of-day',
      args: '',
      category: 'cadence',
    });
  }

  // ── 4. Weekly summary on Fridays ─────────────────────────────────────────
  if (dow === 5 && hour >= 14 && (!lastRuns['end-of-week'] || daysSince(lastRuns['end-of-week']) >= 5)) {
    nudges.push({
      id: 'end-of-week',
      priority: 2,
      title: 'Weekly summary not done',
      reason: 'It\'s Friday afternoon — wrap up the week.',
      skill: 'end-of-week',
      args: '',
      category: 'cadence',
    });
  }

  // ── 5. Stale focus — no report in 3+ days ────────────────────────────────
  const focusApp = focus.app || focus.order_type || '';
  if (focusApp && reports.length > 0) {
    const lastFocusReport = reports.find(r => r.name.toLowerCase().includes(focusApp.toLowerCase()));
    if (!lastFocusReport || daysSince(lastFocusReport.date) >= 3) {
      nudges.push({
        id: 'stale-focus',
        priority: 3,
        title: `No ${focusApp} coverage check recently`,
        reason: `Focus is ${focusApp} but no related report in the last 3 days.`,
        skill: 'coverage-gap',
        args: `--app ${focusApp}`,
        category: 'quality',
      });
    }
  }

  // ── 6. Recurring cron jobs that are overdue ───────────────────────────────
  const now = Date.now();
  for (const job of jobs) {
    if (!job.enabled || job.state === 'paused') continue;
    if (!job.next_run_at) continue;
    const overdueMins = (now - new Date(job.next_run_at).getTime()) / 60000;
    if (overdueMins > 30) { // overdue by more than 30 min
      nudges.push({
        id: `overdue-cron-${job.id}`,
        priority: 2,
        title: `"${job.name}" is overdue`,
        reason: `Scheduled job hasn't run — ${Math.round(overdueMins)} mins late.`,
        skill: job.skill,
        args: job.prompt || '',
        category: 'workflow',
      });
    }
  }

  // ── 7. Memory-driven: Stable Facts mention a test system ─────────────────
  const stableFacts = memory['Stable Facts'] || [];
  const hasSystem = stableFacts.some(f => /system|url|host|port/i.test(f));
  if (hasSystem && !lastRuns['validate-test-data'] && reports.length === 0) {
    nudges.push({
      id: 'first-validation',
      priority: 4,
      title: 'Validate your test data against the SAP system',
      reason: 'You have SAP system details in memory but haven\'t run a validation yet.',
      skill: 'validate-test-data',
      args: '',
      category: 'knowledge',
    });
  }

  // ── 8. Recurring workflow from memory ────────────────────────────────────
  const workflows = memory['Recurring Workflows'] || [];
  for (const wf of workflows) {
    // Pattern: "Morning: /skill-name" or "Pre-release: /skill-name → ..."
    const m = wf.match(/^(\w[\w\s-]*?):\s+\/?([\w-]+)/i);
    if (!m) continue;
    const [, context, skill] = m;
    const ctx_lower = context.toLowerCase();
    const isRelevant = (ctx_lower.includes('morning') && isWeekday && hour >= 7 && hour <= 10)
                    || (ctx_lower.includes('pre-release') && isWeekday)
                    || (ctx_lower.includes('weekly') && dow === 1);
    if (isRelevant && !lastRuns[skill]) {
      nudges.push({
        id: `memory-wf-${skill}`,
        priority: 3,
        title: `Your "${context}" workflow: /${skill}`,
        reason: `Saved in your memory as a recurring workflow for this time.`,
        skill,
        args: '',
        category: 'workflow',
      });
    }
  }

  // ── Deduplicate and suppress recently shown ───────────────────────────────
  // Merge analytics-driven nudges (always high priority)
  const analyticsNudges = buildAnalyticsNudges(analytics);
  const allNudges = [...analyticsNudges, ...nudges];

  const shown = state.shown || {};
  const filtered = allNudges.filter(n => {
    const last = shown[n.id];
    if (!last) return true;
    // Analytics nudges use shorter cooldown (2h) since data can change quickly
    const cooldown = n._analytics ? 2 : NUDGE_COOLDOWN_HOURS;
    return hoursSince(last) >= cooldown;
  });

  // Sort by priority, take top 3
  filtered.sort((a, b) => a.priority - b.priority);
  return filtered.slice(0, 3);
}

// ── Output modes ──────────────────────────────────────────────────────────────

const args = process.argv.slice(2);

// ── Analytics integration ──────────────────────────────────────────────────────

/**
 * Load analytics snapshot if --analytics-json <path> was passed.
 * Returns { tests: {[testId]: {fail_count, run_count, last_run}}, ... } or null.
 */
function loadAnalyticsSnapshot() {
  const idx = args.indexOf('--analytics-json');
  if (idx === -1) return null;
  const file = args[idx + 1];
  if (!file) return null;
  return readJson(file);
}

/**
 * Build failure-aware nudges from analytics snapshot.
 * Adds high-priority nudges when tests have ≥3 failures with no recent defect.
 */
function buildAnalyticsNudges(analytics) {
  if (!analytics) return [];
  const nudges = [];
  const tests = analytics.tests || {};
  const highFail = [];

  for (const [testId, info] of Object.entries(tests)) {
    const failCount = info.fail_count || 0;
    const runCount  = info.run_count  || 1;
    const failRate  = failCount / runCount;
    if (failCount >= 3 || failRate >= 0.5) {
      highFail.push({ testId, failCount, failRate, lastFail: info.last_run });
    }
  }

  if (highFail.length > 0) {
    highFail.sort((a, b) => b.failCount - a.failCount);
    const top = highFail[0];
    nudges.push({
      id:       `analytics-fail-${top.testId}`,
      priority: 1,
      title:    `${top.testId} has failed ${top.failCount} times recently`,
      reason:   `Failure rate ${(top.failRate * 100).toFixed(0)}% — consider raising a defect or smoke testing.`,
      skill:    'raise-defect',
      args:     `--test-id ${top.testId}`,
      category: 'quality',
      _analytics: true,
    });
  }

  if (highFail.length >= 3) {
    nudges.push({
      id:       'analytics-smoke',
      priority: 2,
      title:    `${highFail.length} frequently-failing tests detected`,
      reason:   'Run adaptive smoke test to validate the most critical paths.',
      skill:    'smoke-test',
      args:     '--adaptive',
      category: 'quality',
      _analytics: true,
    });
  }

  return nudges;
}

function buildContext() {
  const analytics = loadAnalyticsSnapshot();
  return {
    profile:   loadProfile(),
    memory:    loadMemory(),
    focus:     loadFocus(),
    jobs:      loadCronJobs(),
    reports:   loadRecentReports(7),
    state:     loadNudgeState(),
    analytics,
  };
}

if (args.includes('--context')) {
  const ctx = buildContext();
  console.log(JSON.stringify({ ...ctx, state: undefined }, null, 2));
  process.exit(0);
}

// ── --dismiss <id> ────────────────────────────────────────────────────────────
const dismissIdx = args.indexOf('--dismiss');
if (dismissIdx !== -1) {
  const dismissId = args[dismissIdx + 1];
  if (dismissId) {
    const state = loadNudgeState();
    // Suppress for 24h
    const until = new Date(Date.now() + 24 * 3600 * 1000).toISOString();
    state.shown[dismissId] = until;
    saveNudgeState(state);
    console.log(JSON.stringify({ ok: true, dismissed: dismissId, until }));
  }
  process.exit(0);
}

// ── Intent filtering ──────────────────────────────────────────────────────────
// --intent <keyword> boosts nudges whose skill/title/category matches the keyword
const intentIdx = args.indexOf('--intent');
const intentKeyword = intentIdx !== -1 ? (args[intentIdx + 1] || '').toLowerCase() : '';

const ctx    = buildContext();
let nudges = generateNudges(ctx);

// Boost nudges that match intent to the top
if (intentKeyword) {
  const matches = nudges.filter(n =>
    (n.skill || '').toLowerCase().includes(intentKeyword) ||
    (n.title || '').toLowerCase().includes(intentKeyword) ||
    (n.category || '').toLowerCase().includes(intentKeyword) ||
    (n.reason || '').toLowerCase().includes(intentKeyword)
  );
  const rest = nudges.filter(n => !matches.includes(n));
  nudges = [...matches, ...rest].slice(0, 3);
}

if (args.includes('--json')) {
  console.log(JSON.stringify({ today: today(), nudges }, null, 2));
  process.exit(0);
}

if (args.includes('--session')) {
  if (nudges.length === 0) { process.exit(0); }
  const top = nudges[0];
  const msg = `[Nudge] ${top.title}${top.reason ? ' — ' + top.reason : ''} → /${top.skill}`;
  console.log(JSON.stringify({ systemMessage: msg }));
  // Record shown time
  const state = loadNudgeState();
  for (const n of nudges) state.shown[n.id] = new Date().toISOString();
  saveNudgeState(state);
  process.exit(0);
}

// Human-readable
if (nudges.length === 0) {
  console.log('\nNo nudges — you\'re on top of things.\n');
  process.exit(0);
}

console.log(`\nPersonalized Nudges — ${today()}\n`);
for (const [i, n] of nudges.entries()) {
  const icon = n.priority === 1 ? '🔴' : n.priority === 2 ? '⚠️ ' : '💡';
  console.log(`${icon}  ${n.title}`);
  if (n.reason) console.log(`    ${n.reason}`);
  console.log(`    → /${n.skill}${n.args ? ' ' + n.args : ''}`);
  if (i < nudges.length - 1) console.log('');
}
console.log('');

// Record shown
const state2 = loadNudgeState();
for (const n of nudges) state2.shown[n.id] = new Date().toISOString();
saveNudgeState(state2);
