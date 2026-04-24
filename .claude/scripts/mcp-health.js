#!/usr/bin/env node
/**
 * mcp-health.js
 * Checks auth state for all MCP servers at session start.
 * Emits structured status JSON — Claude reads this and warns the user
 * when tokens are expired or cookies are stale before they hit a skill.
 *
 * Auth architecture:
 *   auth-mcp  → writes cookies to SESSION_COOKIE_DIR (default: auth-mcp/tmp/)
 *                   File format: { cookies: [...], timestamp: ms, domain: string }
 *   project-mcp, delivery-mcp, wiki-mcp, analytics-mcp → same SESSION_COOKIE_DIR
 *   teams-mcp   → SESSION_COOKIE_DIR for cookies + sap_tokens.json for Graph token
 *   sharepoint-mcp → separate SESSION_COOKIES_PATH (different SSO domain)
 *   jira-mcp      → HTTP MCP, Jira SSO (no local token file)
 *   github        → HTTP MCP with bearer token in .mcp.json headers
 *   abap-mcp  → SAP system basic/session auth (no local file to check)
 *   figma         → OAuth flow via mcp__figma__authenticate
 *
 * Usage:
 *   node mcp-health.js                       — human-readable summary
 *   node mcp-health.js --json                — raw JSON report
 *   node mcp-health.js --session-message     — {systemMessage} for SessionStart hook (silent if ok)
 *   node mcp-health.js --check <id>          — spot-check one server (exit 0/1/2)
 *   node mcp-health.js --ready <id>          — readiness JSON for skills (exit 0/1/2)
 *   node mcp-health.js --ready-all <a,b,c>   — batch readiness check
 *   node mcp-health.js --token-ttl           — print token expiry times
 *   node mcp-health.js --history             — show last 5 auth state snapshots
 *   node mcp-health.js --suppress <hours>    — suppress session warnings for N hours
 */

const fs   = require('fs');
const path = require('path');

const ROOT        = process.cwd();
const MCP_CONFIG  = path.join(ROOT, '.mcp.json');
const HEALTH_DIR  = path.join(ROOT, '.claude', 'scripts', 'cron');
const HISTORY_FILE = path.join(HEALTH_DIR, '.mcp-health-history.json');
const SUPPRESS_FILE = path.join(HEALTH_DIR, '.mcp-warn-suppress.json');

const WARN_MINUTES  = 15;   // warn when token expires within N minutes
const STALE_MINUTES = 90;   // cookies not refreshed in > N minutes = stale warning
const HISTORY_MAX   = 20;   // keep last N snapshots
const SESSION_WARN_DEDUP_MINS = 240; // suppress repeated same-warning for 4h

function now()    { return Math.floor(Date.now() / 1000); }
function nowMs()  { return Date.now(); }
function minsLeft(unixSec) { return Math.round((unixSec - now()) / 60); }

// ── MCP config ─────────────────────────────────────────────────────────────────

function readMcpConfig() {
  try { return JSON.parse(fs.readFileSync(MCP_CONFIG, 'utf8')); }
  catch { return null; }
}

function getAuthCookieDir(config) {
  if (!config) return null;
  const servers = config.mcpServers || {};
  // Primary: derive from auth-mcp binary path
  const authMcp = servers['auth-mcp'];
  if (authMcp && authMcp.args) {
    const binArg = authMcp.args.find(a => a.includes('auth-mcp') && a.endsWith('.js'));
    if (binArg) return path.join(path.dirname(path.dirname(binArg)), 'tmp');
  }
  // Fallback: read from any server's SESSION_COOKIE_DIR env
  for (const srv of Object.values(servers)) {
    if (srv.env && srv.env.SESSION_COOKIE_DIR) return srv.env.SESSION_COOKIE_DIR;
  }
  return null;
}

function getSharepointCookiePath(config) {
  if (!config) return null;
  const sp = (config.mcpServers || {})['sharepoint-mcp'];
  return sp && sp.env && sp.env.SESSION_COOKIES_PATH ? sp.env.SESSION_COOKIES_PATH : null;
}

// ── Cookie file parser — handles both formats ─────────────────────────────────
// Format A (auth-mcp):   { cookies: [...], timestamp: epochMs, domain: string }
// Format B (sharepoint-mcp): bare array or { data: [...] }

