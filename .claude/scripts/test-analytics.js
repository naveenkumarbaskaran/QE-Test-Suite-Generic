#!/usr/bin/env node
/**
 * test-analytics.js
 * Aggregates workspace/test-results/ JSON files into pass-rate trends,
 * per-test failure counts, and coverage-by-app breakdowns.
 *
 * Usage:
 *   node test-analytics.js                  — full report (last 30 days)
 *   node test-analytics.js --days 14        — restrict to last N days
 *   node test-analytics.js --test TC-ORD   — single test history
 *   node test-analytics.js --app ORD-LIST      — filter by app/order-type
 *   node test-analytics.js --failures       — only failing tests, ranked
 *   node test-analytics.js --json           — raw JSON output
 *   node test-analytics.js --summary        — one-line summary for session context
 */

const fs   = require('fs');
const path = require('path');

const ROOT        = process.cwd();
const RESULTS_DIR = path.join(ROOT, 'workspace', 'test-results');

function parseArgs() {
  const args = process.argv.slice(2);
  const get  = (flag, def) => {
    const i = args.indexOf(flag);
    return i !== -1 && args[i + 1] ? args[i + 1] : def;
  };
  return {
    days:     parseInt(get('--days', '30'), 10),
    test:     get('--test', null),
    app:      get('--app', null),
    failures: args.includes('--failures'),
    json:     args.includes('--json'),
    summary:  args.includes('--summary'),
  };
}

function cutoff(days) {
  const d = new Date();
  d.setDate(d.getDate() - days);
  return d.toISOString().slice(0, 10);
}

// ── Load all result files ─────────────────────────────────────────────────────

function loadResults(days) {
  if (!fs.existsSync(RESULTS_DIR)) return [];
  const since = cutoff(days);
  const results = [];

  for (const fname of fs.readdirSync(RESULTS_DIR)) {
    if (!fname.endsWith('.json')) continue;
    const fpath = path.join(RESULTS_DIR, fname);
    let data;
    try { data = JSON.parse(fs.readFileSync(fpath, 'utf8')); }
    catch { continue; }

    // Normalise: support both schema variants
    const run = {
      test_id:    data.test_id    || data.testId    || fname.split('-').slice(0, -2).join('-'),
      run_date:   data.run_date   || data.runDate   || data.date || fname.match(/(\d{8})/)?.[1] || 'unknown',
      i_number:   data.i_number   || data.iNumber   || data.runner || 'unknown',
      passed:     Number(data.passed  ?? data.pass   ?? 0),
      failed:     Number(data.failed  ?? data.fail   ?? 0),
      blocked:    Number(data.blocked ?? data.block  ?? 0),
      skipped:    Number(data.skipped ?? data.skip   ?? 0),
      total:      Number(data.total   ?? data.steps  ?? 0),
      app:        data.app        || data.appId     || null,
      order_type: data.order_type || data.orderType || null,
      steps:      Array.isArray(data.steps) ? data.steps : [],
      defects:    Array.isArray(data.defects) ? data.defects : [],
      notes:      data.notes || '',
      file:       fname,
    };

    // Compute total from steps if not stored
    if (!run.total && run.steps.length) {
      run.total  = run.steps.length;
      run.passed  = run.steps.filter(s => s.result === 'pass').length;
      run.failed  = run.steps.filter(s => s.result === 'fail').length;
      run.blocked = run.steps.filter(s => s.result === 'blocked').length;
      run.skipped = run.steps.filter(s => s.result === 'skip' || s.result === 'skipped').length;
    }

    if (run.run_date < since) continue;
    results.push(run);
  }

  return results.sort((a, b) => b.run_date.localeCompare(a.run_date));
}

// ── Aggregations ──────────────────────────────────────────────────────────────

