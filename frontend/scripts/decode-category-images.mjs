// Category images are committed as base64 text (category-images-src/*.webp.b64)
// because the GitHub snapshot push path only carries UTF-8 text, not binaries.
// This script materialises the real .webp files into public/category-images/
// (gitignored, generated) so Vite serves/copies them as usual. It runs from
// the predev/pretest hooks and as the first step of `npm run build`, which is
// what Vercel invokes, so a fresh checkout always builds with the images.
import { mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const frontendDir = join(dirname(fileURLToPath(import.meta.url)), '..');
const sourceDir = join(frontendDir, 'category-images-src');
const outputDir = join(frontendDir, 'public', 'category-images');

export function decodeCategoryImages() {
  const sources = readdirSync(sourceDir)
    .filter((name) => name.endsWith('.webp.b64'))
    .sort();
  if (sources.length === 0) {
    throw new Error(`No *.webp.b64 sources found in ${sourceDir}`);
  }
  mkdirSync(outputDir, { recursive: true });
  const expected = new Set();
  for (const source of sources) {
    const name = source.slice(0, -'.b64'.length);
    const text = readFileSync(join(sourceDir, source), 'utf8').replace(/\s+/g, '');
    if (!/^[A-Za-z0-9+/]+={0,2}$/.test(text) || text.length % 4 !== 0) {
      throw new Error(`${source}: not valid base64 text`);
    }
    const bytes = Buffer.from(text, 'base64');
    // Re-encoding must round-trip, otherwise Buffer silently dropped bad input.
    if (bytes.toString('base64') !== text) {
      throw new Error(`${source}: base64 does not round-trip`);
    }
    if (bytes.toString('ascii', 0, 4) !== 'RIFF' || bytes.toString('ascii', 8, 12) !== 'WEBP') {
      throw new Error(`${source}: decoded bytes are not a WebP image`);
    }
    expected.add(name);
    const target = join(outputDir, name);
    let existing = null;
    try { existing = readFileSync(target); } catch { /* not generated yet */ }
    if (!existing || !existing.equals(bytes)) writeFileSync(target, bytes);
  }
  // Prune stale generated images whose source was removed/renamed.
  for (const name of readdirSync(outputDir)) {
    if (name.endsWith('.webp') && !expected.has(name)) rmSync(join(outputDir, name));
  }
  return [...expected].sort();
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const names = decodeCategoryImages();
  console.log(`Decoded ${names.length} category images to public/category-images/`);
}
