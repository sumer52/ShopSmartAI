import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {parseProductTitle,productDisplay,cleanSelectMessage,comparisonMarkdown} from '../shopping-ui.js';

const app=readFileSync(new URL('../app.js',import.meta.url),'utf8');
const shoppingUi=readFileSync(new URL('../shopping-ui.js',import.meta.url),'utf8');
const css=readFileSync(new URL('../style.css',import.meta.url),'utf8');

const RAW='ASUS Vivobook 15,13th Gen,Intel Core i7-13620H(Intel UHD iGPU/16GB RAM/1TB SSD/FHD/15.6"/60Hz/Backlit Keyboard/42Whr/Windows 11/M365 Basic (1Year)*/Office Home 2024/Quiet Blue/1.7 Kg)X1502VA-BQ1298WS';
const SPECS=['Intel UHD iGPU','16GB RAM','1TB SSD','15.6" FHD 60Hz','Backlit Keyboard','42 Wh','Windows 11','M365 Basic (1 Year)*','Office Home 2024','Quiet Blue','1.7 kg'];

test('screenshot title: Select prefix stripped, specs chipped, model separate',()=>{
 const parsed=parseProductTitle('Select '+RAW);
 assert.equal(parsed.displayTitle,'ASUS Vivobook 15 (13th Gen) — Intel Core i7-13620H');
 assert.deepEqual(parsed.titleSpecs,SPECS);
 assert.equal(parsed.modelCode,'X1502VA-BQ1298WS');
 assert.equal(parsed.rawTitle,'Select '+RAW);
});

test('legacy stored Select message renders readably, original untouched',()=>{
 assert.equal(cleanSelectMessage('Select '+RAW),
  'Select ASUS Vivobook 15 (13th Gen) — Intel Core i7-13620H\n'+SPECS.join(' · ')+'\nModel: X1502VA-BQ1298WS');
 assert.equal(cleanSelectMessage('Select Apple iPhone 13'),'Select Apple iPhone 13');
 assert.equal(cleanSelectMessage('show me laptops'),'show me laptops');
});

test('general parser: commas, parentheses, dashes, short titles',()=>{
 const hp=parseProductTitle('HP Laptop 15s, Intel Core i5-1235U, 16GB RAM, 512GB SSD, Windows 11, Silver');
 assert.equal(hp.displayTitle,'HP Laptop 15s — Intel Core i5-1235U');
 assert.deepEqual(hp.titleSpecs,['16GB RAM','512GB SSD','Windows 11','Silver']);
 const s24=parseProductTitle('Samsung Galaxy S24 5G (8GB RAM, 256GB Storage) SM-S928B');
 assert.equal(s24.displayTitle,'Samsung Galaxy S24 5G');
 assert.equal(s24.modelCode,'SM-S928B');
 const short=parseProductTitle('Sony WH-1000XM5 Wireless Noise Cancelling Headphones');
 assert.equal(short.displayTitle,'Sony WH-1000XM5 Wireless Noise Cancelling Headphones');
 assert.deepEqual(short.titleSpecs,[]);
});

test('productDisplay prefers backend fields, parses legacy raw names',()=>{
 const backend=productDisplay({name:RAW,raw_title:RAW,display_title:'ASUS Vivobook 15 (13th Gen) — Intel Core i7-13620H',title_specs:SPECS,model_code:'X1502VA-BQ1298WS'});
 assert.equal(backend.title,'ASUS Vivobook 15 (13th Gen) — Intel Core i7-13620H');
 assert.deepEqual(backend.specs,SPECS);
 assert.equal(backend.rawTitle,RAW);
 const legacy=productDisplay({name:RAW});
 assert.equal(legacy.title,backend.title);
 assert.deepEqual(legacy.specs,SPECS);
 assert.equal(legacy.modelCode,'X1502VA-BQ1298WS');
});

test('comparison markdown header uses display titles',()=>{
 const md=comparisonMarkdown({products:[{name:RAW},{name:'HP Laptop 15s, Intel Core i5-1235U, 16GB RAM'}],rows:[{label:'RAM',values:['16GB','16GB']}]},[0,1]);
 assert.match(md,/ASUS Vivobook 15 \(13th Gen\) — Intel Core i7-13620H/);
 assert.doesNotMatch(md,/X1502VA-BQ1298WS/);
});

test('all surfaces render display titles, raw preserved in details',()=>{
 // Cards/chat/compare/catalog/shortlist/tray/bundles/purchase: no raw p.name rendering.
 assert.doesNotMatch(app,/el\('h3','card-name',p\.name\)/);
 assert.doesNotMatch(app,/send\('Select '\+p\.name/);
 assert.match(app,/send\('Select '\+productDisplay\(p\)\.title/);
 assert.match(app,/cleanSelectMessage\(m\.text\)/);
 assert.match(app,/titleSpecsNode\(disp\)/);
 assert.match(app,/comparison-name',disp\.title/);
 assert.match(app,/compare-sheet-name',productDisplay\(p\)\.title/);
 // Details: chips, model code, preserved source listing title.
 assert.match(shoppingUi,/Source listing title/);
 assert.match(shoppingUi,/disp\.rawTitle/);
 assert.match(shoppingUi,/modal\(productDisplay\(full\|\|p\)\.title/);
 assert.match(css,/\.title-specs\{/);
 assert.match(css,/\.spec-chip\{/);
});
