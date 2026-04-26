#!/usr/bin/env node
/**
 * sap-toc.js — extract the Table of Contents from a Documentation Portal page
 *              and optionally fetch content for each TOC entry.
 *
 * Usage:
 *   node sap-toc.js <url>                    — print TOC
 *   node sap-toc.js <url> --content          — fetch each TOC page
 *   node sap-toc.js <url> --search <keyword> — search across TOC pages
 */

'use strict';

const { launchBrowser, withPage, NAV_OPTS } = require('./utils');

const url  = process.argv[2];
const mode = process.argv[3]; // '--content' | '--search' | undefined
const keyword = process.argv[4];

if (!url) { console.error('Usage: node sap-toc.js <url> [--content] [--search <keyword>]'); process.exit(1); }

async function getPageContent(browser, pageUrl, includeDebug = false) {
  return withPage(browser, async (page) => {
    await page.goto(pageUrl, NAV_OPTS);
    await page.waitForFunction(
      () => !document.body.innerText.includes('Loading Table of Contents') && document.querySelectorAll('a[href]').length > 5,
      { timeout: 15000 }
    ).catch(() => {});

    return page.evaluate((includeDebug) => {
      document.querySelectorAll('script, style, noscript').forEach(el => el.remove());

      const title =
        document.querySelector('h1.title')?.innerText?.trim() ||
        document.querySelector('h1')?.innerText?.trim() ||
        document.title.replace('Documentation Portal | ', '').trim();

      const article =
        document.querySelector('.help-content') ||
        document.querySelector('[class*="helpContent"]') ||
        document.querySelector('[class*="docContent"]') ||
        document.querySelector('article') ||
        document.querySelector('main') ||
        document.body;

      const content = article?.innerText?.replace(/\n{3,}/g, '\n\n').trim() || '';

      const seen = new Set();
      const toc = [];
      document.querySelectorAll('a[href]').forEach(a => {
        const href = a.href || '';
        const text = a.innerText?.trim();
        const key  = href.split('?')[0];
          seen.add(key);
          toc.push({ text, url: href });
        }
      });

      const debug = includeDebug ? {
        allAnchors: Array.from(document.querySelectorAll('a')).slice(0, 5).map(a => ({ class: a.className, id: a.id, href: a.href, text: a.innerText?.trim()?.substring(0, 50) })),
        bodySnippet: document.body.innerText.substring(0, 500),
      } : {};

      return { title, content, toc, debug };
    }, includeDebug);
  });
}

function extractSnippet(content, kw) {
  const idx = content.toLowerCase().indexOf(kw.toLowerCase());
  if (idx === -1) return '';
  return '...' + content.substring(Math.max(0, idx - 150), Math.min(content.length, idx + 300)) + '...';
}

(async () => {
  const browser = await launchBrowser();
  process.stderr.write(`Fetching: ${url}\n`);
  const root = await getPageContent(browser, url, mode !== '--search' && mode !== '--content');

  if (mode === '--search' && keyword) {
    const results = [];
    if (root.content.toLowerCase().includes(keyword.toLowerCase()))
      results.push({ url, title: root.title, snippet: extractSnippet(root.content, keyword) });
    for (const entry of root.toc) {
      process.stderr.write(`  Searching: ${entry.text}\n`);
      const child = await getPageContent(browser, entry.url);
      if (child.content.toLowerCase().includes(keyword.toLowerCase()))
        results.push({ url: entry.url, title: child.title, snippet: extractSnippet(child.content, keyword) });
    }
    console.log(`\n=== Search results for "${keyword}" ===\n`);
    results.length === 0
      ? console.log('No results found.')
      : results.forEach(r => console.log(`\n[${r.title}]\n${r.url}\n${r.snippet}\n${'─'.repeat(60)}`));

  } else if (mode === '--content') {
    console.log(`\n${'='.repeat(60)}\nTITLE: ${root.title}\nURL:   ${url}\n${'='.repeat(60)}\n`);
    console.log(root.content);
    console.log(`\n\n=== TABLE OF CONTENTS (${root.toc.length} entries) ===\n`);
    for (const entry of root.toc) {
      process.stderr.write(`  Fetching: ${entry.text}\n`);
      const child = await getPageContent(browser, entry.url);
      console.log(`\n--- ${child.title} ---\nURL: ${entry.url}`);
      console.log(child.content.substring(0, 2000));
      if (child.content.length > 2000) console.log('...[truncated]');
    }

  } else {
    console.log(`\nTITLE: ${root.title}\nURL:   ${url}`);
    console.log(`\n=== TABLE OF CONTENTS (${root.toc.length} entries) ===\n`);
    root.toc.forEach((entry, i) => console.log(`${String(i + 1).padStart(3)}. ${entry.text}\n     ${entry.url}`));
    console.log(`\nTotal: ${root.toc.length} entries`);
    if (root.debug && Object.keys(root.debug).length) {
      process.stderr.write('\n[DEBUG] body snippet:\n' + root.debug.bodySnippet + '\n');
      process.stderr.write('\n[DEBUG] sample anchors: ' + JSON.stringify(root.debug.allAnchors, null, 2) + '\n');
    }
  }

  await browser.close();
})();
