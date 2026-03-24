#!/usr/bin/env node
/**
 * workspace-manager.js
 * Manages the workspace/ directory for the EAM Test Suite.
 *
 * Usage:
 *   node workspace-manager.js --list                  List all workspace areas with counts
 *   node workspace-manager.js --reports [date]        List reports (today if no date)
 *   node workspace-manager.js --reports --all         List all report dates with counts
 *   node workspace-manager.js --tests                 List generated test documents
 *   node workspace-manager.js --cron-output [id]      List cron job outputs (all or by job id)
 *   node workspace-manager.js --docs                  List workspace docs
 *   node workspace-manager.js --focus                 Show current focus (focus.local.json)
 *   node workspace-manager.js --clean-reports <days>  Remove report folders older than N days
 *   node workspace-manager.js --clean-cron <days>     Remove cron output older than N days
 *   node workspace-manager.js --stats                 Storage stats per area
 */

const fs   = require('fs');
const path = require('path');

const ROOT      = process.cwd();
const WORKSPACE = path.join(ROOT, 'workspace');

const AREAS = {
  reports:         path.join(WORKSPACE, 'reports'),
  'generated-tests': path.join(WORKSPACE, 'generated-tests'),
  'cron-output':   path.join(WORKSPACE, 'cron-output'),
  docs:            path.join(WORKSPACE, 'docs'),
  'bruno-collections': path.join(WORKSPACE, 'bruno-collections'),
  backups:         path.join(WORKSPACE, 'backups'),
};

function today() {
  return new Date().toISOString().slice(0, 10);
}

function fmtSize(bytes) {
  if (bytes < 1024) return `${bytes}B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)}KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)}MB`;
}

function dirSize(dir) {
  if (!fs.existsSync(dir)) return 0;
  let total = 0;
  for (const f of fs.readdirSync(dir, { withFileTypes: true })) {
    const fp = path.join(dir, f.name);
    if (f.isDirectory()) total += dirSize(fp);
    else { try { total += fs.statSync(fp).size; } catch {} }
  }
  return total;
}

function listDir(dir, ext) {
  if (!fs.existsSync(dir)) return [];
  return fs.readdirSync(dir)
    .filter(f => !ext || f.endsWith(ext))
    .map(f => {
      const fp = path.join(dir, f);
      const stat = fs.statSync(fp);
      return { name: f, path: fp, size: stat.size, mtime: stat.mtime };
    })
    .sort((a, b) => b.mtime - a.mtime);
}

function reportDates() {
  const dir = AREAS.reports;
  if (!fs.existsSync(dir)) return [];
  return fs.readdirSync(dir)
    .filter(d => /^\d{4}-\d{2}-\d{2}$/.test(d))
    .sort()
    .reverse();
}

// ── Commands ──────────────────────────────────────────────────────────────────

function cmdList() {
  console.log('Workspace areas:\n');
  for (const [name, dir] of Object.entries(AREAS)) {
    if (!fs.existsSync(dir)) {
      console.log(`  ${name.padEnd(20)}  (empty)`);
      continue;
    }
    const entries = fs.readdirSync(dir);
    const size = dirSize(dir);
    if (name === 'reports') {
      const dates = reportDates();
      const todayCount = (() => {
        const d = path.join(dir, today());
        return fs.existsSync(d) ? fs.readdirSync(d).filter(f => f.endsWith('.md')).length : 0;
      })();
      console.log(`  ${name.padEnd(20)}  ${dates.length} date folders · ${todayCount} today · ${fmtSize(size)}`);
    } else if (name === 'cron-output') {
      const jobs = entries.filter(e => fs.statSync(path.join(dir, e)).isDirectory());
      console.log(`  ${name.padEnd(20)}  ${jobs.length} job folders · ${fmtSize(size)}`);
    } else {
      console.log(`  ${name.padEnd(20)}  ${entries.length} items · ${fmtSize(size)}`);
    }
  }

  const focusFile = path.join(WORKSPACE, 'focus.local.json');
  if (fs.existsSync(focusFile)) {
    try {
      const f = JSON.parse(fs.readFileSync(focusFile, 'utf8'));
      console.log(`\nFocus: ${f.delivery || f.focus || '(set)'}`);
    } catch {}
  }

  console.log('\nCommands: --reports · --tests · --cron-output · --docs · --stats · --clean-reports <days>');
}

function cmdReports(date, all) {
  const dir = AREAS.reports;
  if (all) {
    const dates = reportDates();
    if (!dates.length) { console.log('No reports yet.'); return; }
    console.log('Report history:\n');
    for (const d of dates) {
      const files = listDir(path.join(dir, d), '.md');
      const mark = d === today() ? ' ← today' : '';
      console.log(`  ${d}${mark}  (${files.length} reports)`);
      for (const f of files.slice(0, 5)) {
        console.log(`    • ${f.name}  ${fmtSize(f.size)}`);
      }
      if (files.length > 5) console.log(`    … and ${files.length - 5} more`);
    }
    return;
  }

  const target = date || today();
  const targetDir = path.join(dir, target);
  const files = listDir(targetDir, '.md');
  console.log(`Reports for ${target}:\n`);
  if (!files.length) {
    console.log('  (none)');
    const recent = reportDates().filter(d => d !== target).slice(0, 3);
    if (recent.length) console.log(`\nRecent: ${recent.join(', ')}  →  --reports --all`);
    return;
  }
  for (const f of files) {
    console.log(`  workspace/reports/${target}/${f.name}  (${fmtSize(f.size)})`);
  }
  console.log(`\n${files.length} report(s) · ${fmtSize(files.reduce((s, f) => s + f.size, 0))} total`);
}

