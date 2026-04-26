#!/usr/bin/env node
/**
 * cron-manager.js
 * Persistent cron job engine for the EAM Test Suite.
 * Borrowed patterns from Hermes Agent (NousResearch/hermes-agent).
 *
 * Usage:
 *   node cron-manager.js --tick           Called by SessionStart hook
 *   node cron-manager.js --list           Print all jobs as JSON
 *   node cron-manager.js --due            Print due jobs as JSON (for Claude)
 *   node cron-manager.js --create <json>  Create a job from JSON string
 *   node cron-manager.js --advance <id>   Advance next_run_at after execution
 *   node cron-manager.js --mark <id> <ok|err> [msg]  Mark job run result
 *   node cron-manager.js --pause <id>
 *   node cron-manager.js --resume <id>
 *   node cron-manager.js --delete <id>
 *   node cron-manager.js --output <id>    List output files for a job
 */

const fs   = require('fs');
const path = require('path');

const ROOT       = process.cwd();
const CRON_DIR   = path.join(ROOT, '.claude', 'scripts', 'cron');
const JOBS_FILE  = path.join(CRON_DIR, 'jobs.json');
const LOCK_FILE  = path.join(CRON_DIR, '.tick.lock');
const OUTPUT_DIR = path.join(ROOT, 'workspace', 'cron-output');

// ── Schedule parsing ────────────────────────────────────────────────────────

const DURATION_RE = /^(\d+(?:\.\d+)?)\s*(m|min|mins|minutes?|h|hr|hrs|hours?|d|days?)$/i;

function parseDuration(s) {
  const m = DURATION_RE.exec(s.trim());
  if (!m) throw new Error(`Cannot parse duration: ${s}`);
  const n = parseFloat(m[1]);
  const unit = m[2][0].toLowerCase();
  if (unit === 'm') return Math.round(n);
  if (unit === 'h') return Math.round(n * 60);
  if (unit === 'd') return Math.round(n * 60 * 24);
  throw new Error(`Unknown unit: ${m[2]}`);
}

function isCronExpr(s) {
  const parts = s.trim().split(/\s+/);
  return parts.length >= 5 && parts.slice(0, 5).every(p => /^[\d*\-,/]+$/.test(p));
}

/**
 * Parse schedule string into a structured schedule object.
 * Supports:
 *   "30m" / "2h" / "1d"           → one-shot in N minutes from now
 *   "every 30m" / "every 2h"      → recurring interval
 *   "0 9 * * 1-5"                 → cron expression (5-field)
 *   "2026-04-20T09:00"            → one-shot at ISO timestamp
 *   "daily"                       → alias for "0 9 * * *"
 *   "weekly"                      → alias for "0 9 * * 1"
 *   "weekdays"                    → alias for "0 9 * * 1-5"
 */
function parseSchedule(s) {
  s = s.trim();
  const lower = s.toLowerCase();

  // Named aliases
  const aliases = {
    daily:    { kind: 'cron', expr: '0 9 * * *',   display: 'daily at 9am' },
    weekly:   { kind: 'cron', expr: '0 9 * * 1',   display: 'weekly Monday 9am' },
    weekdays: { kind: 'cron', expr: '0 9 * * 1-5', display: 'weekdays at 9am' },
  };
  if (aliases[lower]) return aliases[lower];

  // "every X" → recurring interval
  if (lower.startsWith('every ')) {
    const minutes = parseDuration(s.slice(6).trim());
    return { kind: 'interval', minutes, display: `every ${minutes}m` };
  }

  // Cron expression (5 fields)
  if (isCronExpr(s)) {
    return { kind: 'cron', expr: s, display: s };
  }

  // ISO timestamp → one-shot
  if (/^\d{4}-\d{2}-\d{2}/.test(s)) {
    const dt = new Date(s);
    if (isNaN(dt)) throw new Error(`Invalid timestamp: ${s}`);
    return { kind: 'once', run_at: dt.toISOString(), display: `once at ${s}` };
  }

  // Duration → one-shot from now
  const minutes = parseDuration(s);
  const run_at = new Date(Date.now() + minutes * 60000).toISOString();
  return { kind: 'once', run_at, display: `once in ${s}` };
}

// ── Next run computation ────────────────────────────────────────────────────

function computeNextRun(schedule, lastRunAt) {
  const now = new Date();

  if (schedule.kind === 'once') {
    // Fire once only — if already past, return null (one-shot completed)
    const t = new Date(schedule.run_at);
    return t > now ? schedule.run_at : null;
  }

  if (schedule.kind === 'interval') {
    const base = lastRunAt ? new Date(lastRunAt) : now;
    return new Date(base.getTime() + schedule.minutes * 60000).toISOString();
  }

  if (schedule.kind === 'cron') {
    // Simple cron: only support hourly/daily/weekly patterns without external deps.
    // For full cron support install croniter via Python or use the expr directly.
    return computeNextCron(schedule.expr, now);
  }

  return null;
}

