import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {validateUpload,messageWindow,nextStatusSteps,suggestedFollowups,parseCatalogParams,catalogParamsQuery,comparisonMarkdown,enqueueToast,parseMarkdown,MESSAGE_WINDOW} from '../shopping-ui.js';

const app=readFileSync(new URL('../app.js',import.meta.url),'utf8');
const css=readFileSync(new URL('../style.css',import.meta.url),'utf8');
const html=readFileSync(new URL('../index.html',import.meta.url),'utf8');

test('upload validation is honest: type, size, empty, missing',()=>{
 assert.equal(validateUpload({type:'image/png',size:1000}).ok,true);
 assert.match(validateUpload({type:'application/pdf',size:1000}).error,/documents and PDFs cannot be uploaded/);
 assert.match(validateUpload({type:'image/jpeg',size:3000000}).error,/limit is 2 MB/);
 assert.match(validateUpload({type:'image/webp',size:0}).error,/empty/);
 assert.equal(validateUpload(null).ok,false);
 assert.match(app,/Drop, paste or choose/);
 assert.match(app,/dataTransfer/);assert.match(app,/clipboardData/);
 assert.match(app,/URL\.revokeObjectURL/); // preview cleanup
 assert.match(app,/\/api\/v3\/image-search/); // real API only
});

test('message windowing caps rendered history, keeps earlier reachable',()=>{
 assert.deepEqual(messageWindow(10),{start:0,hidden:0,shown:10});
 assert.deepEqual(messageWindow(40),{start:40-MESSAGE_WINDOW,hidden:40-MESSAGE_WINDOW,shown:MESSAGE_WINDOW});
 assert.equal(messageWindow(40,48).hidden,0);
 assert.match(app,/Show earlier messages/);
});

test('streaming status steps dedupe and cap; no fake typing',()=>{
 let steps=[];for(const m of ['Searching','Searching','Ranking','Done'])steps=nextStatusSteps(steps,m);
 assert.deepEqual(steps,['Searching','Ranking','Done']);
 assert.equal(nextStatusSteps(steps,'').length,3);
 assert.match(app,/status updates come from the server/i);
 assert.doesNotMatch(app,/typewriter|fakeTyping/i);
});

test('suggested followups are data-backed only',()=>{
 assert.deepEqual(suggestedFollowups({products:[]}),[]);
 assert.deepEqual(suggestedFollowups({products:[{id:1}],choices:['x']}),[]);
 assert.deepEqual(suggestedFollowups({products:[{id:1}],error:true}),[]);
 const f=suggestedFollowups({products:[{id:1},{id:2}],matching_count:9});
 assert.deepEqual(f.map(x=>x.label),['Compare the top two','Show cheaper options','Show five more','Why these?']);
 assert.equal(suggestedFollowups({products:[{id:1}]}).some(x=>x.label.includes('Compare')),false);
});

test('catalog filter URL sync round-trips and validates',()=>{
 const q=catalogParamsQuery({cq:'iphone 13',category:'Smartphones',brand:'Apple',budget:'50000',min_rating:'4',sort:'price_asc'});
 assert.deepEqual(parseCatalogParams('?'+q),{cq:'iphone 13',category:'Smartphones',brand:'Apple',budget:'50000',min_rating:'4',sort:'price_asc'});
 assert.equal(catalogParamsQuery({sort:'recommended'}),''); // default omitted
 assert.deepEqual(parseCatalogParams('?budget=-5&min_rating=9&sort=evil&brand=Sony'),{brand:'Sony'});
 assert.match(app,/history\.replaceState/);
});

test('comparison markdown copy + differences only',()=>{
 const data={products:[{name:'A|One'},{name:'B'}],rows:[
  {label:'Price',values:['₹10','₹20']},{label:'Colour',values:['Black','Black']},
  {label:'Rating',values:['Not recorded','4.5']}]};
 const all=comparisonMarkdown(data,[0,1]);
 assert.match(all,/A\\\|One/);assert.match(all,/Colour/);
 const diff=comparisonMarkdown(data,[0,1],true);
 assert.match(diff,/Price/);assert.doesNotMatch(diff,/Colour/);
 assert.equal(comparisonMarkdown(data,[0]),'');
 assert.match(app,/Differences only/);assert.match(app,/Copy comparison/);
});

test('toast queue dedupes and caps; dismiss + pause wired',()=>{
 assert.deepEqual(enqueueToast(['a','b'],'a'),['b','a']);
 assert.deepEqual(enqueueToast(['a','b','c'],'d'),['b','c','d']);
 assert.deepEqual(enqueueToast([],''),[]);
 assert.match(app,/Dismiss notification/);assert.match(app,/onmouseenter/);
});

test('markdown tables and blockquotes parse to inert tokens',()=>{
 const blocks=parseMarkdown('Intro\n\n| Spec | A |\n|---|---|\n| Price | **₹10** |\n| Evil | <script>x</script> |\n\n> quoted **note**\n\n- item');
 const table=blocks.find(b=>b.kind==='table');
 assert.equal(table.head.length,2);assert.equal(table.rows.length,2);
 assert.equal(table.rows[0][1][0].kind,'strong');
 assert.equal(JSON.stringify(table.rows[1]).includes('<script>'),true); // stays literal text token
 assert.equal(blocks.find(b=>b.kind==='quote').items.length,1);
 assert.match(app,/md-table/);assert.match(app,/blockquote/);
 // malformed table (no separator) stays paragraph, text not lost
 assert.equal(parseMarkdown('a | b\nnot a table').every(b=>b.kind==='paragraph'),true);
});

test('carousel is keyboard operable with roledescription',()=>{
 const ui=readFileSync(new URL('../shopping-ui.js',import.meta.url),'utf8');
 assert.match(ui,/aria-roledescription','carousel'/);
 assert.match(ui,/ArrowRight/);assert.match(ui,/Previous photograph/);
});

test('drawer focus returns to opener on Escape/scrim',()=>{
 assert.match(app,/drawerOpener\?\.focus\(\)/);
 assert.match(app,/inert/);
});

test('mobile widths + reduced motion + overflow guards in CSS',()=>{
 for(const w of [320,360,390,580,600,720,768,1150])assert.match(css,new RegExp(`max-width:${w}px`),`breakpoint ${w}`);
 assert.match(css,/overflow-x:clip/);
 assert.match(css,/minmax\(0,1fr\)|minmax\(0,/);
 assert.match(css,/@media\(prefers-reduced-motion:reduce\)\{\s*\*,\*::before,\*::after\{animation-duration:\.01ms!important;transition-duration:\.01ms!important;scroll-behavior:auto!important\}\s*\}/);
 assert.match(css,/\.dropzone\.dragging/);assert.match(css,/\.toast\{display:flex/);
 // touch targets: icon buttons / choices keep >=44px somewhere in sheet
 assert.match(css,/min-height:44px|min-width:44px|44px/);
});

test('a11y static basics (axe itself needs a browser — not run here)',()=>{
 assert.match(html,/class="skip"/);assert.match(html,/role="log"/);
 assert.match(html,/aria-live="polite"/);assert.match(html,/<label class="sr-only" for="input">/);
 assert.match(html,/id="toast"[^>]*role="status"/);
 assert.doesNotMatch(html,/<img(?![^>]*alt=)/);
});