function parseCookieFile(filePath) {
  if (!fs.existsSync(filePath)) return { found: false };
  let stat;
  try { stat = fs.statSync(filePath); } catch { return { found: true, error: 'stat failed' }; }
  let raw;
  try { raw = JSON.parse(fs.readFileSync(filePath, 'utf8')); }
  catch { return { found: true, error: 'invalid JSON', mtime: stat.mtime }; }

  let cookies, savedAtMs;
  if (Array.isArray(raw)) {
    cookies   = raw;
    savedAtMs = stat.mtimeMs;
  } else if (raw && Array.isArray(raw.cookies)) {
    cookies   = raw.cookies;
    savedAtMs = raw.timestamp || stat.mtimeMs; // timestamp is epochMs from auth-mcp
  } else if (raw && Array.isArray(raw.data)) {
    cookies   = raw.data;
    savedAtMs = raw.savedAt ? new Date(raw.savedAt).getTime() : stat.mtimeMs;
  } else {
    return { found: true, error: 'unrecognised format', mtime: stat.mtime };
  }

  return { found: true, cookies, savedAtMs, mtime: stat.mtime };
}

// ── Cookie health check ────────────────────────────────────────────────────────

function checkCookieFile(cookieDir) {
  if (!cookieDir) return { status: 'unknown', message: 'SESSION_COOKIE_DIR not found' };
  const result = parseCookieFile(path.join(cookieDir, 'session_cookies.json'));

  if (!result.found)  return { status: 'missing', message: 'session_cookies.json not found — run authenticate_mcp' };
  if (result.error)   return { status: 'corrupt', message: `session_cookies.json ${result.error}` };

  const { cookies, savedAtMs } = result;
  const ageMins = Math.round((nowMs() - savedAtMs) / 60000);

  if (!cookies.length) return { status: 'empty', message: 'Cookie file has no cookies — run authenticate_mcp' };

  const now_ = now();
  // Cookie expires field: auth-mcp stores Unix seconds (float)
  const expired = cookies.filter(c => c.expires && c.expires > 0 && c.expires < now_);
  const session  = cookies.filter(c => !c.expires || c.expires === -1);

  if (expired.length === cookies.length - session.length && session.length === 0) {
    return { status: 'expired', message: `All ${cookies.length} cookies expired`, age_mins: ageMins };
  }
  if (expired.length > 0) {
    return { status: 'partial', message: `${expired.length}/${cookies.length} cookies expired`, age_mins: ageMins };
  }
  if (ageMins > STALE_MINUTES) {
    return { status: 'stale', message: `${cookies.length} cookies — last refreshed ${ageMins}m ago`, age_mins: ageMins };
  }
  return { status: 'ok', message: `${cookies.length} cookies valid — refreshed ${ageMins}m ago`, count: cookies.length, age_mins: ageMins };
}

function checkSharepointCookies(cookiePath) {
  if (!cookiePath) return { status: 'missing', message: 'SESSION_COOKIES_PATH not set' };
  const result = parseCookieFile(cookiePath);

  if (!result.found)  return { status: 'missing', message: 'SharePoint cookie file not found — run sp_authenticate' };
  if (result.error)   return { status: 'corrupt', message: `SharePoint cookies: ${result.error}` };

  const { cookies, savedAtMs } = result;
  const ageMins = Math.round((nowMs() - savedAtMs) / 60000);

  if (!cookies.length) return { status: 'empty', message: 'SharePoint cookie file empty — run sp_authenticate' };

  const now_ = now();
  const expired = cookies.filter(c => c.expires && c.expires > 0 && c.expires < now_);
  if (expired.length > 0 && expired.length === cookies.filter(c => c.expires && c.expires > 0).length) {
    return { status: 'expired', message: `SharePoint cookies expired`, age_mins: ageMins };
  }
  if (ageMins > STALE_MINUTES) {
    return { status: 'stale', message: `${cookies.length} SharePoint cookies — refreshed ${ageMins}m ago`, age_mins: ageMins };
  }
  return { status: 'ok', message: `${cookies.length} SharePoint cookies valid — refreshed ${ageMins}m ago`, count: cookies.length, age_mins: ageMins };
}

// ── Token file check ───────────────────────────────────────────────────────────

