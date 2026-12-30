import test from 'node:test';import assert from 'node:assert/strict';import {readFileSync,existsSync} from 'node:fs';
const read=f=>readFileSync(new URL('../'+f,import.meta.url),'utf8');
test('security headers + immutable assets',()=>{const v=JSON.parse(read('vercel.json'));const all=JSON.stringify(v);for(const k of ['Content-Security-Policy','X-Content-Type-Options','Referrer-Policy','immutable'])assert.ok(all.includes(k),k)});
test('SEO files + meta',()=>{for(const f of ['public/robots.txt','public/sitemap.xml','public/404.html'])assert.ok(existsSync(new URL('../'+f,import.meta.url)),f);const h=read('index.html');for(const k of ['rel="canonical"','og:title','twitter:card','application/ld+json'])assert.ok(h.includes(k),k)});
test('no text below 12px',()=>{assert.ok(!/font-size:(9|10|11)px/.test(read('style.css')))});
test('401 sign-in CTA, no innerHTML, no client price re-sort',()=>{const a=read('app.js');assert.ok(a.includes('authRequired')&&a.includes('Sign in to continue'));assert.ok(!a.includes('innerHTML'));assert.ok(!/\.sort\([^)]*price/.test(a+read('shopping-ui.js')))});
test('INR formatting + language options',()=>{assert.ok(read('app.js').includes("minimumFractionDigits:0"));const h=read('index.html');for(const v of ['value="auto"','value="hi"','value="hinglish"'])assert.ok(h.includes(v),v)});
