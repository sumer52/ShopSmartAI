import test from 'node:test';import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const read=f=>readFileSync(new URL('../'+f,import.meta.url),'utf8');
const css=read('style.css'),html=read('index.html'),app=read('app.js'),notFound=read('public/404.html');

/* MAKE_MY_APP_LOOK_GOOD regression guards: the fixes must not silently
   shrink back below tap-target / touch-zoom / feedback minimums. */
test('small controls keep 44px tap targets',()=>{
 for(const sel of ['.chip,.choice','.filter-chip','.panel-title button',
  '.carousel-navigation button','.message-actions .choice','.table-sort',
  '.raw-title summary','.refine-panel summary','.short button','.gallery-thumb'])
  assert.ok(css.includes(sel),sel+' covered by 44px rule');
 assert.match(css,/\.chip,\.choice,[\s\S]*?\{min-height:44px\}/);
 assert.match(css,/\.short button\{min-width:44px;min-height:44px\}/);
});

test('touch devices get 16px fields (no iOS focus zoom) and readable placeholders',()=>{
 assert.match(css,/@media\(pointer:coarse\)\{[\s\S]*?font-size:16px/);
 assert.match(css,/::placeholder\{color:var\(--muted\);opacity:1\}/);
});

test('category loading reserves space instead of shifting layout',()=>{
 assert.match(css,/\.category-grid\[aria-busy="true"\]\{min-height:168px\}/);
});

test('icons, manifest, share image and skip target are wired',()=>{
 assert.ok(html.includes('rel="manifest"'));
 assert.ok(html.includes('favicon-32x32.png')&&html.includes('favicon.ico'));
 assert.ok(html.includes('og:image" content="https://shopsmartai-app.vercel.app/apple-touch-icon.png"'),
  'share image is a PNG scrapers accept, not SVG');
 assert.ok(html.includes('<main id="shopping" tabindex="-1">'),'skip link can move focus');
 const manifest=JSON.parse(read('public/manifest.webmanifest'));
 assert.equal(manifest.theme_color,'#faf7f0');
 assert.ok(manifest.icons.length>=2);
});

test('disabled compare explains itself and updates when ready',()=>{
 assert.ok(html.includes('aria-describedby="compareHint"'));
 assert.ok(html.includes('Select at least two products to compare.'));
 assert.ok(app.includes("compareHint.textContent=selected.length>=2"));
});

test('auth form: autocomplete, password rule up front, announced errors',()=>{
 assert.ok(app.includes("i.autocomplete='email'"));
 assert.ok(app.includes("i.autocomplete='name'"));
 assert.ok(app.includes('At least 10 characters.'));
 assert.ok(app.includes("msg.setAttribute('role','alert')"));
});

test('404 page: real tap target, dvh, visible focus',()=>{
 assert.ok(notFound.includes('min-height:100dvh'));
 assert.match(notFound,/a\{[^}]*min-height:44px/);
 assert.ok(notFound.includes('a:focus-visible'));
 assert.ok(notFound.includes('href="/"'));
});