function checkTokenFile(cookieDir) {
  if (!cookieDir) return { status: 'unknown', message: 'SESSION_COOKIE_DIR not found' };
  const tokenFile = path.join(cookieDir, 'sap_tokens.json');
  if (!fs.existsSync(tokenFile)) return { status: 'missing', message: 'sap_tokens.json not found — run authenticate_mcp' };

  let data;
  try { data = JSON.parse(fs.readFileSync(tokenFile, 'utf8')); }
  catch { return { status: 'corrupt', message: 'sap_tokens.json is not valid JSON' }; }

  const tokens = Array.isArray(data.tokens) ? data.tokens
               : Array.isArray(data)         ? data
               : [];
  if (!tokens.length) return { status: 'empty', message: 'No tokens in sap_tokens.json — re-authenticate' };

  const statuses = tokens.map(t => {
    const exp  = t.expiresAt || t.expires_at || t.expiry || 0;
    const aud  = t.audience  || t.aud        || 'unknown';
    const left = minsLeft(exp);
    let status = 'ok', message = `${aud} — ${left}m remaining`;
    if (exp === 0)           { status = 'unknown';  message = `${aud} — no expiry field`; }
    else if (left <= 0)      { status = 'expired';  message = `${aud} — expired ${Math.abs(left)}m ago`; }
    else if (left <= WARN_MINUTES) { status = 'expiring'; message = `${aud} — expires in ${left}m`; }
    return { audience: aud, status, message, expires_at: exp, mins_left: left };
  });

  const worst = statuses.find(s => s.status === 'expired')
             || statuses.find(s => s.status === 'expiring')
             || statuses.find(s => s.status === 'unknown')
             || statuses[0];

  return {
    status:  worst.status,
    message: worst.status === 'ok'
      ? `${statuses.length} token(s) valid — min ${Math.min(...statuses.map(s => s.mins_left))}m left`
      : worst.message,
    tokens: statuses,
  };
}

// ── Per-server checks ──────────────────────────────────────────────────────────

function checkHttpBearer(serverName, config) {
  const srv = (config.mcpServers || {})[serverName];
  if (!srv) return { status: 'not_configured', message: `${serverName} not in .mcp.json` };
  if (srv.type !== 'http') return { status: 'skip', message: 'Not an HTTP MCP' };
  // jira-mcp uses Jira SSO — no local token, always assume reachable
  if (serverName === 'jira-mcp' && !Object.keys(srv.headers || {}).length) {
    return { status: 'ok', message: 'HTTP MCP — Jira SSO (no local token)' };
  }
  const auth = (srv.headers || {}).Authorization || (srv.headers || {})['X-Figma-Token'] || '';
  if (!auth) return { status: 'warn', message: 'No auth header — requests may fail' };
  if (auth.length > 20) return { status: 'ok', message: 'Auth header present (not validated)' };
  return { status: 'warn', message: 'Auth header looks too short / malformed' };
}

// ── Full report builder ────────────────────────────────────────────────────────