function cmdTests() {
  const dir = AREAS['generated-tests'];
  const files = listDir(dir);
  console.log(`Generated tests:\n`);
  if (!files.length) { console.log('  (none yet)'); return; }
  for (const f of files) {
    const rel = `workspace/generated-tests/${f.name}`;
    console.log(`  ${rel}  (${fmtSize(f.size)})  ${f.mtime.toISOString().slice(0, 10)}`);
  }
  console.log(`\n${files.length} test document(s)`);
}

function cmdCronOutput(jobId) {
  const dir = AREAS['cron-output'];
  if (!fs.existsSync(dir)) { console.log('No cron output yet.'); return; }

  if (jobId) {
    const jobDir = path.join(dir, jobId);
    const files = listDir(jobDir, '.md');
    console.log(`Cron output for ${jobId}:\n`);
    if (!files.length) { console.log('  (none)'); return; }
    for (const f of files.slice(0, 10)) {
      console.log(`  ${f.name}  (${fmtSize(f.size)})  ${f.mtime.toISOString().slice(0, 16).replace('T', ' ')}`);
    }
    if (files.length > 10) console.log(`  … and ${files.length - 10} more`);
    return;
  }

  const jobs = fs.readdirSync(dir).filter(e => fs.statSync(path.join(dir, e)).isDirectory());
  console.log('Cron output folders:\n');
  if (!jobs.length) { console.log('  (none yet)'); return; }
  for (const j of jobs) {
    const files = listDir(path.join(dir, j), '.md');
    const last = files[0];
    console.log(`  ${j.padEnd(20)}  ${files.length} run(s)${last ? '  last: ' + last.mtime.toISOString().slice(0, 10) : ''}`);
  }
}

function cmdDocs() {
  const dir = AREAS.docs;
  const files = listDir(dir);
  console.log('Workspace docs:\n');
  if (!files.length) { console.log('  (none)'); return; }
  for (const f of files) {
    console.log(`  workspace/docs/${f.name}  (${fmtSize(f.size)})`);
  }
}

function cmdFocus() {
  const focusFile = path.join(WORKSPACE, 'focus.local.json');
  if (!fs.existsSync(focusFile)) { console.log('No focus set. Use /focus-mode to set one.'); return; }
  try {
    const f = JSON.parse(fs.readFileSync(focusFile, 'utf8'));
    console.log('Current focus:\n');
    for (const [k, v] of Object.entries(f)) {
      if (v) console.log(`  ${k.padEnd(16)}  ${v}`);
    }
  } catch {
    console.log('Could not read focus.local.json');
  }
}

function cmdClean(area, days) {
  const d = parseInt(days, 10);
  if (!d || d < 1) { console.log('Usage: --clean-reports <days>  (e.g. 30)'); process.exit(1); }
  const cutoff = new Date(Date.now() - d * 86400000);
  const dir = area === 'reports' ? AREAS.reports : AREAS['cron-output'];
  if (!fs.existsSync(dir)) { console.log(`Nothing to clean in ${area}.`); return; }

  const entries = fs.readdirSync(dir).filter(e => {
    const ep = path.join(dir, e);
    return fs.statSync(ep).isDirectory();
  });

  let removed = 0;
  for (const e of entries) {
    const ep = path.join(dir, e);
    const mtime = fs.statSync(ep).mtime;
    if (mtime < cutoff) {
      fs.rmSync(ep, { recursive: true, force: true });
      console.log(`  Removed: ${e}`);
      removed++;
    }
  }
  console.log(`\nCleaned ${removed} folder(s) older than ${d} days from ${area}.`);
  if (removed === 0) console.log(`(Nothing was older than ${d} days)`);
}

function cmdStats() {
  console.log('Workspace storage:\n');
  let grand = 0;
  for (const [name, dir] of Object.entries(AREAS)) {
    const size = dirSize(dir);
    grand += size;
    console.log(`  ${name.padEnd(20)}  ${fmtSize(size)}`);
  }
  console.log(`${'─'.repeat(38)}`);
  console.log(`  ${'total'.padEnd(20)}  ${fmtSize(grand)}`);
}

// ── Entry point ───────────────────────────────────────────────────────────────

const [,, cmd, ...args] = process.argv;

switch (cmd) {
  case '--list':            cmdList(); break;
  case '--reports': {
    const all  = args.includes('--all');
    const date = args.find(a => /^\d{4}-\d{2}-\d{2}$/.test(a));
    cmdReports(date, all);
    break;
  }
  case '--tests':           cmdTests(); break;
  case '--cron-output':     cmdCronOutput(args[0]); break;
  case '--docs':            cmdDocs(); break;
  case '--focus':           cmdFocus(); break;
  case '--clean-reports':   cmdClean('reports', args[0]); break;
  case '--clean-cron':      cmdClean('cron-output', args[0]); break;
  case '--stats':           cmdStats(); break;
  default: {
    console.log([
      'workspace-manager.js — EAM Test Suite workspace utility',
      '',
      'Usage:',
      '  node workspace-manager.js --list                    Overview of all areas',
      '  node workspace-manager.js --reports [date]          Reports for a date (default: today)',
      '  node workspace-manager.js --reports --all           All report dates with file counts',
      '  node workspace-manager.js --tests                   Generated test documents',
      '  node workspace-manager.js --cron-output [job-id]    Cron job output files',
      '  node workspace-manager.js --docs                    Workspace docs',
      '  node workspace-manager.js --focus                   Current focus delivery',
      '  node workspace-manager.js --clean-reports <days>    Remove report folders older than N days',
      '  node workspace-manager.js --clean-cron <days>       Remove cron output older than N days',
      '  node workspace-manager.js --stats                   Storage stats per area',
    ].join('\n'));
  }
}
