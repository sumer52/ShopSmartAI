import test from 'node:test';import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const read=f=>readFileSync(new URL('../'+f,import.meta.url),'utf8');
const css=read('style.css'),html=read('index.html'),app=read('app.js'),ui=read('shopping-ui.js');

/* Light ivory + muted antique gold theme (user chose light 2026-12-31,
   replacing dark premium black; borderless quiet layout retained). Tokens
   are parsed from the first :root block so this test fails if the palette
   drifts below WCAG AA, back to dark surfaces, or to saturated gold. */
const root=css.slice(css.indexOf(':root'),css.indexOf('}',css.indexOf(':root')));
const tokens={};
for(const m of root.matchAll(/--([\w-]+):(#[0-9a-fA-F]{6})\b/g))tokens[m[1]]=m[2].toLowerCase();
const lum=hex=>{const c=[1,3,5].map(i=>parseInt(hex.slice(i,i+2),16)/255)
 .map(v=>v<=0.03928?v/12.92:((v+0.055)/1.055)**2.4);
 return 0.2126*c[0]+0.7152*c[1]+0.0722*c[2]};
const ratio=(a,b)=>{const[x,y]=[lum(tokens[a]),lum(tokens[b])].sort((p,q)=>q-p);
 return (x+0.05)/(y+0.05)};

test('ivory + gold tokens defined once, light is the only scheme',()=>{
 for(const t of ['bg','rail','surface','raised','raised-hover','line','line-strong','text','muted',
  'accent','accent-dark','primary','primary-hover','price','gold','green','warn',
  'selected-bg','bubble-bg','different-bg','toast-bg','photo-bg','img-bg','composer-bg'])
  assert.ok(tokens[t],t+' token');
 assert.equal(tokens.bg,'#faf7f0');assert.equal(tokens.surface,'#ffffff');
 assert.equal(tokens.text,'#171410');assert.equal(tokens.accent,'#6e5a38');
 assert.equal(tokens.primary,'#cbb995');assert.equal(tokens.price,'#655231');
 assert.equal(tokens['selected-bg'],'#efe3c8');
 /* Every surface token is genuinely light (relative luminance > 0.7). */
 for(const t of ['bg','rail','surface','raised','raised-hover','selected-bg','bubble-bg',
  'different-bg','toast-bg','photo-bg','img-bg','composer-bg'])
  assert.ok(lum(tokens[t])>0.7,t+' is a light surface');
 assert.ok(css.includes('color-scheme:light'));
 assert.ok(!css.includes('prefers-color-scheme'),'no dark mode exists; do not half-add one');
 assert.ok(html.includes('<meta name="theme-color" content="#faf7f0">'),'theme-color matches --bg');
 assert.ok(html.includes('<meta name="color-scheme" content="light">'));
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
 /* Selected/compare/wishlist: muted text on near-surface tint, no ring. */
 assert.ok(css.includes('button[aria-pressed=true]{color:var(--accent);background:var(--selected-bg);font-weight:750}'),'pressed state is tint+weight');
 assert.ok(!css.includes('box-shadow:inset 0 0 0 1px var(--accent)'),'no bright pressed outline');
 assert.ok(!css.includes('box-shadow:inset 0 0 0 1px var(--line-strong)'),'no pressed outline ring at all');
});

test('text, accent, price, badges and buttons meet WCAG AA (>=4.5:1)',()=>{
 const surfaces=['bg','rail','surface','raised','raised-hover','selected-bg','bubble-bg','different-bg','toast-bg','composer-bg','photo-bg'];
 for(const fg of ['text','muted','accent','price','green','warn'])
  for(const bg of surfaces)
   assert.ok(ratio(fg,bg)>=4.5,`${fg} on ${bg} = ${ratio(fg,bg).toFixed(2)}:1`);
 /* Primary button label (near-black on gold), incl. hover. */
 assert.ok(ratio('accent-dark','primary')>=4.5,'button label on primary '+ratio('accent-dark','primary').toFixed(2));
 assert.ok(ratio('accent-dark','primary-hover')>=4.5,'button label on primary-hover '+ratio('accent-dark','primary-hover').toFixed(2));
 /* Non-text: focus ring vs every surface (>=3:1). Borders are removed
    (2026-12-30), so line tokens must stay near-surface, not outlines. */
 const focus=css.match(/--focus-color:(#[0-9a-f]{6})/)[1];
 tokens.focus=focus;
 for(const bg of surfaces)
  assert.ok(ratio('focus',bg)>=3,`focus ring on ${bg} = ${ratio('focus',bg).toFixed(2)}:1`);
 for(const bg of ['bg','rail','surface','raised'])
  assert.ok(ratio('line',bg)<1.5&&ratio('line-strong',bg)<1.9,`border tokens stay subtle on ${bg}`);
});

test('no legacy teal or dark-black palette left in CSS, HTML, 404, logo or brand script',()=>{
 const legacy=['#101816','#141d1a','#1c2723','#293832','#9ad4b4','#a4d8b5','#15958a','#5eead4',
  '#0f766e','#183f3b','#304d39','#314638','#263d30','#6c8577','#f59e0b','#fbbf24',
  '#0b0a08','#12100c','#181510','#23201a','#2b261d','#f5efe3','#cbc0aa','#c0a87e','#b89b6a',
  '#c6ab7c','#c2a878','#a98d5c','#a9c79b','#eea26b','#282219','#241f18','#211d16','#cdb691'];
 const sources={css,html,'404':read('public/404.html'),logo:read('public/shopsmart.svg'),
  brand:read('scripts/brand.mjs')};
 for(const[name,src]of Object.entries(sources))
  for(const hex of legacy)assert.ok(!src.toLowerCase().includes(hex),`${name} still has ${hex}`);
 assert.ok(sources['404'].includes('background:#faf7f0;color:#171410'),'404 is ivory with black text');
 assert.ok(sources['404'].includes('#6e5a38'),'404 link uses muted accent');
 assert.ok(sources['404'].includes('<meta name="theme-color" content="#faf7f0">'),'404 theme-color is ivory');
 assert.ok(sources['404'].includes('<meta name="color-scheme" content="light">'),'404 color-scheme is light');
 assert.ok(sources.logo.includes('#9c7a38'),'logo bag deepened so the mark reads on ivory');
 assert.ok(sources.brand.includes("theme_color:'#faf7f0',background:'#faf7f0'"),'favicon generation uses ivory');
});

test('components use theme tokens, not hardcoded colours',()=>{
 for(const rule of ['.toast{','.comparison td.different{background:var(--different-bg)}',
  '.skeleton span{background:var(--raised-hover)','button[aria-pressed=true]{color:var(--accent);background:var(--selected-bg)',
  '.rec-label{border-color:transparent','::selection{background:var(--selected-bg)'])
  assert.ok(css.includes(rule),rule);
 /* app.js carries no colours; shopping-ui.js only semantic product-colour swatches. */
 assert.ok(!/#[0-9a-fA-F]{6}\b/.test(app),'app.js has no hardcoded hex');
 const uiHex=ui.match(/#[0-9a-fA-F]{6}\b/g)||[];
 assert.ok(uiHex.length>0&&ui.includes('const colours='),'swatches are the only ui hexes');
 assert.ok(css.includes('prefers-reduced-motion'),'reduced motion unchanged');
});

test('borderless surfaces with soft warm lighting, states stay clear',()=>{
 const layer=css.slice(css.indexOf('Borderless + soft lighting'));
 assert.ok(layer.length>500,'borderless/lighting layer present');
 /* Cards, chips, inputs, sidebar, compare, dialogs, buttons: no outline. */
 for(const rule of ['.rail,.context,header,.mode-strip','border-color:transparent',
  '.product,.promptgrid button,.category-tile,.budget-panel','dialog{border-color:transparent',
  '.chip,.choice,.nav-item,.foot .guest,.search-wrap','dialog input,dialog select,.budget-fields input',
  '.bottom form,.hero-form{border-color:transparent','box-shadow:inset 0 2px 5px'])
  assert.ok(layer.includes(rule),rule);
 /* Separation without lines: zebra rows, different-cell tint still wins. */
 assert.ok(layer.includes('.comparison tbody tr:nth-child(even) td'));
 assert.ok(layer.indexOf('.comparison td.different')>layer.indexOf('nth-child(even)'),'different tint after zebra');
 /* Selected/compare/wishlist/chosen: tint + accent + weight, no border. */
 for(const rule of ['.product-actions .selected{color:var(--accent);background:var(--selected-bg);border-color:transparent',
  '.filter-chip.chosen,.lang-chip[aria-pressed="true"]{border-color:transparent',
  '.history-item.active{border-left-color:transparent'])
  assert.ok(layer.includes(rule),rule);
 /* Focus stays visible: 2px ring on general controls; composer/hero wells
    use a blurred glow instead (asserted in the override test below). */
 assert.ok(css.includes('outline:2px solid var(--focus-color)'),'focus-visible ring');
 /* Lighting: faint warm ambient/hero glow, hover light, composer glow;
    low-alpha muted gold only, still + reduced-motion safe. */
 for(const rule of ['.ambient-light{','radial-gradient(ellipse 62% 46% at 50% 0%,#b9975f17',
  '.hero::before{','#b9975f14','0 0 28px #b9975f0f','0 0 32px #b9975f12',
  '@media(prefers-reduced-motion:reduce){.ambient-light{animation:none}',
  'html[data-motion-profile="reduced"] .ambient-light'])
  assert.ok(layer.includes(rule),rule);
 for(const hex of ['#b9975f17','#b9975f14','#b9975f0f','#b9975f12'])
  assert.ok(parseInt(hex.slice(7),16)<=0x20,hex+' glow stays faint');
 /* Shadows are soft warm brown, never heavy black on the light canvas. */
 assert.ok(!css.includes('#000'),'no black shadow/scrim hex left in style.css');
 assert.ok(layer.includes('box-shadow:0 1px 2px #6b5a3a24,0 12px 32px #6b5a3a17'),'card shadow is soft warm');
});

test('composer + hero form have no borders or solid focus outline',()=>{
 /* Screenshot regression: transparent borders + a solid focus ring still
    read as gold borders. The final override layer must come after every
    competing rule and remove border width, not just its colour. */
 const at=css.indexOf('Composer borderless override');
 assert.ok(at>0,'composer override layer present');
 for(const competing of ['.bottom form:focus-within{border-color:var(--accent)',
   '#composer:focus-within{border-color:var(--accent)',
   'textarea:focus-visible,summary:focus-visible{outline:2px solid var(--focus-color)',
   '.input-tools .icon-button{border-color:var(--line-strong)!important}',
   '.hero-form:focus-within{border-color:var(--accent)'])
  assert.ok(at>css.lastIndexOf(competing),'override after '+competing);
 const layer=css.slice(css.lastIndexOf('/*',at),css.indexOf('@media(forced-colors:active)',at))
  .replace(/\/\*[\s\S]*?\*\//g,'');
 /* Outer containers, textarea/input and every button: border removed. */
 for(const rule of ['#composer,#heroForm{border:0;border-color:transparent',
   '#composer:focus-within,#heroForm:focus-within{border:0;border-color:transparent',
   '#composer #input,#heroForm #heroInput{border:0;border-color:transparent;outline:none;box-shadow:none',
   '#composer #input:focus-visible','#heroForm #heroInput:focus-visible',
   '#composer .composebar button,#heroForm .action{border:0!important;border-color:transparent!important}'])
  assert.ok(layer.includes(rule),rule);
 for(const id of ['composer','input','imageSearch','voice','send','stop','heroForm','heroInput','startShopping'])
  assert.ok(html.includes(`id="${id}"`),id+' in index.html');
 /* No solid gold outline anywhere in the layer: no focus ring spread,
    no outline stroke, no accent border, no 1px border. */
 for(const banned of ['0 0 0 2px','outline:2px solid','border-color:var(--accent)','border:1px'])
  assert.ok(!layer.includes(banned),'no '+banned+' in composer override');
 /* Focus = blurred warm glow on the well; keyboard buttons get a soft
    glow + fill shift; Send/hero action keep their gold fill, borderless. */
 assert.ok(layer.includes('box-shadow:0 18px 48px #6b5a3a2e,0 0 42px #b9975f2e'),'focus-within soft warm shadow + glow');
 assert.ok(layer.includes('#composer button:focus-visible,#heroForm button:focus-visible{outline:none'),'button focus-visible has no outline');
 assert.ok(layer.includes('box-shadow:0 0 18px #97835e73'),'button focus-visible soft glow');
 assert.ok(layer.includes('#composer .input-tools button:focus-visible{background:var(--raised-hover)'),'icon button focus fill shift');
 assert.ok(layer.includes('#composer #send,#composer #stop,#heroForm #startShopping{background:var(--primary)'),'send keeps fill');
 /* Forced-colors keeps a system-colour indicator (glows are stripped). */
 assert.ok(css.slice(at).includes('@media(forced-colors:active)'),'forced-colors fallback');
});