function buildReport(config) {
  const cookieDir    = getAuthCookieDir(config);
  const spCookiePath = getSharepointCookiePath(config);
  const tokenCheck   = checkTokenFile(cookieDir);
  const cookieCheck  = checkCookieFile(cookieDir);
  const spCheck      = checkSharepointCookies(spCookiePath);

  const servers    = config ? (config.mcpServers || {}) : {};
  const serverList = Object.keys(servers);
  const checks     = {};

  // SAP SSO cookie dependent (shared SESSION_COOKIE_DIR)
  for (const id of ['project-mcp', 'delivery-mcp', 'wiki-mcp', 'analytics-mcp']) {
    if (!serverList.includes(id)) { checks[id] = { status: 'not_configured' }; continue; }
    checks[id] = { ...cookieCheck, server: id };
  }

  // SharePoint has its own separate cookie file
  if (serverList.includes('sharepoint-mcp')) {
    checks['sharepoint-mcp'] = { ...spCheck, server: 'sharepoint-mcp' };
  }

  // Teams: needs both cookies (for some calls) AND the Graph token
  if (serverList.includes('teams-mcp')) {
    const tokenStatus  = tokenCheck.status;
    const cookieStatus = cookieCheck.status;
    const bad = ['expired', 'missing', 'empty', 'corrupt'];
    if (bad.includes(tokenStatus)) {
      checks['teams-mcp'] = { ...tokenCheck, server: 'teams-mcp', auth_note: 'Graph token' };
    } else if (bad.includes(cookieStatus)) {
      checks['teams-mcp'] = { ...cookieCheck, server: 'teams-mcp', auth_note: 'SAP cookies' };
    } else {
      // Both ok — report the one expiring sooner
      const tokenMins  = Math.min(...(tokenCheck.tokens || []).map(t => t.mins_left).filter(m => m > 0));
      const worst      = tokenMins < WARN_MINUTES ? tokenCheck : cookieCheck;
      checks['teams-mcp'] = { ...worst, server: 'teams-mcp' };
    }
  }

  // HTTP MCPs
  for (const id of ['jira-mcp', 'github', 'figma']) {
    if (!serverList.includes(id)) { checks[id] = { status: 'not_configured' }; continue; }
    if (id === 'figma') {
      checks[id] = { status: 'info', message: 'OAuth — run mcp__figma__authenticate if needed' };
    } else {
      checks[id] = checkHttpBearer(id, config);
    }
  }

  // auth-mcp itself
  if (serverList.includes('auth-mcp')) {
    if (!cookieDir) {
      checks['auth-mcp'] = { status: 'warn', message: 'SESSION_COOKIE_DIR could not be determined' };
    } else if (!fs.existsSync(cookieDir)) {
      checks['auth-mcp'] = { status: 'warn', message: `Cookie dir missing: ${cookieDir}` };
    } else {
      checks['auth-mcp'] = { status: 'ok', message: `Cookie dir ready: ${cookieDir}` };
    }
  }

  // abap-mcp — just check it's configured
  if (serverList.includes('abap-mcp')) {
    const srv = servers['abap-mcp'];
    checks['abap-mcp'] = (srv.command || srv.args)
      ? { status: 'ok', message: `Configured (${srv.command} ${(srv.args || []).join(' ')})`.trim() }
      : { status: 'warn', message: 'No command defined' };
  }

  // service-now-mcp
  if (serverList.includes('service-now-mcp')) {
    checks['service-now-mcp'] = { status: 'info', message: 'Auth via servicenow_authorization tool' };
  }

  const statuses   = Object.values(checks).map(c => c.status);
  const hasExpired = statuses.some(s => ['expired', 'corrupt', 'missing', 'empty'].includes(s));
  const hasWarn    = statuses.some(s => ['stale', 'expiring', 'partial', 'warn'].includes(s));
  const overall    = hasExpired ? 'expired' : hasWarn ? 'warn' : 'ok';

  return {
    overall,
    cookie_dir:    cookieDir,
    sp_cookie_path: spCookiePath,
    token_check:   tokenCheck,
    cookie_check:  cookieCheck,
    sp_check:      spCheck,
    servers:       checks,
    generated_at:  new Date().toISOString(),
  };
}

// ── History ────────────────────────────────────────────────────────────────────

function loadHistory() {
  try { return JSON.parse(fs.readFileSync(HISTORY_FILE, 'utf8')); } catch { return []; }
}

function saveHistory(report) {
  const history = loadHistory();
  history.unshift({
    ts:      report.generated_at,
    overall: report.overall,
    servers: Object.fromEntries(
      Object.entries(report.servers).map(([id, c]) => [id, c.status])
    ),
  });
  try { fs.writeFileSync(HISTORY_FILE, JSON.stringify(history.slice(0, HISTORY_MAX), null, 2)); }
  catch {} // history is optional
}

function printHistory() {
  const history = loadHistory();
  if (!history.length) { console.log('No health history yet.'); return; }
  console.log('MCP Health History (last 5):\n');
  const icon = { ok: '✅', warn: '⚠️ ', expired: '🔴' };
  for (const h of history.slice(0, 5)) {
    const ts   = h.ts.slice(0, 16).replace('T', ' ');
    const bad  = Object.entries(h.servers).filter(([, s]) => s === 'expired' || s === 'missing' || s === 'empty').map(([id]) => id);
    const warn = Object.entries(h.servers).filter(([, s]) => s === 'stale' || s === 'expiring' || s === 'partial').map(([id]) => id);
    const issues = bad.length ? `🔴 ${bad.join(', ')}` : warn.length ? `⚠️  ${warn.join(', ')}` : 'all ok';
    console.log(`  ${icon[h.overall] || '?'} ${ts}  ${issues}`);
  }
}

