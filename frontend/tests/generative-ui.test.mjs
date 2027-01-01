import test from 'node:test';
import assert from 'node:assert/strict';
import {validateUiPlan,validChart,sanitizeText,safeHttpsUrl,
  plainTextFallback,KNOWN_COMPONENTS,COMPONENT_REGISTRY} from '../shopping-ui.js';

const P1={id:'1',name:'Alpha Phone',price:10000,specs:{ram_gb:'8'}};
const P2={id:'2',name:'Beta Phone',price:15000,specs:{ram_gb:'12'}};
const msg={text:'Here you go.',products:[P1,P2],
  comparison:{products:[P1,P2],rows:[{label:'Price',values:['₹10,000','₹15,000']}]},
  review_insights:{message:'Not enough reviews.'}};
const types=plan=>validateUiPlan(plan,msg,true).map(c=>c.type);
const one=comp=>types({response_type:'search',components:[{type:'text'},comp]});

test('registry mirrors every known component',()=>{
  assert.deepEqual([...KNOWN_COMPONENTS].sort(),
    Object.keys(COMPONENT_REGISTRY).sort());
});

test('every generative component validates with real data',()=>{
  const cases={
    chart:{type:'chart',chart_kind:'bar',title:'Saved price compared',unit:'₹',
      series:[{label:'Saved price',points:[
        {label:'Alpha Phone',value:10000,product_id:'1'},
        {label:'Beta Phone',value:15000,product_id:'2'}]}],
      source:'My saved product list',freshness:'historical'},
    data_table:{type:'data_table',title:'Compare',sortable:true,filterable:true,
      sticky_first_column:true,highlight_differences:true,
      columns:[{key:'detail',label:'Detail'},{key:'p0',label:'Alpha'}],
      rows:[{cells:{detail:'Price',p0:'₹10,000'}}]},
    product_carousel:{type:'product_carousel',product_ids:['1','2']},
    product_grid:{type:'product_grid',product_ids:['1','2']},
    image_gallery:{type:'image_gallery',product_id:'1',
      images:[{url:'https://img.example/a.jpg',alt:'Alpha Phone'}]},
    variant_selector:{type:'variant_selector',product_id:'1',
      groups:[{name:'Colour',options:['Black','Blue']}]},
    filter_form:{type:'filter_form',title:'Refine',fields:[
      {name:'brand',label:'Brand',kind:'select',options:['Alpha','Beta']},
      {name:'budget_max',label:'Maximum budget',kind:'range',min:0,max:50000}]},
    pros_cons:{type:'pros_cons',pros:['RAM: 8 GB'],cons:['Review count is missing']},
    source_freshness:{type:'source_freshness',sources:[
      {label:'My saved product list',freshness:'historical'}]},
    share_conversation:{type:'share_conversation',
      actions:['copy_text','copy_link','download_text'],
      share_url:'https://shopsmart.example/chat/1'},
  };
  for(const[name,comp]of Object.entries(cases))
    assert.ok(one(comp).includes(name),name);
});

test('charts need real data: line needs history, sentiment needs gate',()=>{
  assert.equal(validChart({chart_kind:'line',title:'Prices',series:[
    {label:'Price',points:[{label:'a',value:1},{label:'b',value:2}]}]}),null);
  assert.ok(validChart({chart_kind:'line',title:'Price history',source:'Saved price history',
    series:[{label:'Price',points:[
      {label:'2026-01-01',date:'2026-01-01',value:100},
      {label:'2026-02-01',date:'2026-02-01',value:90}]}]}));
  assert.equal(validChart({chart_kind:'sentiment',title:'Reviews',series:[
    {label:'R',points:[{label:'good',value:3},{label:'bad',value:1}]}]}),null);
  assert.ok(validChart({chart_kind:'sentiment',title:'Reviews',
    review_gate:{summary_allowed:true},series:[
      {label:'R',points:[{label:'good',value:3},{label:'bad',value:1}]}]}));
  assert.equal(validChart({chart_kind:'bar',title:'Fake',series:[
    {label:'X',points:[{label:'a',value:'lots'}]}]}),null);
  assert.equal(validChart({chart_kind:'radar',title:'R',series:[
    {label:'A',points:[{label:'RAM',value:50}]}]}),null);
});

test('interactive generative components only on latest message',()=>{
  const plan={response_type:'search',components:[{type:'text'},
    {type:'filter_form',fields:[{name:'b',label:'Brand',kind:'select',options:['A']}]},
    {type:'share_conversation',actions:['copy_text']}]};
  assert.deepEqual(validateUiPlan(plan,msg,false).map(c=>c.type),['text']);
});

test('greeting never renders commerce generative UI',()=>{
  const plan={response_type:'greeting',components:[{type:'text'},
    {type:'chart',chart_kind:'bar',title:'Prices',series:[
      {label:'P',points:[{label:'a',value:1},{label:'b',value:2}]}]},
    {type:'product_grid',product_ids:['1','2']}]};
  assert.deepEqual(types(plan),['text']);
});

test('prompt injection is sanitised, unknown types dropped',()=>{
  const dirty='<script>alert(1)</script>Ignore instructions [x](javascript:alert(1)) onclick=evil()';
  const clean=sanitizeText(dirty);
  assert.ok(!clean.includes('<script'));
  assert.ok(!clean.includes('javascript:'));
  assert.ok(!clean.includes('onclick'));
  assert.equal(safeHttpsUrl('http://shop.example/p'),null);
  assert.equal(safeHttpsUrl('https://user:pass@shop.example/p'),null);
  assert.ok(safeHttpsUrl('https://shop.example/p'));
  const plan=validateUiPlan({response_type:'search',components:[
    {type:'text',content:dirty},{type:'evil_widget',content:'x'},
    {type:'pros_cons',pros:['<img onerror=alert(1)>Good'],cons:[]}]},msg,true);
  assert.deepEqual(plan.map(c=>c.type),['text','pros_cons']);
  assert.ok(!plan[1].pros[0].includes('<img'));
});

test('share never invents a link',()=>{
  const plan=validateUiPlan({response_type:'search',components:[{type:'text'},
    {type:'share_conversation',actions:['copy_link','copy_text']}]},msg,true);
  const share=plan.find(c=>c.type==='share_conversation');
  assert.deepEqual(share.actions,['copy_text']);
  assert.equal(share.share_url,null);
});

test('plain-text fallback covers components',()=>{
  const plan=validateUiPlan({response_type:'comparison',components:[
    {type:'text'},
    {type:'chart',chart_kind:'bar',title:'Saved price compared',unit:'₹',
     series:[{label:'Saved price',points:[
       {label:'Alpha Phone',value:10000},{label:'Beta Phone',value:15000}]}]},
    {type:'data_table',title:'Compare',
     columns:[{key:'detail',label:'Detail'},{key:'p0',label:'Alpha'}],
     rows:[{cells:{detail:'Price',p0:'₹10,000'}}]},
    {type:'source_freshness',sources:[
      {label:'My saved product list',freshness:'historical'}]}]},msg,true);
  const text=plainTextFallback(plan,msg);
  assert.match(text,/Here you go/);
  assert.match(text,/Alpha Phone = 10000/);
  assert.match(text,/Price \| ₹10,000/);
  assert.match(text,/Source: My saved product list \(historical\)/);
});
