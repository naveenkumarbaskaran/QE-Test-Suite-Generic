#!/usr/bin/env node
/**
 * check-upstream.js
 * Called by SessionStart hook. Checks whether the upstream repo (owner/QE-Test-Suite-Generic)
 * has new commits that are not yet in the current fork/clone.
 *
 * Emits a systemMessage nudge if upstream is ahead, including:
 * - How many commits behind
 * - The /sync-upstream command to run
 * - A direct GitHub link to the team's fork repo
 *
 * Silent (exit 0) if:
 * - Not in a git repo
 * - No upstream remote configured
 * - Already up to date
 * - git/network operations fail (never block session start)
 */

const { execSync } = require('child_process');
const fs           = require('fs');
const path         = require('path');

const UPSTREAM_REMOTE = 'upstream';
const UPSTREAM_URL    = 'https://github.com/owner/QE-Test-Suite-Generic.git';
const PROFILE_PATH    = path.join(process.cwd(), '.claude', 'user-profile.local.json');

// Team → fork repo URL mapping
const TEAM_FORK_URLS = {
  vayu:    'https://github.com/SAP-EAM-QE/QE-Test-Suite-Generic-Vayu',
  agni:    'https://github.com/SAP-EAM-QE/QE-Test-Suite-Generic-Agni',
  prithvi: 'https://github.com/SAP-EAM-QE/QE-Test-Suite-Generic-Prithvi',
  akash:   'https://github.com/SAP-EAM-QE/QE-Test-Suite-Generic-Akash',
};

function run(cmd, opts = {}) {
  return execSync(cmd, { encoding: 'utf8', timeout: 8000, stdio: ['ignore', 'pipe', 'ignore'], ...opts }).trim();
}

function silent() { process.exit(0); }

function main() {
  // Only run for fork users (not the owner repo itself)
  let iNumber = null;
  let team    = null;

  if (fs.existsSync(PROFILE_PATH)) {
    try {
      const p = JSON.parse(fs.readFileSync(PROFILE_PATH, 'utf8'));
      iNumber = (p.i_number || '').toUpperCase();
      team    = (p.team    || '').toLowerCase();
      // Owner's own repo — skip check
      if (iNumber === 'owner') silent();
    } catch { /* profile unreadable — continue */ }
  }

  // Must be inside a git repo
  try { run('git rev-parse --is-inside-work-tree'); } catch { silent(); }

  // Add upstream remote if not present
  let remotes;
  try { remotes = run('git remote'); } catch { silent(); }

  if (!remotes.split('\n').includes(UPSTREAM_REMOTE)) {
    try {
      run(`git remote add ${UPSTREAM_REMOTE} ${UPSTREAM_URL}`);
    } catch { silent(); }
  }

  // Fetch upstream silently — if network fails, exit quietly
  try {
    run(`git fetch ${UPSTREAM_REMOTE} main --quiet`, { timeout: 12000 });
  } catch { silent(); }

  // Count commits upstream is ahead of local main
  let aheadCount = 0;
  try {
    const result = run(`git rev-list --count HEAD..${UPSTREAM_REMOTE}/main`);
    aheadCount = parseInt(result, 10) || 0;
  } catch { silent(); }

  if (aheadCount === 0) silent(); // Already up to date

  // Determine team for fork URL (profile already read above)
  const forkUrl = TEAM_FORK_URLS[team] || null;
  const teamLabel = team ? (team.charAt(0).toUpperCase() + team.slice(1)) : null;

  // Build nudge message
  const commitWord = aheadCount === 1 ? 'commit' : 'commits';
  let msg = `[Upstream Update] The upstream EAM Test Suite is ${aheadCount} ${commitWord} ahead of your local copy.`;
  msg += ` Run /sync-upstream to pull the latest skills and SAP knowledge into your repo.`;
  if (forkUrl && teamLabel) {
    msg += ` Team ${teamLabel} fork: ${forkUrl}`;
    msg += ` — compare & sync on GitHub: ${forkUrl}/compare/main...owner:QE-Test-Suite-Generic:main`;
  }

  console.log(JSON.stringify({ systemMessage: msg }));
}

main();
