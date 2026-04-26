#!/usr/bin/env node
/**
 * recap-manager.js
 * Saves and reads session recap snapshots.
 *
 * Usage:
 *   node recap-manager.js --save  "<summary>"  Save a one-line summary for next session
 *   node recap-manager.js --last                Print last session recap as JSON
 *   node recap-manager.js --list                List all saved recaps (last 10)
 */

const fs   = require('fs');
const path = require('path');

const ROOT       = process.cwd();
const RECAP_FILE = path.join(ROOT, '.claude', 'recaps.local.json');

function load() {
  if (!fs.existsSync(RECAP_FILE)) return [];
  try { return JSON.parse(fs.readFileSync(RECAP_FILE, 'utf8')); } catch { return []; }
}

function save(recaps) {
  fs.writeFileSync(RECAP_FILE, JSON.stringify(recaps, null, 2) + '\n', 'utf8');
}

const [,, cmd, ...args] = process.argv;

switch (cmd) {
  case '--save': {
    const recaps = load();
    const entry = {
      date:    new Date().toISOString().slice(0, 10),
      time:    new Date().toTimeString().slice(0, 5),
      saved_at: new Date().toISOString(),
      summary: args.join(' ').trim(),
      details: null,
    };
    recaps.unshift(entry);
    save(recaps.slice(0, 30)); // keep last 30
    console.log(JSON.stringify({ ok: true, entry }));
    break;
  }

  case '--save-full': {
    // --save-full "<summary>" -- full details follow on remaining args
    const summaryIdx = args.indexOf('--details');
    const summary = summaryIdx > -1 ? args.slice(0, summaryIdx).join(' ') : args.join(' ');
    const details = summaryIdx > -1 ? args.slice(summaryIdx + 1).join(' ') : null;
    const recaps = load();
    const entry = {
      date:     new Date().toISOString().slice(0, 10),
      time:     new Date().toTimeString().slice(0, 5),
      saved_at: new Date().toISOString(),
      summary:  summary.trim(),
      details:  details ? details.trim() : null,
    };
    recaps.unshift(entry);
    save(recaps.slice(0, 30));
    console.log(JSON.stringify({ ok: true, entry }));
    break;
  }

  case '--last': {
    const recaps = load();
    console.log(JSON.stringify(recaps[0] || null));
    break;
  }

  case '--list': {
    const recaps = load();
    console.log(JSON.stringify(recaps.slice(0, 10)));
    break;
  }

  default: {
    console.log('Usage: node recap-manager.js --save "<summary>" | --last | --list');
  }
}
