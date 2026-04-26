#!/usr/bin/env node
/**
 * batch-crawl.js — Crawl multiple Documentation Portal URLs and output structured JSON.
 *
 * Usage:
 *   node batch-crawl.js <url1> <url2> ...            # from CLI args
 *   node batch-crawl.js --file <urls.txt>            # one URL per line
 *   node batch-crawl.js --file <urls.txt> --delay 3  # seconds between fetches (default: 2)
 *   node batch-crawl.js --file <urls.txt> --out <results.json>
 *
 * Output JSON:
 * [
 *   {
 *     "url": "https://...",
 *     "title": "Page Title",
 *     "word_count": 1234,
 *     "key_topics": ["topic1", "topic2"],
 *     "apps_roles_mentioned": ["ORD-LIST", "ORDER_MANAGER"],
 *     "text_preview": "First 600 chars...",
 *     "full_text": "...",
 *     "error": null
 *   }
 * ]
 *
 * If --out is not specified, results are printed to stdout.
 * Progress is written to stderr so it doesn't pollute JSON output.
 */

'use strict';

const fs   = require('fs');
const path = require('path');
const { launchBrowser, delay, withPage, NAV_OPTS } = require('./utils');

// ── Arg parsing ───────────────────────────────────────────────────────────────

function parseArgs(argv) {
  const args = argv.slice(2);
  const opts = { urls: [], file: null, delayMs: 2000, out: null };
  for (let i = 0; i < args.length; i++) {
    if (args[i] === '--file' && args[i + 1]) { opts.file = args[++i]; }
    else if (args[i] === '--delay' && args[i + 1]) { opts.delayMs = parseFloat(args[++i]) * 1000; }
    else if (args[i] === '--out' && args[i + 1]) { opts.out = args[++i]; }
    else if (!args[i].startsWith('--')) { opts.urls.push(args[i]); }
  }
  if (opts.file) {
    const lines = fs.readFileSync(opts.file, 'utf8').split('\n')
      .map(l => l.trim()).filter(l => l && !l.startsWith('#'));
    opts.urls.push(...lines);
  }
  return opts;
}

// ── Text extraction ────────────────────────────────────────────────────────────

function extractStructured(rawText, url) {
  const lines = rawText.split('\n').map(l => l.trim()).filter(Boolean);
  const title = lines[0] || url;
  const wordCount = rawText.split(/\s+/).length;
  const textPreview = rawText.slice(0, 600);

  // Key topics: lines that look like headings (short, no punctuation at end)
  const keyTopics = lines
    .filter(l => l.length > 5 && l.length < 80 && !l.endsWith('.') && !l.startsWith('|'))
    .slice(1, 11);

  // Apps / roles / order types mentioned
  const appRolePattern = /\b(APP-\d{3}|STD|EXP|RET|ORDER_MANAGER|APPROVER|WAREHOUSE_OPS|[A-Z]{3,6}\d{0,4})\b/g;
  const mentions = [...new Set([...rawText.matchAll(appRolePattern)].map(m => m[1]))].slice(0, 30);

  return { url, title, word_count: wordCount, key_topics: keyTopics, apps_roles_mentioned: mentions, text_preview: textPreview, full_text: rawText, error: null };
}

// ── Page fetcher ──────────────────────────────────────────────────────────────

async function fetchPage(browser, url) {
  try {
    const text = await withPage(browser, async (page) => {
      await page.goto(url, NAV_OPTS);
      await delay(2000);
      return page.evaluate(() => {
        document.querySelectorAll('script, style, noscript, nav, footer, header, [aria-hidden="true"]')
          .forEach(el => el.remove());
        return (document.body || document.documentElement).innerText || '';
      });
    });
    return extractStructured(text.replace(/\s{3,}/g, '\n').trim(), url);
  } catch (err) {
    return { url, title: null, word_count: 0, key_topics: [], apps_roles_mentioned: [], text_preview: '', full_text: '', error: err.message };
  }
}

// ── Main ──────────────────────────────────────────────────────────────────────

(async () => {
  const opts = parseArgs(process.argv);

  if (opts.urls.length === 0) {
    process.stderr.write('Usage: node batch-crawl.js <url1> <url2> ...\n       node batch-crawl.js --file urls.txt [--delay 2] [--out results.json]\n');
    process.exit(1);
  }

  process.stderr.write(`Crawling ${opts.urls.length} URL(s) with ${opts.delayMs / 1000}s delay between requests...\n`);

  const browser = await launchBrowser();
  const results = [];

  for (let i = 0; i < opts.urls.length; i++) {
    const url = opts.urls[i];
    process.stderr.write(`[${i + 1}/${opts.urls.length}] ${url}\n`);
    const result = await fetchPage(browser, url);
    results.push(result);
    if (result.error) {
      process.stderr.write(`  ERROR: ${result.error}\n`);
    } else {
      process.stderr.write(`  OK: "${result.title}" (${result.word_count} words)\n`);
    }
    // Polite delay between requests (skip after last)
    if (i < opts.urls.length - 1) {
      await delay(opts.delayMs);
    }
  }

  await browser.close();

  const json = JSON.stringify(results, null, 2);
  if (opts.out) {
    fs.writeFileSync(opts.out, json, 'utf8');
    process.stderr.write(`\nSaved to: ${opts.out}\n`);
  } else {
    process.stdout.write(json + '\n');
  }

  const ok      = results.filter(r => !r.error).length;
  const failed  = results.filter(r =>  r.error).length;
  process.stderr.write(`\nDone: ${ok} succeeded, ${failed} failed.\n`);
})();