function byTest(results) {
  const map = {};
  for (const r of results) {
    if (!map[r.test_id]) map[r.test_id] = { test_id: r.test_id, runs: [], app: r.app, order_type: r.order_type };
    map[r.test_id].runs.push(r);
  }
  return Object.values(map).map(t => {
    const total   = t.runs.reduce((s, r) => s + r.total, 0);
    const passed  = t.runs.reduce((s, r) => s + r.passed, 0);
    const failed  = t.runs.reduce((s, r) => s + r.failed, 0);
    const blocked = t.runs.reduce((s, r) => s + r.blocked, 0);
    const pass_rate = total ? Math.round((passed / total) * 100) : 0;
    const last_run  = t.runs[0]?.run_date || 'never';
    const last_status = failed > 0 ? 'FAIL' : blocked > 0 ? 'BLOCKED' : 'PASS';

    // Frequently failing steps across all runs
    const stepFails = {};
    for (const r of t.runs) {
      for (const s of r.steps) {
        if (s.result === 'fail') {
          const key = s.name || s.step || `step ${s.index || '?'}`;
          stepFails[key] = (stepFails[key] || 0) + 1;
        }
      }
    }
    const hot_steps = Object.entries(stepFails)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 3)
      .map(([name, count]) => ({ name, count }));

    return { ...t, total_runs: t.runs.length, total, passed, failed, blocked, pass_rate, last_run, last_status, hot_steps };
  }).sort((a, b) => a.pass_rate - b.pass_rate); // worst first
}

function byApp(results) {
  const map = {};
  for (const r of results) {
    const key = r.app || r.order_type || 'unknown';
    if (!map[key]) map[key] = { app: key, runs: 0, passed: 0, failed: 0, blocked: 0, total: 0, test_ids: new Set() };
    map[key].runs++;
    map[key].passed  += r.passed;
    map[key].failed  += r.failed;
    map[key].blocked += r.blocked;
    map[key].total   += r.total;
    map[key].test_ids.add(r.test_id);
  }
  return Object.values(map).map(a => ({
    ...a,
    test_ids: [...a.test_ids],
    test_count: a.test_ids.size,
    pass_rate: a.total ? Math.round((a.passed / a.total) * 100) : 0,
  })).sort((a, b) => a.pass_rate - b.pass_rate);
}

function trend(results, days) {
  // Daily pass rate over the window
  const byDate = {};
  for (const r of results) {
    const d = r.run_date.slice(0, 10);
    if (!byDate[d]) byDate[d] = { passed: 0, total: 0 };
    byDate[d].passed += r.passed;
    byDate[d].total  += r.total;
  }
  return Object.entries(byDate)
    .map(([date, v]) => ({ date, pass_rate: v.total ? Math.round((v.passed / v.total) * 100) : 0, total: v.total }))
    .sort((a, b) => a.date.localeCompare(b.date));
}

// ── Formatters ────────────────────────────────────────────────────────────────

function bar(pct, width = 20) {
  const filled = Math.round((pct / 100) * width);
  return '█'.repeat(filled) + '░'.repeat(width - filled);
}

function statusIcon(pct) {
  return pct >= 90 ? '✅' : pct >= 70 ? '⚠️ ' : '🔴';
}