/**
 * Minimal cron next-fire computation for common patterns.
 * Supports: "0 9 * * *" (daily), "0 9 * * 1-5" (weekdays), "0 9 * * 1" (weekly).
 * Falls back to +24h for unrecognised patterns.
 */
function computeNextCron(expr, from) {
  const parts = expr.trim().split(/\s+/);
  if (parts.length < 5) return new Date(from.getTime() + 86400000).toISOString();

  const [minStr, hourStr, , , dowStr] = parts;
  const minute = parseInt(minStr, 10);
  const hour   = parseInt(hourStr, 10);

  if (isNaN(minute) || isNaN(hour)) {
    return new Date(from.getTime() + 86400000).toISOString();
  }

  // Build allowed weekdays set
  let allowedDows = null;
  if (dowStr !== '*') {
    allowedDows = new Set();
    for (const part of dowStr.split(',')) {
      if (part.includes('-')) {
        const [a, b] = part.split('-').map(Number);
        for (let d = a; d <= b; d++) allowedDows.add(d);
      } else {
        allowedDows.add(parseInt(part, 10));
      }
    }
  }

  // Walk forward day by day until we find a valid slot
  const candidate = new Date(from);
  candidate.setSeconds(0, 0);
  candidate.setMinutes(minute);
  candidate.setHours(hour);
  if (candidate <= from) candidate.setDate(candidate.getDate() + 1);

  for (let i = 0; i < 400; i++) {
    const dow = candidate.getDay(); // 0=Sun
    if (!allowedDows || allowedDows.has(dow)) return candidate.toISOString();
    candidate.setDate(candidate.getDate() + 1);
  }

  return new Date(from.getTime() + 86400000).toISOString();
}

// ── Job ID generation ────────────────────────────────────────────────────────

function generateId(jobs) {
  const nums = jobs.map(j => {
    const m = /cron-(\d+)/.exec(j.id);
    return m ? parseInt(m[1], 10) : 0;
  });
  const next = nums.length ? Math.max(...nums) + 1 : 1;
  return `cron-${String(next).padStart(3, '0')}`;
}

// ── Persistence ──────────────────────────────────────────────────────────────

function loadJobs() {
  if (!fs.existsSync(JOBS_FILE)) return [];
  try {
    return JSON.parse(fs.readFileSync(JOBS_FILE, 'utf8')).jobs || [];
  } catch {
    return [];
  }
}

function saveJobs(jobs) {
  fs.mkdirSync(CRON_DIR, { recursive: true });
  fs.writeFileSync(JOBS_FILE, JSON.stringify({ jobs }, null, 2) + '\n', 'utf8');
}

// ── File lock (advisory) ─────────────────────────────────────────────────────

function acquireLock() {
  try {
    const fd = fs.openSync(LOCK_FILE, 'wx'); // exclusive create
    fs.writeSync(fd, String(process.pid));
    fs.closeSync(fd);
    return true;
  } catch {
    // Already locked — check if stale (>10 min)
    try {
      const stat = fs.statSync(LOCK_FILE);
      if (Date.now() - stat.mtimeMs > 600000) {
        fs.unlinkSync(LOCK_FILE);
        return acquireLock();
      }
    } catch { /* ignore */ }
    return false;
  }
}

function releaseLock() {
  try { fs.unlinkSync(LOCK_FILE); } catch { /* ignore */ }
}

// ── Due jobs ─────────────────────────────────────────────────────────────────

function getDueJobs(jobs) {
  const now = Date.now();
  return jobs.filter(j => {
    if (!j.enabled) return false;
    if (j.state === 'paused' || j.state === 'completed') return false;
    if (!j.next_run_at) return false;
    return new Date(j.next_run_at).getTime() <= now;
  });
}

// ── CRUD ──────────────────────────────────────────────────────────────────────

function createJob({ name, prompt, schedule: scheduleStr, skill, model, deliver }) {
  const jobs = loadJobs();
  const id = generateId(jobs);
  const schedule = parseSchedule(scheduleStr);
  const now = new Date().toISOString();

  const job = {
    id,
    name: name || `Job ${id}`,
    prompt: prompt || '',
    skill: skill || null,
    model: model || null,
    schedule,
    deliver: deliver || 'local',
    enabled: true,
    state: 'scheduled',
    created_at: now,
    next_run_at: computeNextRun(schedule, null),
    last_run_at: null,
    last_status: null,
    last_error: null,
    run_count: 0,
  };

  jobs.push(job);
  saveJobs(jobs);
  return job;
}

