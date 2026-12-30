import test from 'node:test';import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const read=f=>readFileSync(new URL('../'+f,import.meta.url),'utf8');
const css=read('style.css'),html=read('index.html'),app=read('app.js'),ui=read('shopping-ui.js');

/* Dark premium black + muted antique gold theme (toned down 2026-12-30:
   user found the first gold over-highlighted). Tokens are parsed from the
   first :root block so this test fails if the palette drifts below WCAG AA
   or back to saturated/bright gold. */
const root=css.slice(css.indexOf(':root'),css.indexOf('}',css.indexOf(':root')));
const tokens={};
for(const m of root.matchAll(/--([\w-]+):(#[0-9a-fA-F]{6})\b/g))tokens[m[1]]=m[2].toLowerCase();
const lum=hex=>{const c=[1,3,5].map(i=>parseInt(hex.slice(i,i+2),16)/255)
 .map(v=>v<=0.03928?v/12.92:((v+0.055)/1.055)**2.4);
 return 0.2126*c[0]+0.7152*c[1]+0.0722*c[2]};
const ratio=(a,b)=>{const[x,y]=[lum(tokens[a]),lum(tokens[b])].sort((p,q)=>q-p);
 return (x+0.05)/(y+0.05)};

test('black + gold tokens defined once, dark is the only scheme',()=>{
 for(const t of ['bg','rail','surface','raised','raised-hover','line','line-strong','text','muted',
  'accent','accent-dark','primary','primary-hover','price','gold','green','warn',
  'selected-bg','bubble-bg','different-bg','toast-bg','photo-bg','img-bg','composer-bg'])
  assert.ok(tokens[t],t+' token');
 assert.equal(tokens.bg,'#0b0a08');assert.equal(tokens.accent,'#c0a87e');
 assert.equal(tokens.primary,'#b89b6a');assert.equal(tokens.price,'#c2a878');
 assert.equal(tokens['selected-bg'],'#282219');
 assert.ok(css.includes('color-scheme:dark'));
 assert.ok(!css.includes('prefers-color-scheme'),'no light mode exists; do not half-add one');
 assert.ok(html.includes('<meta name="theme-color" content="#0b0a08">'),'theme-color matches --bg');
 assert.ok(html.includes('<meta name="color-scheme" content="dark">'));
});

const sat=hex=>{const c=[1,3,5].map(i=>parseInt(hex.slice(i,i+2),16)/255);
 const mx=Math.max(...c),mn=Math.min(...c),l=(mx+mn)/2;
 return mx===mn?0:(mx-mn)/(1-Math.abs(2*l-1))};
test('gold stays muted antique/champagne, not bright or saturated',()=>{
 /* Old over-highlighted golds were 53-66% HSL saturation; cap every gold
    role well below that (focus may sit slightly higher for visibility). */
 for(const t of ['accent','primary','primary-hover','price','gold','line','line-strong'])
  assert.ok(sat(tokens[t])<=0.40,`${t} saturation ${(sat(tokens[t])*100).toFixed(0)}%`);
 const focus=css.match(/--focus-color:(#[0-9a-f]{6})/)[1];
 assert.ok(sat(focus)<=0.42,'focus saturation '+(sat(focus)*100).toFixed(0)+'%');
 for(const hex of ['#d9b36a','#d4af5f','#e3c078','#e8cc8a','#c9a24b','#6e5f43','#332b1a'])
  assert.ok(!css.toLowerCase().includes(hex),'bright gold '+hex+' is back in style.css');
 /* Selected/compare/wishlist: muted text on near-surface tint, soft ring. */
 assert.ok(css.includes('button[aria-pressed=true]{color:var(--accent);background:var(--selected-bg);box-shadow:inset 0 0 0 1px var(--line-strong)}'),'pressed ring is subtle');
 assert.ok(!css.includes('box-shadow:inset 0 0 0 1px var(--accent)'),'no bright pressed outline');
});

test('text, accent, price, badges and buttons meet WCAG AA (>=4.5:1)',()=>{
 const surfaces=['bg','rail','surface','raised','raised-hover','selected-bg','bubble-bg','different-bg','toast-bg','composer-bg','photo-bg'];
 for(const fg of ['text','muted','accent','price','green','warn'])
  for(const bg of surfaces)
   assert.ok(ratio(fg,bg)>=4.5,`${fg} on ${bg} = ${ratio(fg,bg).toFixed(2)}:1`);
 /* Primary button label (near-black on gold), incl. hover. */
 assert.ok(ratio('accent-dark','primary')>=4.5,'button label on primary '+ratio('accent-dark','primary').toFixed(2));
 assert.ok(ratio('accent-dark','primary-hover')>=4.5,'button label on primary-hover '+ratio('accent-dark','primary-hover').toFixed(2));
 /* Non-text: focus ring and strong gold border vs canvas (>=3:1). */
 const focus=css.match(/--focus-color:(#[0-9a-f]{6})/)[1];
 tokens.focus=focus;
 for(const bg of surfaces)
  assert.ok(ratio('focus',bg)>=3,`focus ring on ${bg} = ${ratio('focus',bg).toFixed(2)}:1`);
 assert.ok(ratio('line-strong','bg')>=3,'strong border on bg '+ratio('line-strong','bg').toFixed(2));
});

test('no legacy teal/botanical palette left in CSS, HTML, 404 or logo',()=>{
 const legacy=['#101816','#141d1a','#1c2723','#293832','#9ad4b4','#a4d8b5','#15958a','#5eead4',
  '#0f766e','#183f3b','#304d39','#314638','#263d30','#6c8577','#f59e0b','#fbbf24'];
 const sources={css,html,'404':read('public/404.html'),logo:read('public/shopsmart.svg')};
 for(const[name,src]of Object.entries(sources))
  for(const hex of legacy)assert.ok(!src.toLowerCase().includes(hex),`${name} still has ${hex}`);
 assert.ok(sources['404'].includes('#c0a87e'),'404 link uses muted accent');
 assert.ok(sources.logo.includes('#c9a24b'),'logo bag keeps brand deep gold (mark only, UI gold is muted)');
});

test('components use theme tokens, not hardcoded colours',()=>{
 for(const rule of ['.toast{','.comparison td.different{background:var(--different-bg)}',
  '.skeleton span{background:var(--raised)','button[aria-pressed=true]{color:var(--accent);background:var(--selected-bg)',
  '.rec-label{','border:1px solid var(--green-line)','::selection{background:var(--selected-bg)'])
  assert.ok(css.includes(rule),rule);
 /* app.js carries no colours; shopping-ui.js only semantic product-colour swatches. */
 assert.ok(!/#[0-9a-fA-F]{6}\b/.test(app),'app.js has no hardcoded hex');
 const uiHex=ui.match(/#[0-9a-fA-F]{6}\b/g)||[];
 assert.ok(uiHex.length>0&&ui.includes('const colours='),'swatches are the only ui hexes');
 assert.ok(css.includes('prefers-reduced-motion'),'reduced motion unchanged');
});
