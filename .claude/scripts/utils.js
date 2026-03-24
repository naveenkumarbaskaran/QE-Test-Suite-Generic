#!/usr/bin/env node
/**
 * utils.js — shared Puppeteer utilities for documentation scraping
 */

'use strict';

const puppeteer = require('puppeteer');

const USER_AGENT = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36';
const NAV_OPTS = { waitUntil: 'networkidle2', timeout: 60000 };

const NOISE = /^(Home|SAP S\/4HANA|Asset Management|Version:|Provide feedback|Search Scope|More|Table of Contents|PDF|Favorite|Share|Was this page|Yes\s*$|No\s*$|Copyright|Disclaimer|Privacy Statement|Legal Disclosure|Trademark|Terms of Use|Cookie Preferences|Accessibility|Ask a Question|Find us on|Your choices|This site uses|Privacy Statement \|)/;

const CLEANUP = {
  BASIC:    'script, style, noscript',
  EXTENDED: 'script, style, noscript, nav, footer, header, .cookie-banner',
};

async function launchBrowser() {
  return puppeteer.launch({ headless: true });
}

const delay = (ms) => new Promise(r => setTimeout(r, ms));

// Opens a page, runs callback(page), closes page — handles cleanup automatically
async function withPage(browser, callback) {
  const page = await browser.newPage();
  await page.setUserAgent(USER_AGENT);
  try {
    return await callback(page);
  } finally {
    await page.close();
  }
}

function filterNoise(text) {
  return text
    .split('\n')
    .filter(l => l.trim() && !NOISE.test(l.trim()))
    .join('\n')
    .replace(/\n{3,}/g, '\n\n');
}

module.exports = { launchBrowser, delay, withPage, filterNoise, NAV_OPTS, CLEANUP };
