// Fail the build check when any page references an internal URL or asset that
// dist/ does not contain. External URLs, anchors and protocol links are skipped.
import { existsSync, readdirSync, readFileSync, statSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const DIST = resolve(fileURLToPath(new URL('../dist/', import.meta.url)));

function walk(dir, out = []) {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) walk(path, out);
    else if (path.endsWith('.html')) out.push(path);
  }
  return out;
}

const pages = walk(DIST);
const broken = new Set();

for (const page of pages) {
  const html = readFileSync(page, 'utf8');
  for (const match of html.matchAll(/\b(?:href|src)="([^"]+)"/g)) {
    const raw = match[1].replaceAll('&amp;', '&');
    if (!raw.startsWith('/') || raw.startsWith('//')) continue;
    const path = raw.split('#')[0].split('?')[0];
    if (!path || path === '/') continue;
    let decoded;
    try {
      decoded = decodeURIComponent(path);
    } catch {
      decoded = path;
    }
    const target = decoded.replace(/^\/+/, '');
    const candidates = [
      join(DIST, target),
      join(DIST, target, 'index.html'),
      join(DIST, `${target}.html`),
    ];
    if (!candidates.some((candidate) => existsSync(candidate))) {
      broken.add(`${page.slice(DIST.length + 1)} -> ${raw}`);
    }
  }
}

if (broken.size) {
  console.error(`broken internal links: ${broken.size}`);
  for (const line of [...broken].sort()) console.error(`  ${line}`);
  process.exit(1);
}
console.log(`links ok across ${pages.length} pages`);
