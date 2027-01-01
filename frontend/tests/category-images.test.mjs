import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { CATEGORY_IMAGES, GENERIC_CATEGORY_IMAGE, categoryImage } from '../shopping-ui.js';

const EXPECTED = [
  'Appliances', 'Automotive', 'Baby Care', 'Beauty & Personal Care',
  'Books & Stationery', 'Cameras', 'Clothing', 'Computer Accessories',
  'Fashion Accessories', 'Footwear', 'Furniture', 'Groceries', 'Headphones',
  'Home & Kitchen', 'Laptops', 'Other', 'Other Electronics', 'Pet Supplies',
  'Services & Plans', 'Smartphones', 'Smartwatches', 'Sports & Fitness',
  'Tablets', 'Televisions', 'Tools & Hardware', 'Toys & Games', 'Watches',
];

test('all 27 catalog categories map to a distinct optimized local image', () => {
  assert.deepEqual(Object.keys(CATEGORY_IMAGES).sort(), [...EXPECTED].sort());
  const paths = Object.values(CATEGORY_IMAGES);
  assert.equal(new Set(paths).size, 27, 'no category shares another category image');
  // Images are committed as base64 text in category-images-src/*.webp.b64
  // (the GitHub snapshot push is UTF-8 only) and decoded into the gitignored
  // public/category-images/ by scripts/decode-category-images.mjs, which the
  // predev/pretest hooks and the build script run. Both sides must agree
  // exactly with the mapping: 27 categories + the generic fallback = 28.
  const mapped = [...paths, GENERIC_CATEGORY_IMAGE].map((path) => {
    assert.match(path, /^\/category-images\/[a-z-]+\.webp$/);
    return path.split('/').pop();
  }).sort();
  assert.equal(mapped.length, 28);
  const sources = readdirSync(new URL('../category-images-src/', import.meta.url))
    .filter((name) => name.endsWith('.webp.b64'))
    .map((name) => name.slice(0, -'.b64'.length))
    .sort();
  assert.deepEqual(sources, mapped, 'every mapped image has a .webp.b64 source, no orphans');
  const decoded = readdirSync(new URL('../public/category-images/', import.meta.url))
    .filter((name) => name.endsWith('.webp'))
    .sort();
  assert.deepEqual(decoded, mapped, 'decoded public images match the mapping exactly');
  for (const name of mapped) {
    const text = readFileSync(
      new URL(`../category-images-src/${name}.b64`, import.meta.url), 'utf8',
    );
    assert.match(text, /^[A-Za-z0-9+/=\s]+$/, `${name}.b64 is plain base64 text`);
    const fromSource = Buffer.from(text.replace(/\s+/g, ''), 'base64');
    assert.ok(
      fromSource.length > 0 && fromSource.length <= 80_000,
      `${name} is ${fromSource.length} bytes`,
    );
    assert.equal(fromSource.toString('ascii', 0, 4), 'RIFF', name);
    assert.equal(fromSource.toString('ascii', 8, 12), 'WEBP', name);
    const onDisk = readFileSync(new URL(`../public/category-images/${name}`, import.meta.url));
    assert.ok(onDisk.equals(fromSource), `${name} decoded file matches its .b64 source`);
  }
});

test('categoryImage resolves canonical, aliased and unknown categories', () => {
  for (const name of EXPECTED) assert.equal(categoryImage(name), CATEGORY_IMAGES[name]);
  assert.equal(categoryImage('Unclassified'), CATEGORY_IMAGES.Other);
  assert.equal(categoryImage('Gaming'), CATEGORY_IMAGES['Other Electronics']);
  assert.equal(categoryImage('Computers'), CATEGORY_IMAGES['Computer Accessories']);
  assert.equal(categoryImage('No Such Category'), GENERIC_CATEGORY_IMAGE);
  assert.equal(categoryImage(''), GENERIC_CATEGORY_IMAGE);
  assert.equal(categoryImage(null), GENERIC_CATEGORY_IMAGE);
  assert.equal(categoryImage(undefined), GENERIC_CATEGORY_IMAGE);
});

test('fallback is labeled illustrative and never replaces a real photo', () => {
  const ui = readFileSync(new URL('../shopping-ui.js', import.meta.url), 'utf8');
  // Missing photo -> labeled category artwork with category alt text.
  assert.ok(ui.includes('else box.append(categoryFallback(p,small))'));
  assert.ok(ui.includes("cat+' category image (illustrative, not this product)'"));
  assert.ok(ui.includes("'Category image'"), 'visible Category image label');
  assert.ok(ui.includes('illustrative'), 'visible illustrative label');
  // Broken real photos -> fallback only after every recorded photo fails
  // (small thumb has a single photo, so its error swaps straight to fallback).
  assert.ok(ui.includes('img.onerror=()=>img.replaceWith(categoryFallback(p,true))'));
  assert.ok(ui.includes('if(failed>=tiles.length){rail.replaceWith(categoryFallback(p))'));
  // Real photos still render as the product image with the product name alt.
  assert.ok(ui.includes('img.alt=productDisplay(p).title'));
  assert.ok(!ui.includes('Image not recorded\')};\n  else'), 'no unlabeled placeholder path');
});

test('category tiles use the category image', () => {
  const app = readFileSync(new URL('../app.js', import.meta.url), 'utf8');
  assert.ok(app.includes("img.src=categoryImage(c.name)"));
  assert.ok(app.includes("img.alt=c.name+' category image'"));
  assert.ok(app.includes("img.loading='lazy'"));
});
