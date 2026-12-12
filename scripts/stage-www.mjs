/** Copy the static site into www/ for the iOS shell. The website itself is still served from the repo root. */
import { cpSync, mkdirSync, readdirSync, rmSync, statSync } from 'node:fs';
import path from 'node:path';

const root = process.cwd();
const www = path.join(root, 'www');
const skip = new Set([
  'www', 'ios', 'node_modules', '.git', '.github', 'docs', 'scripts', 'assets', 'inspo'
]);
const skipFiles = new Set([
  'package.json', 'package-lock.json', 'capacitor.config.json'
]);

rmSync(www, { recursive: true, force: true });
mkdirSync(www, { recursive: true });

for (const name of readdirSync(root)) {
  if (name.startsWith('.') || skip.has(name) || skipFiles.has(name)) continue;
  const src = path.join(root, name);
  if (!statSync(src).isDirectory() && !statSync(src).isFile()) continue;
  cpSync(src, path.join(www, name), { recursive: true });
}

console.log('Staged web assets in www/');