// ── Suppress mechanism ─────────────────────────────────────────────────────────
// Prevents the same warning fingerprint from appearing every single session start

function getWarnFingerprint(report) {
  return Object.entries(report.servers)
    .filter(([, c]) => ['expired', 'missing', 'empty', 'stale', 'expiring', 'partial'].includes(c.status))
    .map(([id, c]) => `${id}:${c.status}`)
    .sort()
    .join('|');
}

function isSuppressed(fingerprint) {
  try {
    const s = JSON.parse(fs.readFileSync(SUPPRESS_FILE, 'utf8'));
    if (s.fingerprint !== fingerprint) return false;
    const ageMins = (nowMs() - s.ts) / 60000;
    return ageMins < SESSION_WARN_DEDUP_MINS;
  } catch { return false; }
}

function writeSuppressRecord(fingerprint) {
  try { fs.writeFileSync(SUPPRESS_FILE, JSON.stringify({ fingerprint, ts: nowMs() })); }
  catch {}
}

// ── Human-readable summary ─────────────────────────────────────────────────────

function printSummary(report) {
  const icon = { ok: '✅', warn: '⚠️ ', expired: '🔴', expiring: '🟡', stale: '⚠️ ',
                 missing: '🔴', empty: '🔴', corrupt: '🔴', not_configured: '—',
                 partial: '🟡', unknown: '❓', info: 'ℹ️ ', skip: '—', error: '🔴', ok_note: '✅' };

  console.log(`MCP Health — ${new Date().toISOString().slice(0, 16).replace('T', ' ')}\n`);
  console.log(`Overall: ${icon[report.overall] || '?'} ${report.overall.toUpperCase()}\n`);

  if (report.cookie_dir) {
    console.log(`SAP Auth dir: ${report.cookie_dir}`);
    console.log(`  Cookies: ${icon[report.cookie_check.status] || '?'} ${report.cookie_check.message}`);
    console.log(`  Tokens:  ${icon[report.token_check.status] || '?'} ${report.token_check.message}`);
  }
  if (report.sp_cookie_path) {
    console.log(`SharePoint:   ${icon[report.sp_check.status] || '?'} ${report.sp_check.message}`);
  }
  console.log('');

  console.log('Servers:');
  for (const [id, check] of Object.entries(report.servers)) {
    if (check.status === 'not_configured') continue;
    const note = check.auth_note ? ` (${check.auth_note})` : '';
    console.log(`  ${icon[check.status] || '?'} ${id.padEnd(24)} ${check.message || check.status}${note}`);
  }

  if (report.overall !== 'ok') {
    console.log('\nFix:');
    const needsAuth = Object.entries(report.servers)
      .filter(([, c]) => ['expired', 'missing', 'empty', 'corrupt'].includes(c.status))
      .filter(([id]) => id !== 'sharepoint-mcp')
      .map(([id]) => id);
    const needsSp = Object.entries(report.servers)
      .filter(([id, c]) => id === 'sharepoint-mcp' && ['expired', 'missing', 'empty'].includes(c.status));

    if (needsAuth.length) {
      console.log('  SAP SSO:     call authenticate_mcp to refresh (or run /health --fix in Claude)');
    }
    if (needsSp.length) {
      console.log('  SharePoint:  call sp_authenticate to refresh SharePoint session');
    }
    const stale = Object.entries(report.servers).filter(([, c]) => c.status === 'stale').map(([id]) => id);
    if (stale.length) {
      console.log('  Stale:       call authenticate_mcp proactively — cookies will expire soon');
    }
  }
  console.log('');
  console.log('Commands: --token-ttl · --history · --json · --ready <server> · --fix (via /health skill)');
}

// ── Token TTL ──────────────────────────────────────────────────────────────────

