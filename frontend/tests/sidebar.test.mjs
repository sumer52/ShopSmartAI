import test from 'node:test';import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const read=f=>readFileSync(new URL('../'+f,import.meta.url),'utf8');
const html=read('index.html'),app=read('app.js'),css=read('style.css');
const rail=html.slice(html.indexOf('id="rail"'),html.indexOf('</aside>'));

test('first load: icon rail collapsed and shopping brief hidden, toggles collapsed for AT',()=>{
 assert.ok(html.includes('class="app rail-collapsed context-hidden"'),'default classes in HTML (no flash of open sidebars)');
 assert.match(html,/id="toggleRailDesktop"[^>]*aria-expanded="false"[^>]*|aria-expanded="false"[^>]*id="toggleRailDesktop"/);
 assert.ok(html.includes('aria-label="Expand navigation"'));
 assert.ok(html.includes('id="contextToggle"')&&html.includes('aria-label="Show shopping brief"'));
 assert.match(html,/id="contextToggle"[^>]*aria-expanded="false"/);
 assert.match(html,/id="openRail"[^>]*aria-expanded="false"/,'mobile drawer starts closed');
 assert.ok(!/id="(rail|context)"[^>]*class="[^"]*\bopen\b/.test(html),'no drawer open by default');
});

test('rail has only chat essentials; Saved/Recently/Preferences removed but reachable elsewhere',()=>{
 for(const gone of ['Saved products','Recently viewed','My preferences','id="saved"','id="recent"','id="pref"'])
  assert.ok(!rail.includes(gone),gone+' not in rail');
 for(const id of ['new','catalog','conversationsIcon','history','historySearch','settingsToggle'])
  assert.ok(rail.includes('id="'+id+'"'),id+' in rail');
 // Functionality preserved outside the sidebar, no dead buttons:
 assert.ok(html.includes('id="homeSaved"')&&app.includes("$('homeSaved').onclick=showSaved"),'saved on homepage');
 assert.ok(html.includes('id="homeRecentSection"')&&html.includes('id="footerRecent"')&&app.includes("$('footerRecent').onclick=showRecent"),'recently viewed homepage + footer');
 assert.ok(html.includes('id="homePreferences"')&&app.includes("$('homePreferences').onclick=edit"),'preferences on homepage');
 assert.ok(html.includes('id="edit"')&&app.includes("$('edit').onclick=edit"),'preferences edit inside brief');
 for(const dead of ["$('saved')","$('recent')","$('pref')"])assert.ok(!app.includes(dead),dead+' handler removed');
});

test('motion quality, pause and guest workspace live in collapsed settings menu',()=>{
 assert.match(html,/id="settingsToggle"[^>]*aria-controls="settingsMenu"[^>]*aria-expanded="false"/);
 assert.ok(html.includes('id="settingsMenu" class="settings-menu" hidden'),'settings collapsed by default');
 const menu=html.slice(html.indexOf('id="settingsMenu"'),html.indexOf('</aside>'));
 for(const id of ['about','motionProfile','motionToggle','account','accountName','syncStatus'])
  assert.ok(menu.includes('id="'+id+'"'),id+' inside settings menu');
 assert.ok(app.includes('setSettingsOpen')&&app.includes("e.key!=='Escape'"),'settings toggle + Escape close');
});

test('toggle preference persisted, but absent preference means hidden',()=>{
 assert.ok(app.includes("read('ssRailExpanded',false)===true"),'rail default collapsed');
 assert.ok(app.includes("read('ssBriefOpen',false)===true"),'brief default hidden');
 assert.ok(app.includes("localStorage.setItem('ssRailExpanded'")&&app.includes("localStorage.setItem('ssBriefOpen'"),'explicit toggles persist');
 assert.ok(app.includes("if(!briefDrawer()&&read('ssBriefOpen',false)===true)"),'persisted brief never auto-opens a mobile/tablet drawer');
 assert.ok(app.includes("'Expand navigation'")&&app.includes("'Collapse navigation'")&&app.includes("'Show shopping brief'")&&app.includes("'Hide shopping brief'"),'aria labels track state');
});

test('icon rail CSS: 68px rail, labels/history hidden, mobile drawer full labels',()=>{
 assert.ok(css.includes('.app.rail-collapsed.context-hidden{grid-template-columns:68px minmax(0,1fr)}'));
 assert.ok(css.includes('.app.rail-collapsed .nav-label')&&css.includes('.app.rail-collapsed #history'));
 assert.ok(css.includes('.app.rail-collapsed .rail-icon-only{display:flex}'));
 const mobile=css.slice(css.lastIndexOf('@media(max-width:720px)'));
 assert.ok(mobile.includes('.rail-icon-only{display:none}'),'conversations icon not duplicated in drawer');
 assert.ok(mobile.includes('display:block'),'mobile app is single column, rail is a hidden drawer');
});