function printFullReport(results, opts) {
  const tests    = byTest(results);
  const apps     = byApp(results);
  const trendData = trend(results, opts.days);

  const totalRuns    = results.length;
  const totalPassed  = results.reduce((s, r) => s + r.passed, 0);
  const totalSteps   = results.reduce((s, r) => s + r.total, 0);
  const overallRate  = totalSteps ? Math.round((totalPassed / totalSteps) * 100) : 0;
  const uniqueTests  = new Set(results.map(r => r.test_id)).size;
  const defectCount  = results.reduce((s, r) => s + r.defects.length, 0);

  console.log(`\nTest Analytics — last ${opts.days} days\n`);
  console.log(`Overall: ${statusIcon(overallRate)} ${overallRate}% pass rate  |  ${totalRuns} runs  |  ${uniqueTests} test cases  |  ${defectCount} defects logged\n`);

  // Trend sparkline
  if (trendData.length > 1) {
    const spark = trendData.map(d => d.pass_rate >= 90 ? '▲' : d.pass_rate >= 70 ? '─' : '▼').join('');
    const first = trendData[0].date.slice(5);
    const last  = trendData[trendData.length - 1].date.slice(5);
    console.log(`Trend (${first} → ${last}): ${spark}\n`);
  }

  // Per-test breakdown (worst first)
  if (tests.length) {
    console.log('Test Results:\n');
    console.log(`  ${'Test ID'.padEnd(20)} ${'Rate'.padStart(5)}  ${'Bar'.padEnd(22)} Runs  Last     Status`);
    console.log(`  ${'─'.repeat(20)} ${'─'.repeat(5)}  ${'─'.repeat(22)} ${'─'.repeat(4)}  ${'─'.repeat(8)} ─────`);
    for (const t of tests) {
      const rate = `${t.pass_rate}%`.padStart(4);
      console.log(`  ${t.test_id.padEnd(20)} ${rate}   ${bar(t.pass_rate)}  ${String(t.total_runs).padStart(3)}   ${t.last_run.slice(5)}  ${t.last_status}`);
      if (t.hot_steps.length) {
        for (const s of t.hot_steps) {
          console.log(`    ${' '.repeat(22)} ↳ "${s.name}" failed ${s.count}×`);
        }
      }
    }
    console.log('');
  }

  // By app / order type
  if (apps.length > 1) {
    console.log('By App / Order Type:\n');
    for (const a of apps) {
      console.log(`  ${statusIcon(a.pass_rate)} ${a.app.padEnd(12)} ${String(a.pass_rate).padStart(3)}%  ${bar(a.pass_rate, 15)}  ${a.test_count} test(s)`);
    }
    console.log('');
  }

  // Failing tests with hot steps
  const failing = tests.filter(t => t.last_status === 'FAIL' || t.last_status === 'BLOCKED');
  if (failing.length) {
    console.log(`🔴 Needs attention (${failing.length} test${failing.length > 1 ? 's' : ''}):\n`);
    for (const t of failing) {
      console.log(`  ${t.test_id}  ${t.pass_rate}% pass  (${t.failed} failed, ${t.blocked} blocked across ${t.total_runs} run${t.total_runs > 1 ? 's' : ''})`);
    }
    console.log('');
  }

  if (!results.length) {
    console.log('No test results found in workspace/test-results/');
    console.log('Run /log-result to start tracking test execution.');
  }
}

function printTestHistory(results, testId) {
  const runs = results.filter(r => r.test_id === testId);
  if (!runs.length) { console.log(`No results found for ${testId}`); return; }
  console.log(`\nHistory: ${testId}  (${runs.length} run${runs.length > 1 ? 's' : ''})\n`);
  for (const r of runs) {
    const rate = r.total ? Math.round((r.passed / r.total) * 100) : 0;
    console.log(`  ${r.run_date}  ${statusIcon(rate)} ${rate}%  (${r.passed}/${r.total} steps)  runner: ${r.i_number}`);
    for (const s of r.steps.filter(x => x.result === 'fail')) {
      console.log(`    ✗ ${s.name || s.step || 'unknown step'}`);
    }
    if (r.defects.length) console.log(`    Defects: ${r.defects.join(', ')}`);
  }
}

function printFailures(results) {
  const tests = byTest(results).filter(t => t.failed > 0 || t.blocked > 0);
  if (!tests.length) { console.log('No failures in this period. ✅'); return; }
  console.log(`\nFailing tests (${tests.length}, worst first):\n`);
  for (const t of tests) {
    console.log(`  🔴 ${t.test_id.padEnd(22)} ${t.pass_rate}%  (${t.failed}F ${t.blocked}B across ${t.total_runs} runs)`);
    for (const s of t.hot_steps) {
      console.log(`     ↳ "${s.name}" — failed ${s.count}×`);
    }
  }
}

// ── Entry ──────────────────────────────────────────────────────────────────────

const opts    = parseArgs();
const results = loadResults(opts.days);

if (opts.summary) {
  const total   = results.length;
  const passed  = results.reduce((s, r) => s + r.passed, 0);
  const steps   = results.reduce((s, r) => s + r.total, 0);
  const rate    = steps ? Math.round((passed / steps) * 100) : null;
  const failing = byTest(results).filter(t => t.last_status !== 'PASS').length;
  if (!total) { console.log('no test results'); }
  else { console.log(`${total} runs · ${rate}% pass · ${failing} failing`); }
  process.exit(0);
}

if (opts.json) {
  console.log(JSON.stringify({ results, by_test: byTest(results), by_app: byApp(results), trend: trend(results, opts.days) }, null, 2));
  process.exit(0);
}

if (opts.test) {
  printTestHistory(results, opts.test);
} else if (opts.failures) {
  printFailures(results);
} else {
  const filtered = opts.app ? results.filter(r => (r.app || r.order_type || '').toLowerCase().includes(opts.app.toLowerCase())) : results;
  printFullReport(filtered, opts);
}
