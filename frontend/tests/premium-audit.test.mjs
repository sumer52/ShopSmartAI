import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {easedCount,restoreList,shouldViewTransition,isBackdropClick} from '../shopping-ui.js';

const app=readFileSync(new URL('../app.js',import.meta.url),'utf8');
const css=readFileSync(new URL('../style.css',import.meta.url),'utf8');
const html=readFileSync(new URL('../index.html',import.meta.url),'utf8');
const layer=css;

test('premium ease + timing scale; press feedback on buttons and links',()=>{
 assert.ok(layer.includes('--ease:cubic-bezier(.22,1,.36,1)'));
 assert.ok(layer.includes('--duration-press:120ms'));
 assert.match(layer,/button:active[^}]*\{transform:scale\(\.98[0-9]?\)\}/);
 assert.match(layer,/a:active\{transform:scale\(\.98\)\}/);
 assert.match(layer,/transition:[^}]*transform var\(--duration-press\)/);
 assert.ok(css.includes(':focus-visible{outline:2px solid var(--accent)}'));
});

test('loading skeletons match final layout and expose aria-busy',()=>{
 assert.match(layer,/\.skeleton-card\{[^}]*min-height:230px/);
 assert.match(layer,/\.skeleton-photo\{[^}]*height:110px/); // same as .product-photo
 assert.match(app,/skeleton-card/);assert.match(app,/grid\.setAttribute\('aria-busy','true'\)/);
 assert.match(app,/\$\('messages'\)\.setAttribute\('aria-busy',String\(busy\)\)/);
 assert.ok(html.includes('id="homeCats" class="category-grid" aria-live="polite" aria-busy="true"'));
 assert.ok(html.includes('aria-busy="false"'));
});

test('async actions show progress in place (send/compare/catalog/auth/bundle)',()=>{
 assert.match(app,/sendButton\.setAttribute\('aria-busy',String\(busy\)\)/);
 assert.match(app,/compareBusy\?'Comparing…':'Compare selected'/);
 assert.match(app,/submit\.replaceChildren\([^;]*document\.createTextNode\('Searching…'\)/);
 assert.match(app,/submit\.setAttribute\('aria-busy','true'\)/); // auth
 assert.match(app,/withButtonProgress\(go,async/); // bundle
 assert.match(layer,/#send\.is-busy \.icon\{animation:send-pulse/);
});

test('destructive local clears offer undo; server deletes still confirm',()=>{
 assert.equal(easedCount(0,4,1),4);
 assert.deepEqual(restoreList([{id:3}],[{id:1},{id:2}]).map(x=>x.id),[1,2,3]);
 assert.deepEqual(restoreList([{id:1}],[{id:1},{id:2}]).map(x=>x.id),[1,2]);
 assert.deepEqual(restoreList(null,null),[]);
 for(const label of ['Shortlist cleared','Recently viewed cleared','Preferences cleared','Removed from comparison'])
  assert.ok(app.includes("feedback('"+label+"',{label:'Undo'"),label);
 assert.match(app,/el\('h3','','Delete this conversation'\)/);
 assert.match(app,/Permanently delete your cloud shopping conversations/);
 assert.match(layer,/\.toast-undo\{min-height:44px/);
});

test('menus and dialogs: Esc, outside click, origin animation',()=>{
 assert.equal(isBackdropClick({left:100,right:300,top:50,bottom:250},50,100),true);
 assert.equal(isBackdropClick({left:100,right:300,top:50,bottom:250},200,100),false);
 assert.equal(isBackdropClick(null,0,0),false);
 assert.match(app,/isBackdropClick\(\$\('modal'\)\.getBoundingClientRect\(\)/);
 assert.match(app,/e\.key!=='Escape'/); // drawers/settings
 assert.match(layer,/\.settings-menu\{transform-origin:bottom left;animation:menu-in var\(--duration-menu\)/);
 assert.match(layer,/dialog\{transform-origin:center;animation:modal-in var\(--duration-dialog\)/);
});

test('navigation keeps context: aria-current, eased active state',()=>{
 assert.match(app,/open\.setAttribute\('aria-current','true'\)/);
 assert.match(layer,/\.history-item\.active\{background:var\(--selected-bg\)\}/);
 assert.ok(html.includes('aria-pressed="false"')); // language chips
});

test('page changes use guarded view transitions, update always runs',()=>{
 assert.equal(shouldViewTransition({supported:true,reduced:false,hidden:false}),true);
 assert.equal(shouldViewTransition({supported:true,reduced:true,hidden:false}),false);
 assert.equal(shouldViewTransition({supported:false,reduced:false,hidden:false}),false);
 assert.equal(shouldViewTransition({supported:true,reduced:false,hidden:true}),false);
 assert.match(app,/document\.startViewTransition\(update\)/);
 assert.match(app,/else update\(\)/);
 assert.match(layer,/::view-transition-new\(root\)\{animation:vt-in 240ms/);
});

test('list additions enter visibly; removal is instant plus undo',()=>{
 assert.match(layer,/\.list-enter\{animation:list-in 280ms var\(--ease\)\}/);
 assert.match(app,/prevShortIds\.has\(p\.id\)\)r\.classList\.add\('list-enter'\)/);
});

test('numbers animate to exact values with tabular digits',()=>{
 assert.equal(easedCount(0,10,0),0);
 assert.equal(easedCount(0,10,1),10);
 assert.equal(easedCount(10,0,1),0);
 assert.equal(easedCount(0,10,5),10); // clamped
 assert.ok(easedCount(0,10,.5)>5); // ease-out, ahead of linear
 assert.match(app,/animateCount\(\$\('count'\),selected\.length\)/);
 assert.match(layer,/\.comparison td,[^}]*font-variant-numeric:tabular-nums/);
});

test('empty states explain and offer one clear next action',()=>{
 assert.match(app,/Nothing saved yet\./);assert.match(app,/Nothing here yet\./);
 assert.ok((app.match(/btn\('Browse the catalog',\(\)=>browseCatalog\(\),'action'\)/g)||[]).length>=2);
 assert.match(app,/No chats match your search\./);
 assert.match(app,/catalogRetry/);assert.match(app,/makeHoldButton/);
});

test('one type scale and spacing scale tokens',()=>{
 for(const t of ['--text-xs:12px','--text-sm:13px','--text-base:15px','--text-md:16px','--text-lg:20px','--text-xl:25px','--text-display:'])
  assert.ok(layer.includes(t),t);
 assert.ok(css.includes('--space-1:4px')&&css.includes('--space-6:36px'));
 assert.match(layer,/\.welcome h1\{font-size:var\(--text-display\)\}/);
});

test('access and speed: reduced motion, ivory/borderless preserved, no fake data',()=>{
 assert.match(layer,/@media\(prefers-reduced-motion:reduce\)\{[^}]*\.list-enter\{animation:none\}/s);
 assert.match(layer,/::view-transition-old\(root\),::view-transition-new\(root\)\{animation:none\}/);
 assert.ok(css.includes('--bg:#faf7f0')); // light ivory unchanged
 assert.match(layer,/\.bundle-row,\.refine-panel\[open\] summary\{border-color:transparent\}/); // borderless cards retain deliberate focus outlines
 assert.doesNotMatch(app,/fake|urgency|countdown timer/i);
 const ui=readFileSync(new URL('../shopping-ui.js',import.meta.url),'utf8');
 assert.match(ui,/img\.loading='lazy';img\.decoding='async'/);
 assert.match(ui,/img\.width=320;img\.height=220/); // reserved space, no CLS
});
