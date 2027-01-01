import test from 'node:test';import assert from 'node:assert/strict';
import {validateUiPlan,popularQueries,priceKindLabel,differingRows,canAddCompare,MAX_COMPARE} from '../shopping-ui.js';
const types=p=>p.map(c=>c.type);
const products=[{id:'1',name:'A'},{id:'2',name:'B'}];
const comparison={products,rows:[{label:'Price',values:['₹10,000','₹12,000']},{label:'RAM',values:['8 GB','Not recorded']}]};

/* Table behaviours the logical UI must honour (one named case each). */
const named=[
 ['greeting shows text + follow-ups only',{response_type:'greeting',components:[{type:'text'},{type:'product_cards'},{type:'quick_replies',options:['Find a phone']}]},{text:'Hello!',products},['text','quick_replies']],
 ['AMOLED phone keeps cards + filters',{response_type:'recommendation',components:[{type:'text'},{type:'product_cards'},{type:'filter_chips'}]},{text:'AMOLED picks',products,refinements:{criteria:{}}},['text','product_cards','filter_chips']],
 ['categories request shows selector',{components:[{type:'text'},{type:'category_selector',options:['Smartphones','Laptops']}]},{text:'Pick one'},['text','category_selector']],
 ['laptop clarification asks, no cards',{response_type:'clarification',components:[{type:'clarification',question:'Gaming or coding?',options:['Gaming','Coding']},{type:'product_cards'}]},{text:'Gaming or coding?',products:[]},['text','clarification']],
 ['flexible budget shows slider',{components:[{type:'text'},{type:'budget_slider'}]},{text:'Set budget',budget_slider:{min:5000,max:60000,selected_min:10000,selected_max:40000}},['text','budget_slider']],
 ['Samsung brand filter chips',{components:[{type:'text'},{type:'filter_chips',options:['Samsung only','Any brand']}]},{text:'Filtered',products},['text','filter_chips']],
 ['compare renders table, not cards',{response_type:'comparison',components:[{type:'text'},{type:'comparison_table'}]},{text:'Compared',products,comparison},['text','comparison_table']],
 ['cheaper follow-up is quick replies',{components:[{type:'text'},{type:'quick_replies',options:['Show cheaper','Show better rated']}]},{text:'Done'},['text','quick_replies']],
 ['category switch drops stale slider',{components:[{type:'text'},{type:'category_selector',options:['Headphones']}]},{text:'Switching',budget_slider:{min:0,max:9}},['text','category_selector']],
 ['no-match is empty state, no cards',{response_type:'empty',components:[{type:'empty_state',text:'No documented matches.'},{type:'product_cards'}]},{text:'No documented matches.',products:[]},['empty_state']],
];
for(const [name,plan,msg,expected] of named)test(name,()=>assert.deepEqual(types(validateUiPlan(plan,msg)),expected));

/* 100 generated multi-turn-style scenarios: every combination of response
   type x data availability x latest/stale must obey the invariants. */
test('100 ui_plan scenarios obey rendering invariants',()=>{
 let count=0;
 const responseTypes=['greeting','recommendation','clarification','comparison','empty'];
 const componentSets=[
  [{type:'text'},{type:'product_cards'},{type:'budget_slider'},{type:'quick_replies',options:['More']}],
  [{type:'markdown'},{type:'comparison_table'},{type:'filter_chips',options:['Samsung']}],
  [{type:'clarification',question:'Which?',options:['A','B']},{type:'category_selector',options:['Phones']}],
  [{type:'empty_state',text:'None'},{type:'spec_table',rows:[{label:'RAM',value:'8 GB'}]}],
  [{type:'text'},{type:'purchase_links',links:[{label:'View',url:'https://example.com/p'}]}],
 ];
 for(const rt of responseTypes)for(const comps of componentSets)for(const latest of [true,false])for(const withData of [true,false]){
  count++;
  const msg={text:'Answer',products:withData?products:[],budget_slider:withData?{min:0,max:100}:undefined,comparison:withData?comparison:undefined,choices:['Yes']};
  const plan=validateUiPlan({response_type:rt,components:comps},msg,latest);
  assert.ok(Array.isArray(plan)&&plan.length,'plan renders something: '+rt);
  const t=types(plan);
  assert.equal(new Set(t).size,t.length,'no duplicate component types');
  if(rt==='greeting')for(const banned of ['product_cards','budget_slider','comparison_table','filter_chips','category_selector','spec_table','purchase_links'])assert.ok(!t.includes(banned),'greeting bans '+banned);
  if(!withData)for(const banned of ['product_cards','budget_slider','comparison_table'])assert.ok(!t.includes(banned),'no data, no '+banned);
  if(!latest)for(const banned of ['budget_slider','quick_replies','category_selector','filter_chips'])assert.ok(!t.includes(banned),'stale bans '+banned);
 }
 assert.equal(count,100);
});

test('popular queries come only from real, non-empty categories',()=>{
 const q=popularQueries([{name:'Smartphones',count:500},{name:'Empty Cat',count:0},{name:'Laptops',count:900},{name:'',count:5},null]);
 assert.deepEqual(q.map(x=>x.category),['Laptops','Smartphones']);
 assert.ok(q.every(x=>x.value.includes(x.category)));
 assert.deepEqual(popularQueries(undefined),[]);
});
test('price label never claims live without explicit flag',()=>{
 assert.match(priceKindLabel({}),/Old saved \(historical\) price/);
 assert.match(priceKindLabel({price_kind:'historical_dataset'}),/Old saved \(historical\) price/);
 assert.match(priceKindLabel({price_kind:'live'}),/Live price/);
});
test('comparison differences ignore Not recorded; compare capped at 4',()=>{
 assert.deepEqual(differingRows(comparison.rows,[0,1]),[true,false]);
 assert.equal(MAX_COMPARE,4);
 assert.ok(canAddCompare([{id:'1'},{id:'2'},{id:'3'}],{id:'4'}));
 assert.ok(!canAddCompare([{id:'1'},{id:'2'},{id:'3'},{id:'4'}],{id:'5'}));
 assert.ok(canAddCompare([{id:'1'},{id:'2'},{id:'3'},{id:'4'}],{id:'4'}));
});
