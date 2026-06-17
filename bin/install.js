#!/usr/bin/env node
/**
 * b2c-openapi-integration skill installer.
 *
 *   npx github:LLGlobal/b2c-openapi-integration            # auto-detect target (project-level first)
 *   npx github:LLGlobal/b2c-openapi-integration claude     # ~/.claude/skills/
 *   npx github:LLGlobal/b2c-openapi-integration kiro       # .kiro/skills/   (project)
 *   npx github:LLGlobal/b2c-openapi-integration cursor     # .cursor/skills/ (project)
 *   npx github:LLGlobal/b2c-openapi-integration codex      # ~/.codex/skills/ (global)
 *   npx github:LLGlobal/b2c-openapi-integration copilot    # .github/skills/ (project)
 *   npx github:LLGlobal/b2c-openapi-integration <path>     # custom skills dir
 *
 * (If published to npm, the same works as `npx b2c-openapi-integration ...`.)
 *
 * Copies a clean, merchant-facing skill: excludes the installer itself and
 * regenerable artifacts (index cache, Python caches).
 */
const fs = require('fs');
const path = require('path');
const os = require('os');

const SKILL_NAME = 'b2c-openapi-integration';
const SRC_DIR = path.resolve(__dirname, '..');
const HOME = os.homedir();
const CWD = process.cwd();

// Auto-detect priority: existing project-level config dir > global
const TARGETS = [
  { name: 'Kiro (project)',    dir: path.join(CWD, '.kiro', 'skills') },
  { name: 'Claude (project)',  dir: path.join(CWD, '.claude', 'skills') },
  { name: 'Cursor (project)',  dir: path.join(CWD, '.cursor', 'skills') },
  { name: 'Codex (project)',   dir: path.join(CWD, '.codex', 'skills') },
  { name: 'Copilot (project)', dir: path.join(CWD, '.github', 'skills') },
  { name: 'Claude (global)',   dir: path.join(HOME, '.claude', 'skills') },
  { name: 'Codex (global)',    dir: path.join(HOME, '.codex', 'skills') },
  { name: 'Kiro (global)',     dir: path.join(HOME, '.kiro', 'skills') },
];

// Entries never copied into the installed skill (basename match).
const SKIP = new Set([
  'node_modules', 'bin', 'package.json', 'package-lock.json',
  '.git', '.gitignore', '.idea', '.vscode',
  '__pycache__', '.index_cache.pkl', '.last_update',
]);

function shouldSkip(name) {
  return SKIP.has(name) || name.endsWith('.pyc');
}

function resolveTarget() {
  const arg = process.argv[2];
  if (arg === '-h' || arg === '--help') {
    console.log(`Usage: npx github:LLGlobal/b2c-openapi-integration [claude|kiro|cursor|codex|copilot|<path>]
No argument: auto-detect based on existing project/global config.`);
    process.exit(0);
  }
  if (arg) {
    const shortcuts = {
      claude: path.join(HOME, '.claude', 'skills'),
      kiro: path.join(CWD, '.kiro', 'skills'),
      cursor: path.join(CWD, '.cursor', 'skills'),
      copilot: path.join(CWD, '.github', 'skills'),
      codex: path.join(HOME, '.codex', 'skills'),
    };
    return { name: arg, dir: shortcuts[arg] || arg };
  }
  for (const t of TARGETS) {
    if (fs.existsSync(path.dirname(t.dir))) return t;
  }
  return { name: 'Claude (global, default)', dir: path.join(HOME, '.claude', 'skills') };
}

function copyDir(src, dest) {
  fs.mkdirSync(dest, { recursive: true });
  for (const entry of fs.readdirSync(src, { withFileTypes: true })) {
    if (shouldSkip(entry.name)) continue;
    const s = path.join(src, entry.name);
    const d = path.join(dest, entry.name);
    if (entry.isDirectory()) copyDir(s, d);
    else fs.copyFileSync(s, d);
  }
}

function main() {
  const target = resolveTarget();
  const dest = path.join(target.dir, SKILL_NAME);
  copyDir(SRC_DIR, dest);
  console.log('✅ b2c-openapi-integration skill installed');
  console.log('   Target: ' + target.name);
  console.log('   Path:   ' + dest);
  console.log('');
  console.log('Your AI assistant will discover it automatically. Manual search:');
  console.log('   python3 ' + path.join(dest, 'scripts', 'search_docs.py') + ' search "supplier payout"');
}

main();
