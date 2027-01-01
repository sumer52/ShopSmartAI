import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { normalizeCatalogCategories, catalogCountText, CATALOG_SLOW_MS, CATALOG_TIMEOUT_MS } from '../catalog-status.js';
test('catalog data validates, sorts without mutation, and labels recorded counts',()=>{
 const input=[{name:'Laptops',count:2},{name:'Smartphones',count:4}];
 const rows=normalizeCatalogCategories(input);
 assert.deepEqual(rows,[{name:'Smartphones',count:4},{name:'Laptops',count:2}]);
 assert.equal(input[0].name,'Laptops');
 assert.equal(catalogCountText(rows),'6 recorded products in 2 categories');
 assert.deepEqual(normalizeCatalogCategories([]),[]);
});
test('invalid or duplicate data cannot be shown as current catalog counts',()=>{
 for(const bad of [null,{},[{name:'',count:1}],[{name:'A',count:-1}],[{name:'A',count:null}],[{name:'A',count:1},{name:'a',count:3}],[{name:'A',count:NaN}]]) assert.throws(()=>normalizeCatalogCategories(bad));
 assert.ok(CATALOG_SLOW_MS>0&&CATALOG_SLOW_MS<CATALOG_TIMEOUT_MS&&CATALOG_TIMEOUT_MS<=60_000);
});
test('social preview uses a real 1200×630 PNG and existing branding',()=>{
 const png=readFileSync(new URL('../public/og-image.png',import.meta.url));
 assert.equal(png.readUInt32BE(16),1200);assert.equal(png.readUInt32BE(20),630);
 const html=readFileSync(new URL('../index.html',import.meta.url),'utf8');
 assert.match(html,/og:image.*og-image\.png/);assert.match(html,/twitter:card.*summary_large_image/);
});
