#!/usr/bin/env node
/**
 * build-skills-index.js
 * Scans .claude/commands/**\/*.md, parses frontmatter, applies platform/toolset
 * gates, and writes a snapshot to .claude/scripts/.skills-snapshot.json.
 *
 * Two-layer cache:
 *   1. In-process: always rebuilds (called once per session start)
 *   2. Disk snapshot: skipped if manifest shows no files changed since last build
 *
 * Usage:
 *   node build-skills-index.js            Build/refresh snapshot
 *   node build-skills-index.js --force    Force rebuild even if cache is fresh
 *   node build-skills-index.js --print    Print skills index to stdout (for Claude)
 */

const fs   = require('fs');
const path = require('path');

const ROOT          = process.cwd();
const COMMANDS_DIR  = path.join(ROOT, '.claude', 'commands');
const SCRIPTS_DIR   = path.join(ROOT, '.claude', 'scripts');
const SNAPSHOT_FILE = path.join(SCRIPTS_DIR, '.skills-snapshot.json');

const PLATFORM = process.platform; // "darwin", "linux", "win32"
const PLATFORM_MAP = { macos: 'darwin', linux: 'linux', windows: 'win32' };

// ── Frontmatter parsing ──────────────────────────────────────────────────────

function parseFrontmatter(content) {
  const match = /^---\r?\n([\s\S]*?)\r?\n---/.exec(content);
  if (!match) return {};

  const yaml = match[1];
  const result = {};

  for (const line of yaml.split('\n')) {
    const kv = /^(\w[\w-]*):\s*(.*)$/.exec(line.trim());
    if (!kv) continue;

    const [, key, val] = kv;
    const trimmed = val.trim();

    // Array value: [a, b, c] or "- item" style
    if (trimmed.startsWith('[')) {
      try {
        result[key] = JSON.parse(trimmed.replace(/'/g, '"'));
      } catch {
        result[key] = trimmed.slice(1, -1).split(',').map(s => s.trim()).filter(Boolean);
      }
    } else {
      result[key] = trimmed;
    }
  }

  return result;
}

// ── Platform / toolset gate ──────────────────────────────────────────────────

function skillMatchesPlatform(fm) {
  const platforms = fm.platforms;
  if (!platforms || !Array.isArray(platforms) || platforms.length === 0) return true;
  const mapped = platforms.map(p => PLATFORM_MAP[p.toLowerCase()] || p.toLowerCase());
  return mapped.includes(PLATFORM);
}

// Toolset gate: requires_toolsets / fallback_for_toolsets are advisory hints
// stored in the snapshot but NOT used to filter skills here —
// Claude reads them and decides at runtime whether to surface a skill.

// ── File discovery ────────────────────────────────────────────────────────────

function walkDir(dir, files = []) {
  if (!fs.existsSync(dir)) return files;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      walkDir(full, files);
    } else if (entry.isFile() && entry.name.endsWith('.md')) {
      files.push(full);
    }
  }
  return files;
}

// ── Manifest (cache invalidation) ────────────────────────────────────────────

function buildManifest(files) {
  const manifest = {};
  for (const f of files) {
    const rel = path.relative(ROOT, f);
    try {
      const stat = fs.statSync(f);
      manifest[rel] = [stat.mtimeMs, stat.size];
    } catch { /* skip */ }
  }
  return manifest;
}

function manifestChanged(oldManifest, newManifest) {
  const oldKeys = Object.keys(oldManifest);
  const newKeys = Object.keys(newManifest);
  if (oldKeys.length !== newKeys.length) return true;
  for (const k of newKeys) {
    if (!oldManifest[k]) return true;
    const [om, os] = oldManifest[k];
    const [nm, ns] = newManifest[k];
    if (om !== nm || os !== ns) return true;
  }
  return false;
}

// ── Build snapshot ────────────────────────────────────────────────────────────

