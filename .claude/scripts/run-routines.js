#!/usr/bin/env node
/**
 * run-routines.js
 * SUPERSEDED — session-context.js now emits routine due-dates as part of SESSION_CONTEXT.
 * This file is kept for reference but is no longer called by any hook or skill.
 * Safe to delete once confirmed unused.
 * This script outputs a structured JSON summary that the hook surfaces to Claude.
 *
 * Usage:
 *   node .claude/scripts/run-routines.js
 *
 * Output (stdout): JSON summary of due routines for Claude to act on.
 * Exit 0 always — hook must not fail session start.
 */

const fs   = require('fs');
const path = require('path');

const PROFILE_PATH = path.join(process.cwd(), '.claude', 'user-profile.local.json');
const REPORTS_DIR  = path.join(process.cwd(), 'workspace', 'reports');

// ── helpers ────────────────────────────────────────────────────────────────

function today() {
  return new Date().toISOString().slice(0, 10); // YYYY-MM-DD
}

function currentWeekMonday() {
  const d = new Date();
  const day = d.getDay(); // 0=Sun, 1=Mon…
  const diff = (day === 0 ? -6 : 1 - day);
  const mon = new Date(d);
  mon.setDate(d.getDate() + diff);
  return mon.toISOString().slice(0, 10);
}

function isDue(routine) {
  const { schedule, last_run } = routine;
  if (!routine.enabled) return false;
  switch (schedule) {
    case 'session': return true;
    case 'daily':   return last_run !== today();
    case 'weekly':  return !last_run || last_run < currentWeekMonday();
    case 'manual':  return false;
    default:        return false;
  }
}

function reportPath(skill) {
  const dir = path.join(REPORTS_DIR, today());
  const hhmm = new Date().toTimeString().slice(0, 5).replace(':', '');
  return path.join(dir, `${skill}-${hhmm}.md`);
}

function lastReportForToday(skill) {
  const dir = path.join(REPORTS_DIR, today());
  if (!fs.existsSync(dir)) return null;
  const files = fs.readdirSync(dir).filter(f => f.startsWith(skill) && f.endsWith('.md'));
  if (files.length === 0) return null;
  files.sort();
  return path.join('workspace', 'reports', today(), files[files.length - 1]);
}

// ── main ───────────────────────────────────────────────────────────────────

function main() {
  // Profile missing → silent exit
  if (!fs.existsSync(PROFILE_PATH)) {
    process.exit(0);
  }

  let profile;
  try {
    profile = JSON.parse(fs.readFileSync(PROFILE_PATH, 'utf8'));
  } catch {
    process.exit(0);
  }

  const routines = profile.routines || [];
  if (routines.length === 0) process.exit(0);

  const due     = routines.filter(r => r.enabled && isDue(r));
  const skipped = routines.filter(r => r.enabled && !isDue(r));
  const disabled = routines.filter(r => !r.enabled);

  if (due.length === 0) process.exit(0);

  // Build the summary Claude will display
  const summary = {
    date: today(),
    user: profile.name || profile.i_number || 'unknown',
    due: due.map(r => ({
      id:       r.id,
      label:    r.label,
      skill:    r.skill,
      args:     r.args || '',
      schedule: r.schedule,
      last_run: r.last_run || null,
      report_path: reportPath(r.skill),
    })),
    skipped: skipped.map(r => ({
      id:       r.id,
      label:    r.label,
      schedule: r.schedule,
      last_run: r.last_run || null,
    })),
    disabled_count: disabled.length,
  };

  // Emit for Claude to consume
  console.log('ROUTINES_DUE:' + JSON.stringify(summary));
}

main();
