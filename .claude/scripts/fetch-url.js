#!/usr/bin/env node
/**
 * fetch-url.js — fetch a JavaScript-rendered page and print its text content.
 * Usage: node fetch-url.js <url>
 */

'use strict';

const { launchBrowser, delay, withPage, NAV_OPTS } = require('./utils');

const url = process.argv[2];
if (!url) { console.error('Usage: node fetch-url.js <url>'); process.exit(1); }

(async () => {
  const browser = await launchBrowser();
  const text = await withPage(browser, async (page) => {
    await page.goto(url, NAV_OPTS);
    await delay(2000);
    return page.evaluate(() => {
      document.querySelectorAll('script, style, noscript').forEach(el => el.remove());
      return document.body.innerText;
    });
  });
  console.log(text);
  await browser.close();
})();
