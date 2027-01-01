import test from 'node:test';import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const read=f=>readFileSync(new URL('../'+f,import.meta.url),'utf8');
const html=read('index.html'),app=read('app.js'),css=read('style.css');

test('homepage sections present and wired, no fake social proof',()=>{
 for(const id of ['heroForm','heroInput','startShopping','homeCats','popularQueries','homeRecentSection','footerPrivacy','footerSupport','footerSources','heroSignIn'])
  assert.ok(html.includes('id="'+id+'"'),id);
 for(const banned of ['testimonial','★ ★ ★','% off everything','trusted by','lakh+ users','happy customers'])
  assert.ok(!html.toLowerCase().includes(banned),banned);
 assert.match(html,/Example layout only/,'comparison demo labelled as example');
 assert.match(html,/historical dataset records, not live store offers/);
});
test('every homepage control id has a handler in app.js',()=>{
 for(const id of ['heroForm','heroSignIn','footerSignIn','homePreferences','footerSources','footerPrivacy','footerSupport','homeRecentClear','browseWelcome'])
  assert.ok(app.includes("$('"+id+"')"),id+' wired');
 assert.ok(app.includes("querySelectorAll('.lang-chip')"));
 assert.ok(app.includes('renderHomeCategories')&&app.includes('popularQueries(categories)'),'categories/popular from API data');
});
test('no decorative gradients in new design layer; reduced motion honoured',()=>{
 const v5=css.slice(css.indexOf('V5 frontend upgrade'));
 assert.ok(!/linear-gradient|radial-gradient/.test(v5.replace(/background:none/g,''))||v5.includes('.ambient-light{background:none'));
 assert.ok(css.includes('prefers-reduced-motion'));
 assert.ok(css.includes('data-motion-profile="reduced"'));
});
test('catalog filters use existing API params with cancellation + debounce',()=>{
 for(const k of ["brand.name='brand'","rating.name='min_rating'","sort.name='sort'",'AbortController','setTimeout(search,350)','Clear filters'])
  assert.ok(app.includes(k),k);
});
test('chat affordances: stop/regenerate/edit/copy/retry/voice/image present',()=>{
 for(const k of ["$('stop')",'Regenerate','Retry','editMessage','Copy','SpeechRecognition','imageSearch','voiceFileDialog'])
  assert.ok(app.includes(k),k);
});
test('accessibility basics: labels, live regions, focus-visible, touch targets',()=>{
 assert.ok(html.includes('aria-label="Describe what you want to buy"')||html.includes('for="heroInput"'));
 assert.ok(html.includes('role="log"')&&html.includes('aria-live="polite"'));
 assert.ok(css.includes(':focus-visible'));
 assert.ok(/min-height:44px/.test(css));
 assert.ok(html.includes('class="skip"'));
});
test('motion is lazy-loaded (code splitting), auth stays dynamic',()=>{
 assert.ok(app.includes("import('motion/mini')"));
 assert.ok(!app.includes("from 'motion/mini'"));
 assert.ok(app.includes("await import('@neon/auth')"));
});
