import test from 'node:test';import assert from 'node:assert/strict';
import {validateUiPlan,parseMarkdown,parseInline,normalizeOptions,toggleSaved,pushRecent,isNearBottom} from '../shopping-ui.js';
const types=plan=>plan.map(c=>c.type);
test('greeting plan never renders cards/slider/comparison even if backend sends them',()=>{
 const m={text:'Hello!',products:[{id:'1'}],budget_slider:{min:0,max:100},comparison:{products:[{id:'1'},{id:'2'}],rows:[{label:'x',values:['a','b']}]}};
 const plan=validateUiPlan({response_type:'greeting',components:[{type:'text'},{type:'product_cards'},{type:'budget_slider'},{type:'comparison_table'},{type:'quick_replies',options:['Find a laptop']}]},m);
 assert.deepEqual(types(plan),['text','quick_replies']);
});
test('no slider/cards/comparison without backing data',()=>{
 const plan=validateUiPlan({response_type:'recommendation',components:[{type:'text'},{type:'product_cards'},{type:'budget_slider'},{type:'comparison_table'}]},{text:'None found',products:[]});
 assert.deepEqual(types(plan),['text']);
});
test('slider only when plan includes it and message is latest',()=>{
 const m={text:'Pick',budget_slider:{min:100,max:1000}};
 assert.deepEqual(types(validateUiPlan({components:[{type:'text'}]},m)),['text']);
 assert.deepEqual(types(validateUiPlan({components:[{type:'budget_slider'}]},m,true)),['text','budget_slider']);
 assert.deepEqual(types(validateUiPlan({components:[{type:'budget_slider'}]},m,false)),['text']);
});
test('dedupe component types, ignore unknown, drop empty',()=>{
 const plan=validateUiPlan({components:[{type:'text',text:'Hi'},{type:'text',text:'Again'},{type:'carousel_3d'},{type:'quick_replies',options:[]},{type:'markdown',content:'Hi'}]},{text:'Hi'});
 assert.deepEqual(types(plan),['text']);
});
test('absent/invalid plan falls back (null), answer text never lost',()=>{
 assert.equal(validateUiPlan(undefined,{text:'x'}),null);
 assert.equal(validateUiPlan({components:'nope'},{text:'x'}),null);
 assert.deepEqual(types(validateUiPlan({components:[{type:'product_cards'}]},{text:'Answer',products:[{id:'1'}]})),['text','product_cards']);
});
test('comparison needs >=2 products and rows; product_ids filter cards',()=>{
 const m={text:'t',products:[{id:'1'},{id:'2'}],comparison:{products:[{id:'1'}],rows:[{label:'a',values:['b']}]}};
 const plan=validateUiPlan({components:[{type:'comparison_table'},{type:'product_cards',product_ids:['2']}]},m);
 assert.deepEqual(types(plan),['text','product_cards']);assert.equal(plan[1].products[0].id,'2');
});
test('ambiguous budget clarification presents both options as choices',()=>{
 const options=[{label:'Under ₹5,000',value:'Under 5000'},{label:'Under ₹10,000',value:'Under 10000'}];
 const plan=validateUiPlan({response_type:'clarification',components:[{type:'clarification',question:'Which budget?',options}]},{text:'Which budget?'});
 const clar=plan.find(c=>c.type==='clarification');assert.ok(clar);assert.deepEqual(clar.options.map(o=>o.label),['Under ₹5,000','Under ₹10,000']);
 const legacy=validateUiPlan({components:[{type:'quick_replies'}]},{text:'Which?',choices:['Under ₹5,000','Under ₹10,000','Under ₹5,000']});
 assert.deepEqual(legacy.find(c=>c.type==='quick_replies').options.map(o=>o.label),['Under ₹5,000','Under ₹10,000']);
});
test('stale interactive components dropped on non-latest messages',()=>{
 const m={text:'t',choices:['A'],budget_slider:{min:0,max:9}};
 const plan=validateUiPlan({components:[{type:'quick_replies'},{type:'budget_slider'},{type:'category_selector',options:['Phones']}]},m,false);
 assert.deepEqual(types(plan),['text']);
});
test('markdown parses to inert tokens; raw HTML and javascript links stay text',()=>{
 const blocks=parseMarkdown('## Picks\n- **Fast** <script>alert(1)</script>\n- [x](javascript:alert(1)) and [ok](https://example.com)');
 assert.equal(blocks[0].kind,'heading');assert.equal(blocks[1].items.length,2);
 const flat=JSON.stringify(blocks);assert.ok(flat.includes('<script>'));assert.ok(!flat.includes('"kind":"link","text":"x"'));
 assert.ok(parseInline('[ok](https://example.com)')[0].kind==='link');
});
test('wishlist/recent pure logic dedupes and caps',()=>{
 assert.deepEqual(toggleSaved([{id:'1'}],{id:'1'}),[]);
 assert.deepEqual(pushRecent([{id:'1'},{id:'2'}],{id:'2'}).map(x=>x.id),['2','1']);
 assert.equal(pushRecent(Array.from({length:100},(_,i)=>({id:String(i)})),{id:'new'}).length,100);
});
test('auto-scroll only near bottom; options normalized/capped',()=>{
 assert.ok(isNearBottom({scrollTop:900,scrollHeight:1000,clientHeight:100}));
 assert.ok(!isNearBottom({scrollTop:0,scrollHeight:2000,clientHeight:500}));
 assert.equal(normalizeOptions([' a ','A','',...Array(20).fill('b')]).length,2);
});