function markJobRun(id, success, errorMsg) {
  const jobs = loadJobs();
  const idx = jobs.findIndex(j => j.id === id);
  if (idx === -1) return false;

  const job = jobs[idx];
  job.last_run_at = new Date().toISOString();
  job.last_status = success ? 'ok' : 'error';
  job.last_error  = errorMsg || null;
  job.run_count   = (job.run_count || 0) + 1;

  // One-shot jobs auto-complete after first run
  if (job.schedule.kind === 'once') {
    job.state = 'completed';
    job.enabled = false;
  }

  saveJobs(jobs);
  return true;
}

function advanceNextRun(id) {
  const jobs = loadJobs();
  const idx = jobs.findIndex(j => j.id === id);
  if (idx === -1) return false;

  const job = jobs[idx];
  if (job.schedule.kind !== 'once') {
    job.next_run_at = computeNextRun(job.schedule, job.last_run_at || new Date().toISOString());
  }
  saveJobs(jobs);
  return true;
}

function pauseJob(id) {
  const jobs = loadJobs();
  const idx = jobs.findIndex(j => j.id === id);
  if (idx === -1) return false;
  jobs[idx].state = 'paused';
  jobs[idx].enabled = false;
  saveJobs(jobs);
  return true;
}

function resumeJob(id) {
  const jobs = loadJobs();
  const idx = jobs.findIndex(j => j.id === id);
  if (idx === -1) return false;
  jobs[idx].state = 'scheduled';
  jobs[idx].enabled = true;
  if (!jobs[idx].next_run_at) {
    jobs[idx].next_run_at = computeNextRun(jobs[idx].schedule, jobs[idx].last_run_at);
  }
  saveJobs(jobs);
  return true;
}

function deleteJob(id) {
  const jobs = loadJobs();
  const newJobs = jobs.filter(j => j.id !== id);
  if (newJobs.length === jobs.length) return false;
  saveJobs(newJobs);
  return true;
}

// ── Output storage ────────────────────────────────────────────────────────────

function saveJobOutput(id, name, schedule, prompt, output) {
  const jobDir = path.join(OUTPUT_DIR, id);
  fs.mkdirSync(jobDir, { recursive: true });

  const ts  = new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19);
  const file = path.join(jobDir, `${ts}.md`);

  const content = [
    `# Cron Job: ${name}`,
    `**ID:** ${id} | **Ran:** ${new Date().toISOString()} | **Schedule:** ${schedule.display || schedule.kind}`,
    '',
    '## Task',
    prompt,
    '',
    '## Result',
    output,
  ].join('\n');

  fs.writeFileSync(file, content, 'utf8');
  return path.relative(ROOT, file);
}

function listOutputs(id) {
  const jobDir = path.join(OUTPUT_DIR, id);
  if (!fs.existsSync(jobDir)) return [];
  return fs.readdirSync(jobDir)
    .filter(f => f.endsWith('.md'))
    .sort()
    .reverse()
    .slice(0, 10)
    .map(f => path.join('workspace', 'cron-output', id, f));
}

// ── CLI ───────────────────────────────────────────────────────────────────────

const [,, cmd, ...args] = process.argv;