function cmdTokenTtl(config) {
  const cookieDir = getAuthCookieDir(config);
  const r = checkTokenFile(cookieDir);
  console.log('Token TTL:\n');
  if (!r.tokens || !r.tokens.length) { console.log(`  ${r.message}`); return; }
  for (const t of r.tokens) {
    const bar = t.mins_left > 60 ? '🟢' : t.mins_left > WARN_MINUTES ? '🟡' : '🔴';
    const ttl = t.mins_left > 0 ? `${t.mins_left}m remaining` : `EXPIRED (${Math.abs(t.mins_left)}m ago)`;
    const exp = t.expires_at ? new Date(t.expires_at * 1000).toISOString().slice(0, 16).replace('T', ' ') : '?';
    console.log(`  ${bar}  ${t.audience.slice(0, 38).padEnd(40)}  ${ttl}  (expires ${exp})`);
  }
}

// ── Ready check ────────────────────────────────────────────────────────────────

function isServerReady(serverId, report) {
  const check = report.servers[serverId];
  if (!check) return { ready: false, status: 'not_configured', message: `${serverId} not in .mcp.json`, action: null };
  const bad  = ['expired', 'missing', 'empty', 'corrupt', 'error'];
  const warn = ['stale', 'expiring', 'partial'];
  if (bad.includes(check.status)) {
    const action = serverId === 'sharepoint-mcp' ? 'sp-authenticate'
                 : serverId === 'teams-mcp' && check.auth_note === 'Graph token' ? 'refresh-token'
                 : 'authenticate';
    return { ready: false, status: check.status, message: check.message, action };
  }
  if (warn.includes(check.status)) {
    return { ready: true, status: check.status, message: check.message, action: null, warning: true };
  }
  return { ready: true, status: 'ok', message: check.message, action: null };
}

// ── Entry point ────────────────────────────────────────────────────────────────

const [,, cmd, arg] = process.argv;
const config = readMcpConfig();

if (!config) {
  console.log(JSON.stringify({ status: 'error', message: '.mcp.json not found or unreadable' }));
  process.exit(1);
}

const report = buildReport(config);

switch (cmd) {
  case '--session-message': {
    // Silent when ok — only emit when auth is broken
    if (report.overall === 'ok') break;

    const fingerprint = getWarnFingerprint(report);
    if (isSuppressed(fingerprint)) break; // same warning shown recently — don't repeat
    writeSuppressRecord(fingerprint);
    saveHistory(report);

    const problems = Object.entries(report.servers)
      .filter(([, c]) => ['expired', 'missing', 'empty', 'expiring', 'stale', 'partial'].includes(c.status))
      .map(([id, c]) => `${id}: ${c.message}`)
      .slice(0, 3); // max 3 to keep the message short
    if (problems.length) {
      const msg = `[MCP Auth Warning] ${problems.join(' | ')} → /health to fix`;
      console.log(JSON.stringify({ systemMessage: msg }));
    }
    break;
  }

  case '--ready': {
    if (!arg) { console.log(JSON.stringify({ ready: false, status: 'error', message: 'Usage: --ready <server-id>' })); process.exit(2); }
    const result = isServerReady(arg, report);
    console.log(JSON.stringify(result));
    process.exit(result.ready ? (result.warning ? 1 : 0) : 2);
    break;
  }

  case '--ready-all': {
    const ids     = (arg || '').split(',').filter(Boolean);
    const results = {};
    let allReady  = true;
    for (const id of ids) {
      results[id] = isServerReady(id, report);
      if (!results[id].ready) allReady = false;
    }
    console.log(JSON.stringify({ all_ready: allReady, servers: results }));
    process.exit(allReady ? 0 : 2);
    break;
  }

  case '--check': {
    const srv = report.servers[arg];
    if (!srv) { console.log(`Unknown server: ${arg}`); process.exit(1); }
    const code = ['expired', 'missing', 'empty', 'corrupt', 'error'].includes(srv.status) ? 2
               : ['warn', 'stale', 'expiring', 'partial'].includes(srv.status) ? 1 : 0;
    console.log(`${arg}: ${srv.status} — ${srv.message || ''}`);
    process.exit(code);
    break;
  }

  case '--token-ttl':
    cmdTokenTtl(config);
    break;

  case '--json':
    saveHistory(report);
    console.log(JSON.stringify(report, null, 2));
    break;

  case '--history':
    printHistory();
    break;

  case '--suppress': {
    const hours = parseInt(arg || '4', 10);
    const fingerprint = getWarnFingerprint(report);
    writeSuppressRecord(fingerprint);
    console.log(`MCP auth warnings suppressed for ${hours}h.`);
    break;
  }

  default:
    saveHistory(report);
    printSummary(report);
}
