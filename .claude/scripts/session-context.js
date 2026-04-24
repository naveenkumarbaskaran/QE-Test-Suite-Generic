#!/usr/bin/env node
/**
 * session-context.js
 * Called by SessionStart hook. Emits a systemMessage JSON blob containing:
 * - User profile (name, team, topic)
 * - Due routines summary
 * - Today's date
 * - Last report path (if any)
 *
 * Claude reads this at session start and uses it to greet the user
 * when they say hello / good morning / hi.
 */

const fs   = require('fs');
const path = require('path');

const PROFILE_PATH  = path.join(process.cwd(), '.claude', 'user-profile.local.json');
const MEMORY_PATH   = path.join(process.cwd(), '.claude', 'user-memory.local.md');
const SNAPSHOT_FILE = path.join(process.cwd(), '.claude', 'scripts', '.skills-snapshot.json');
const RECAP_FILE    = path.join(process.cwd(), '.claude', 'recaps.local.json');
const REPORTS_DIR   = path.join(process.cwd(), 'workspace', 'reports');

function today() {
  return new Date().toISOString().slice(0, 10);
}

function currentWeekMonday() {
  const d   = new Date();
  const day = d.getDay();
  const diff = (day === 0 ? -6 : 1 - day);
  const mon = new Date(d);
  mon.setDate(d.getDate() + diff);
  return mon.toISOString().slice(0, 10);
}

function isDue(routine) {
  if (!routine.enabled) return false;
  const { schedule, last_run } = routine;
  switch (schedule) {
    case 'session': return true;
    case 'daily':   return last_run !== today();
    case 'weekly':  return !last_run || last_run < currentWeekMonday();
    case 'manual':  return false;
    default:        return false;
  }
}

function todaysReports() {
  const dir = path.join(REPORTS_DIR, today());
  if (!fs.existsSync(dir)) return [];
  return fs.readdirSync(dir)
    .filter(f => f.endsWith('.md'))
    .map(f => `workspace/reports/${today()}/${f}`);
}

function recentReportDates() {
  if (!fs.existsSync(REPORTS_DIR)) return [];
  return fs.readdirSync(REPORTS_DIR)
    .filter(d => /^\d{4}-\d{2}-\d{2}$/.test(d))
    .sort()
    .reverse()
    .slice(0, 5);
}

function memoryHash() {
  try {
    const stat = fs.statSync(MEMORY_PATH);
    return stat.mtimeMs;
  } catch { return null; }
}

function skillsIndexCount() {
  try {
    const snap = JSON.parse(fs.readFileSync(SNAPSHOT_FILE, 'utf8'));
    return snap.total || 0;
  } catch { return null; }
}

function lastRecap() {
  try {
    const recaps = JSON.parse(fs.readFileSync(RECAP_FILE, 'utf8'));
    return recaps[0] || null;
  } catch { return null; }
}

function main() {
  if (!fs.existsSync(PROFILE_PATH)) {
    // No profile — emit nothing (other hook handles this)
    process.exit(0);
  }

  let profile;
  try {
    profile = JSON.parse(fs.readFileSync(PROFILE_PATH, 'utf8'));
  } catch {
    process.exit(0);
  }

  const routines     = profile.routines || [];
  const dueRoutines  = routines.filter(r => r.enabled && isDue(r));
  const allEnabled   = routines.filter(r => r.enabled);
  const reports      = todaysReports();
  const recentDates  = recentReportDates();
  const mHash        = memoryHash();
  const skillsCount  = skillsIndexCount();
  const recap        = lastRecap();

  const ctx = {
    user: {
      name:       profile.name        || null,
      first_name: profile.first_name  || null,
      iNum:       profile.i_number    || null,
      team:       profile.team        || null,
      topic:      profile.topic       || null,
    },
    date:          today(),
    routines: {
      due:           dueRoutines.map(r => ({ id: r.id, label: r.label, skill: r.skill, args: r.args || '' })),
      total_enabled: allEnabled.length,
      total:         routines.length,
    },
    reports: {
      today:        reports,
      recent_dates: recentDates,
      reports_root: 'workspace/reports/',
    },
    memory_hash:    mHash,
    skills_index:   skillsCount ? `${skillsCount} skills loaded` : null,
    last_recap:     recap ? { summary: recap.summary, date: recap.date, time: recap.time } : null,
    learned_hints:  learnedHints(),
  };

  console.log('SESSION_CONTEXT:' + JSON.stringify(ctx));
}

/**
 * Load top learned patterns from struggle-monitor and return as concise hints.
 * These are injected into the session so the agent avoids known failure modes.
 */
function learnedHints() {
  const pFile = path.join(process.cwd(), '.claude', 'scripts', '.learned-patterns.json');
  try {
    const patterns = JSON.parse(fs.readFileSync(pFile, 'utf8'));
    const learned = patterns
      .filter(p => p.learned && p.fix_hint)
      .sort((a, b) => b.count - a.count)
      .slice(0, 5);
    if (!learned.length) return null;
    return learned.map(p => ({
      skill: p.skill || 'agent',
      hint:  p.fix_hint,
      count: p.count,
    }));
  } catch { return null; }
}

main();