function buildSnapshot(force) {
  const allFiles = walkDir(COMMANDS_DIR);

  const newManifest = buildManifest(allFiles);

  // Check disk cache
  if (!force && fs.existsSync(SNAPSHOT_FILE)) {
    try {
      const cached = JSON.parse(fs.readFileSync(SNAPSHOT_FILE, 'utf8'));
      if (cached.version === 1 && !manifestChanged(cached.manifest || {}, newManifest)) {
        return { cached: true, snapshot: cached };
      }
    } catch { /* rebuild */ }
  }

  const skills = [];
  const categoryDescriptions = {};

  for (const file of allFiles) {
    const rel  = path.relative(ROOT, file);
    const dir  = path.dirname(file);
    const name = path.basename(file, '.md');

    // Category = folder name under commands/
    const relToCommands = path.relative(COMMANDS_DIR, dir);
    const category = relToCommands || 'root';

    // Category DESCRIPTION.md — not a skill
    if (name === 'DESCRIPTION') {
      try {
        categoryDescriptions[category] = fs.readFileSync(file, 'utf8').trim().split('\n')[0].replace(/^#\s*/, '');
      } catch { /* skip */ }
      continue;
    }

    let content = '';
    try { content = fs.readFileSync(file, 'utf8'); } catch { continue; }

    const fm = parseFrontmatter(content);

    // Platform gate — skip if skill explicitly excludes this OS
    if (!skillMatchesPlatform(fm)) continue;

    const skillName = fm.name || name;
    const description = fm.description || '';

    skills.push({
      name:                    skillName,
      file:                    rel,
      category,
      description,
      platforms:               Array.isArray(fm.platforms) ? fm.platforms : [],
      requires_toolsets:       Array.isArray(fm.requires_toolsets) ? fm.requires_toolsets : [],
      fallback_for_toolsets:   Array.isArray(fm.fallback_for_toolsets) ? fm.fallback_for_toolsets : [],
      requires_tools:          Array.isArray(fm.requires_tools) ? fm.requires_tools : [],
    });
  }

  // Sort by category then name
  skills.sort((a, b) => {
    const cc = a.category.localeCompare(b.category);
    return cc !== 0 ? cc : a.name.localeCompare(b.name);
  });

  const snapshot = {
    version:             1,
    generated_at:        new Date().toISOString(),
    platform:            PLATFORM,
    total:               skills.length,
    manifest:            newManifest,
    category_descriptions: categoryDescriptions,
    skills,
  };

  fs.writeFileSync(SNAPSHOT_FILE, JSON.stringify(snapshot, null, 2) + '\n', 'utf8');

  return { cached: false, snapshot };
}

// ── Formatted index for SESSION_CONTEXT ──────────────────────────────────────

function formatIndex(snapshot) {
  const byCategory = {};
  for (const s of snapshot.skills) {
    if (!byCategory[s.category]) byCategory[s.category] = [];
    byCategory[s.category].push(s);
  }

  const lines = [`Skills index (${snapshot.total} skills, platform: ${snapshot.platform})`];
  for (const [cat, catSkills] of Object.entries(byCategory)) {
    lines.push(`  ${cat}:`);
    for (const s of catSkills) {
      const gates = [];
      if (s.requires_toolsets.length)     gates.push(`requires:${s.requires_toolsets.join(',')}`);
      if (s.fallback_for_toolsets.length) gates.push(`fallback:${s.fallback_for_toolsets.join(',')}`);
      const gateStr = gates.length ? ` [${gates.join(' ')}]` : '';
      lines.push(`    /${s.name} — ${s.description}${gateStr}`);
    }
  }
  return lines.join('\n');
}

// ── CLI ───────────────────────────────────────────────────────────────────────

const [,, cmd] = process.argv;
const force = cmd === '--force';
const print = cmd === '--print';

try {
  const { cached, snapshot } = buildSnapshot(force);

  if (print) {
    console.log(formatIndex(snapshot));
  } else {
    const status = cached ? 'cache-hit' : 'rebuilt';
    console.log(JSON.stringify({
      systemMessage: `[skills_index: ${snapshot.total} skills loaded (${status})]`,
    }));
  }
} catch (e) {
  // Non-fatal — session start must not fail
  console.error('build-skills-index error:', e.message);
  process.exit(0);
}