switch (cmd) {
  case '--list': {
    const jobs = loadJobs();
    console.log(JSON.stringify({ jobs }, null, 2));
    break;
  }

  case '--due': {
    const jobs = loadJobs();
    const due = getDueJobs(jobs);
    console.log(JSON.stringify({ due }, null, 2));
    break;
  }

  case '--tick': {
    // Called by SessionStart hook — output structured message for Claude
    if (!acquireLock()) {
      process.exit(0);
    }
    try {
      const jobs = loadJobs();
      const due = getDueJobs(jobs);

      if (due.length === 0) {
        process.exit(0);
      }

      // Pre-advance next_run_at before execution (at-most-once on crash)
      for (const job of due) {
        advanceNextRun(job.id);
      }

      const summary = {
        date: new Date().toISOString().slice(0, 10),
        due: due.map(j => ({
          id:       j.id,
          name:     j.name,
          skill:    j.skill,
          prompt:   j.prompt,
          schedule: j.schedule.display || j.schedule.kind,
          model:    j.model || null,
        })),
        total_jobs: jobs.filter(j => j.enabled).length,
      };

      console.log('CRON_DUE:' + JSON.stringify(summary));
    } finally {
      releaseLock();
    }
    break;
  }

  case '--create': {
    try {
      const spec = JSON.parse(args[0] || '{}');
      const job = createJob(spec);
      console.log(JSON.stringify({ ok: true, job }, null, 2));
    } catch (e) {
      console.error(JSON.stringify({ ok: false, error: e.message }));
      process.exit(1);
    }
    break;
  }

  case '--advance': {
    const ok = advanceNextRun(args[0]);
    console.log(JSON.stringify({ ok }));
    break;
  }

  case '--mark': {
    const [id, status, msg] = args;
    const ok = markJobRun(id, status === 'ok', msg);
    console.log(JSON.stringify({ ok }));
    break;
  }

  case '--pause': {
    const ok = pauseJob(args[0]);
    console.log(JSON.stringify({ ok }));
    break;
  }

  case '--resume': {
    const ok = resumeJob(args[0]);
    console.log(JSON.stringify({ ok }));
    break;
  }

  case '--delete': {
    const ok = deleteJob(args[0]);
    console.log(JSON.stringify({ ok }));
    break;
  }

  case '--output': {
    const files = listOutputs(args[0]);
    console.log(JSON.stringify({ files }));
    break;
  }

  case '--save-output': {
    // --save-output <id> <name> <schedule-display> <prompt> (output on stdin)
    const [id, name, schDisplay, ...promptParts] = args;
    const prompt = promptParts.join(' ');
    const output = fs.readFileSync('/dev/stdin', 'utf8');
    const file = saveJobOutput(id, name, { display: schDisplay }, prompt, output);
    console.log(JSON.stringify({ ok: true, file }));
    break;
  }

  case '--run-now': {
    // --run-now <id>
    // Spawns claude --print for the job's skill/prompt, saves output, marks run.
    // Emits streaming JSON lines: {type, text|file|error}
    // Used by the UI's api_routine_run endpoint.
    const jobId = args[0];
    if (!jobId) { console.error(JSON.stringify({ ok: false, error: 'job id required' })); process.exit(1); }

    const jobs = loadJobs();
    const job = jobs.find(j => j.id === jobId);
    if (!job) { console.error(JSON.stringify({ ok: false, error: `job ${jobId} not found` })); process.exit(1); }

    const { execSync } = require('child_process');
    const prompt = job.skill ? `/${job.skill}${job.prompt ? ' ' + job.prompt : ''}` : job.prompt;

    let output = '';
    let success = false;
    try {
      output = execSync(
        `claude --print --dangerously-skip-permissions ${JSON.stringify(prompt)}`,
        { cwd: ROOT, timeout: 300000, encoding: 'utf8', maxBuffer: 10 * 1024 * 1024 }
      );
      success = true;
    } catch (e) {
      output = e.stdout || e.message || 'Run failed';
      console.log(JSON.stringify({ type: 'error', message: output.slice(0, 200) }));
    }

    markJobRun(jobId, success, success ? null : output.slice(0, 200));

    if (success && output.trim()) {
      const file = saveJobOutput(jobId, job.name, job.schedule, prompt, output);
      console.log(JSON.stringify({ type: 'done', file, job_id: jobId }));
    } else if (success) {
      console.log(JSON.stringify({ type: 'done', job_id: jobId }));
    }

    process.exit(success ? 0 : 1);
    break;
  }

  case '--parse-schedule': {
    try {
      const result = parseSchedule(args.join(' '));
      console.log(JSON.stringify(result, null, 2));
    } catch (e) {
      console.error(JSON.stringify({ error: e.message }));
      process.exit(1);
    }
    break;
  }

  default: {
    console.log([
      'Usage: node cron-manager.js <command>',
      '',
      'Commands:',
      '  --tick                    Check for due jobs (called by SessionStart hook)',
      '  --list                    List all jobs as JSON',
      '  --due                     List only due jobs as JSON',
      '  --create <json>           Create a new job from JSON spec',
      '  --advance <id>            Advance next_run_at after job execution',
      '  --mark <id> <ok|err> [msg] Mark job as run (success or error)',
      '  --pause <id>              Pause a job',
      '  --resume <id>             Resume a paused job',
      '  --delete <id>             Delete a job permanently',
      '  --output <id>             List recent output files for a job',
      '  --parse-schedule <str>    Parse a schedule string and show result',
      '',
      'Schedule formats:',
      '  "30m"                     One-shot in 30 minutes',
      '  "2h" / "1d"               One-shot in N hours/days',
      '  "every 30m"               Recurring every 30 minutes',
      '  "0 9 * * 1-5"            Cron expression (weekdays at 9am)',
      '  "daily" / "weekly"        Named aliases',
      '  "2026-04-20T09:00"        One-shot at specific time',
    ].join('\n'));
    break;
  }
}
