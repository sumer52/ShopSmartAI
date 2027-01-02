import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const read = p => readFileSync(new URL(p, import.meta.url), 'utf8');

test('homepage never implies live catalog prices', () => {
  const html = read('../index.html');
  assert.ok(!/live catalog/i.test(html));
  assert.match(html, /Catalog prices are historical/);
});

test('CSP connect-src is an allowlist, not any https origin', () => {
  const vercel = JSON.parse(read('../vercel.json'));
  const csp = vercel.headers[0].headers.find(h => h.key === 'Content-Security-Policy').value;
  const connect = csp.split(';').map(s => s.trim()).find(s => s.startsWith('connect-src'));
  assert.ok(connect.includes('https://shopsmartai-backend.onrender.com'));
  assert.ok(!/(^|\s)https:(\s|$)/.test(connect), connect);
});

test('expensive catalog GETs carry the guest device header for rate limiting', () => {
  const app = read('../app.js');
  for (const p of ['/api/products/search', '/api/products/price-range', '/api/v3/archive-search']) {
    assert.ok(app.includes(p), p);
  }
  assert.match(app, /guestPath/);
});
