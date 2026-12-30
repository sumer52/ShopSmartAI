/** Data-bound shopping controls. No sample product or price is synthesized. */
export function createShoppingUI({el,btn,api,money,send,modal,icon,onView,advancedTools,apiBase}) {
 const query=(f)=>{const qs=new URLSearchParams();Object.entries(f||{}).forEach(([k,v])=>{if(v!==null&&v!==undefined&&v!=='')qs.set(k,typeof v==='object'?JSON.stringify(v):String(v))});return qs};
 const displayBrand=v=>{if(!v)return v;const t=String(v).trim().replace(/[-_]+$/,'').replace(/\s+/g,' ');return /^(hp|lg|mi|tv)$/i.test(t)?t.toUpperCase():t};
 const safeURL=value=>{try{const u=new URL(value);return u.protocol==='https:'&&!u.username&&!u.password?u.href:null}catch{return null}};
 const imageURL=value=>typeof value==='string'&&/^\/api\/v3\/images\/[a-f0-9]{64}$/.test(value)?apiBase+value:safeURL(value);
 function productImage(p,small=false){
  const box=el('div',small?'product-photo small-photo':'product-photo');
  const urls=[...new Set([p.image,...(p.images||[])].map(imageURL).filter(Boolean))];
  if(urls.length){
   const rail=el('div','image-carousel');rail.setAttribute('aria-label','Product photographs');
   const tiles=[];
   for(const url of (small?urls.slice(0,1):urls)){
    const img=el('img');img.src=url;img.alt=p.name;img.width=320;img.height=220;img.loading='lazy';img.decoding='async';img.referrerPolicy='no-referrer';
    if(small){img.onerror=()=>img.replaceWith(el('span','subtle','Image unavailable'));rail.append(img);continue}
    const expand=btn('',()=>{const full=el('img','expanded-product');full.src=url;full.alt=p.name;full.referrerPolicy='no-referrer';full.onerror=()=>full.replaceWith(el('p','subtle','Image unavailable'));const viewport=el('div','zoom-viewport');viewport.append(full);const zoom=btn('Zoom in',()=>{const enabled=viewport.classList.toggle('zoomed');zoom.textContent=enabled?'Zoom out':'Zoom in';zoom.setAttribute('aria-pressed',String(enabled))},'choice');zoom.setAttribute('aria-pressed','false');modal(p.name,[viewport,zoom,btn('Back to details',()=>openDetails(p),'text-button')])},'image-tile');
    expand.setAttribute('aria-label','Expand product image '+(tiles.length+1));img.onerror=()=>{expand.disabled=true;img.replaceWith(el('span','subtle','Image unavailable'))};expand.append(img);rail.append(expand);tiles.push(expand)
   }
   box.append(rail);
   if(tiles.length>1){
    let index=0;const nav=el('div','carousel-navigation'),label=el('span','subtle');label.setAttribute('aria-live','polite');
    const move=delta=>{index=Math.max(0,Math.min(tiles.length-1,index+delta));rail.scrollTo({left:tiles[index].offsetLeft-tiles[0].offsetLeft,behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'});update()};
    const prev=btn('Previous',()=>move(-1),'mini'),next=btn('Next',()=>move(1),'mini');
    const update=()=>{label.textContent=(index+1)+' / '+tiles.length;prev.disabled=index===0;next.disabled=index===tiles.length-1};
    nav.append(prev,label,next);box.append(nav);update();
    let frame=0;rail.addEventListener('scroll',()=>{if(frame)return;frame=requestAnimationFrame(()=>{frame=0;const left=rail.getBoundingClientRect().left;let nearest=0,dist=Infinity;tiles.forEach((tile,i)=>{const d=Math.abs(tile.getBoundingClientRect().left-left);if(d<dist){dist=d;nearest=i}});index=nearest;update()})},{passive:true});
   }
  }
  else box.append(icon('bag'),el('span','','Image not recorded'));
  if(!small&&p.image_evidence?.length){const sources=el('details','image-sources');sources.append(el('summary','','Photo credits & sources'),el('p','subtle','Source listing photographs may be shared across variants or markets. Confirm exact colour, pack and size with the seller.'));for(const [i,item] of p.image_evidence.entries()){const url=safeURL(item.source_url);if(!url)continue;const a=el('a','source','Photo '+(i+1)+' · '+item.author+' · '+item.license);a.href=url;a.target='_blank';a.rel='noopener noreferrer';sources.append(a)}if(p.image_evidence.some(i=>i.license==='CC BY 4.0')){const license=el('a','source','CC BY 4.0 licence terms');license.href='https://creativecommons.org/licenses/by/4.0/';license.target='_blank';license.rel='noopener noreferrer';sources.append(license)}box.append(sources)}
  return box;
 }
 function budgetSlider(data,disabled=false){
  const box=el('section','budget-panel'),heading=el('div','budget-header'),label=el('h3','','Your budget'),count=el('div','match-count');count.setAttribute('aria-live','polite');heading.append(label,count);box.append(heading);
  const lo=Number(data.min),hi=Number(data.max),currency=data.currency||'INR';
  let values=[Math.max(0,Number(data.selected_min??lo)),Math.max(0,Number(data.selected_max??hi))],seq=0,timer=null;
  const fmt=n=>money(n,currency),summary=el('strong','range-summary');
  const rail=el('div','dual-range'),track=el('div','range-track'),selected=el('div','range-selected');
  track.append(selected);rail.append(track);
  const handles=[0,1].map((i)=>{const n=el('input','range-handle');n.type='range';n.min=lo;n.max=hi;n.step=Number.isInteger(lo)&&Number.isInteger(hi)?1:.01;n.setAttribute('aria-label',i===0?'Minimum budget slider':'Maximum budget slider');n.disabled=disabled||lo===hi;rail.append(n);return n});
  const extremes=el('div','range-extremes');extremes.append(el('span','',fmt(lo)),el('span','',fmt(hi)));
  const fields=el('div','budget-fields');
  const numberFields=[0,1].map(i=>{const l=el('label','',i===0?'Minimum price':'Maximum price'),n=el('input');n.type='number';n.min=0;n.max=10000000;n.step='.01';n.inputMode='decimal';n.disabled=disabled;n.value=String(values[i]);l.append(n);fields.append(l);return n});
  const status=el('p','subtle budget-status','Recorded dataset prices, not live offers.');
  const actions=el('div','budget-actions');
  const apply=btn('Apply budget',()=>{if(valid())send('Apply '+fmt(values[0])+' – '+fmt(values[1]),{type:'budget',min_price:values[0],max_price:values[1]})},'action');
  const reset=btn('Reset',()=>{values=[lo,hi];sync(true);schedule()},'choice');actions.append(reset,apply);
  const valid=()=>numberFields.every(n=>n.value.trim()!==''&&n.validity.valid)&&Number.isFinite(values[0])&&Number.isFinite(values[1])&&values[0]>=0&&values[0]<=values[1];
  function sync(writeFields=false){
   if(writeFields)numberFields.forEach((n,i)=>n.value=String(values[i]));
   handles.forEach((n,i)=>n.value=String(Math.max(lo,Math.min(hi,values[i]))));
   const span=hi-lo||1,left= Math.max(0,Math.min(100,(values[0]-lo)/span*100)),right= Math.max(0,Math.min(100,(values[1]-lo)/span*100));
   selected.style.left=left+'%';selected.style.width=Math.max(0,right-left)+'%';
   summary.textContent=fmt(values[0])+' – '+fmt(values[1]);apply.disabled=disabled||!valid();
   if(!valid())count.textContent='Enter a valid range';
  }
  async function loadCount(){
   if(!valid()||disabled)return;
   const id=++seq;count.textContent='Checking matches…';
   try{const data2=await api('/api/products/price-range?'+query({...data.criteria,currency,min_price:values[0],max_price:values[1]}));if(id===seq&&box.isConnected)count.textContent=Number(data2.count).toLocaleString('en-IN')+(data2.count===1?' match':' matches')}
   catch{if(id===seq&&box.isConnected)count.textContent='Count unavailable – retry'}
  }
  function schedule(){clearTimeout(timer);seq++;if(valid())timer=setTimeout(loadCount,200)}
  handles.forEach((n,i)=>n.oninput=()=>{values[i]=Number(n.value);if(i===0&&values[0]>values[1])values[1]=values[0];if(i===1&&values[1]<values[0])values[0]=values[1];sync(true);schedule()});
  numberFields.forEach((n,i)=>n.oninput=()=>{values[i]=Number(n.value);sync();schedule()});
  count.textContent=Number(data.count??0).toLocaleString('en-IN')+(data.count===1?' match':' matches');sync(true);reset.disabled=disabled;
  box.append(summary,rail,extremes,fields,status,actions);return box;
 }
 function refinements(data,disabled=false){
  const section=el('details','refine-panel');section.append(el('summary','','Refine these results'));
  const form=el('form','refine-grid'),criteria=data.criteria||{},chosen={...(criteria.attributes||{})};let brands=[...(criteria.brands?.length?criteria.brands:(criteria.brand?[criteria.brand]:[]))],excluded=[...(criteria.exclude_brands||[])],productType=criteria.product_type||'',sort=criteria.sort||'recommended';
  const sendFilters=()=>send('Apply selected filters',{type:'refine',brand:'',brands,exclude_brands:excluded,product_type:productType,sort,attributes:chosen});
  const selectField=(label,values,current,change)=>{
   if(!values?.length)return;
   const field=el('label','',label),select=el('select');select.setAttribute('aria-label',label);select.disabled=disabled;select.append(new Option('Any',''),...values.map(v=>new Option(v.value+(v.count==null?'':' ('+v.count+')'),v.value)));
   if(current&&typeof current==='string'&&!Array.from(select.options).some(x=>x.value.toLowerCase()===current.toLowerCase()))select.append(new Option(current+' (selected)',current));
   select.value=Array.from(select.options).find(o=>o.value.toLowerCase()===String(current||'').toLowerCase())?.value||'';
   select.onchange=()=>change(select.value);field.append(select);form.append(field);
  };
  function multi(label,values,current,set){if(!values?.length)return;const field=el('label','',label),select=el('select','multi-select');select.setAttribute('aria-label',label);select.multiple=true;select.size=Math.min(5,values.length);select.disabled=disabled;for(const item of values.slice(0,100)){const op=new Option(displayBrand(item.value)+' ('+item.count+')',item.value);op.selected=current.includes(item.value);select.append(op)}select.onchange=()=>set(Array.from(select.selectedOptions,o=>o.value));field.append(select);form.append(field)}
  multi('Include brands (select multiple)',data.brands,brands,v=>brands=v);multi('Exclude brands',data.brands,excluded,v=>excluded=v);
  selectField('Sort',[['recommended','Recommended'],['price_asc','Price: low to high'],['price_desc','Price: high to low'],['rating','Rating evidence'],['reviews','Most reviewed'],['value','Value proxy'],['feature_match','Feature match'],['discount','Recorded discount']].map(([value,label])=>({value,label})),sort,v=>sort=v||'recommended');
  const sortSelect=form.lastElementChild?.querySelector('select');if(sortSelect)Array.from(sortSelect.options).forEach(o=>{const label={recommended:'Recommended',price_asc:'Price: low to high',price_desc:'Price: high to low',rating:'Rating evidence',reviews:'Most reviewed',value:'Value proxy',feature_match:'Feature match',discount:'Recorded discount'}[o.value];if(label)o.textContent=label});
  if(data.product_types?.length>1)selectField('Product type',data.product_types,productType,v=>productType=v);
  const colours={black:'#202327',white:'#f5f4ee',red:'#b74747',blue:'#557ab5',green:'#5d946e',yellow:'#d7bc51',pink:'#d58da7',brown:'#966c4c',grey:'#999b9b',gray:'#999b9b',purple:'#8f74b0',beige:'#d4c1a2',orange:'#cf935b',silver:'#b8c2cc'};
  for(const a of data.attributes||[]){
   if(!a.values?.length)continue;
   const current=chosen[a.id];
   if(a.id==='colour'||a.id==='size'||a.values.length<=8){const field=el('fieldset','filter-chips');field.append(el('legend','',a.name+(a.unit?' ('+a.unit+')':'')));const group=el('div','chips');for(const item of a.values.slice(0,24)){const selected=String(current||'').toLowerCase()===String(item.value).toLowerCase();const chip=btn('',()=>{const was=String(chosen[a.id]||'').toLowerCase()===String(item.value).toLowerCase();if(was)delete chosen[a.id];else chosen[a.id]=item.value;if(a.id==='colour')sendFilters();else{for(const b of group.querySelectorAll('button')){b.setAttribute('aria-pressed','false');b.classList.remove('chosen')}chip.setAttribute('aria-pressed',String(!was));chip.classList.toggle('chosen',!was)}},'choice filter-chip'+(selected?' chosen':''));chip.disabled=disabled;chip.setAttribute('aria-pressed',String(selected));if(a.id==='colour'){const swatch=el('span','swatch');swatch.style.backgroundColor=colours[item.value.toLowerCase()]||'transparent';chip.append(swatch)}chip.append(document.createTextNode(item.value+' ('+item.count+')'));group.append(chip)}field.append(group);form.append(field)}
   else selectField(a.name+(a.unit?' ('+a.unit+')':''),a.values,typeof current==='string'?current:'',v=>{if(v)chosen[a.id]=v;else delete chosen[a.id]});
  }
  const actions=el('div','budget-actions'),apply=btn('Apply filters',sendFilters,'action'),clear=btn('Clear filters',()=>send('Clear filters',{type:'reset_filters'}),'choice');apply.disabled=clear.disabled=disabled;actions.append(clear,apply);section.append(form,actions);return section;
 }
 function details(p){
  const wrap=el('div','detail-body');wrap.append(productImage(p),el('p','price',money(p.price,p.currency)),el('p','subtle',p.price_note||'Historical product record'));
  const fields=el('dl','detail-fields');
  const append=(key,value)=>{fields.append(el('dt','',key),el('dd','',value===null||value===undefined||value===''?'Not recorded':String(value)))};
  for(const [k,v] of [['Brand',displayBrand(p.brand)],['Brand evidence',p.brand_evidence],['Manufacturer',p.manufacturer],['Model',p.model],['Department',p.department],['Category',p.category],['Subcategory',p.subcategory],['Product type',p.product_type],['Rating',p.rating],['Review count',p.review_count],['Original price',p.original_price],['Discount',p.discount===null||p.discount===undefined?null:p.discount+'%'],['Seller',p.seller],['Availability (historical)',p.availability],['Warranty',p.warranty],['Snapshot',p.snapshot],['Last updated',p.last_updated],['Dataset',p.dataset],['Description',p.description]])append(k,v);
  for(const [k,a] of Object.entries(p.attributes||{}))append(k.replaceAll('_',' '),a.value+(a.unit?' '+a.unit:'')+' — '+a.evidence+(a.raw!==a.value?' (source: '+a.raw+')':''));
  if(p.data_quality_flags?.length)wrap.append(el('p','unknown',p.data_quality_flags.join('; ')));
  if(p.score!=null){append('Recommendation score',p.score+' / 100 (relative to this shortlist)');for(const [k,v] of Object.entries(p.score_breakdown||{}))append(k+' evidence score',v+' / 100');append('Ranking weights',Object.entries(p.scoring_weights||{}).map(([k,v])=>k+' '+Math.round(v*100)+'%').join(', '));}
  wrap.append(fields);if(advancedTools)wrap.append(advancedTools(p));
  for(const [url,text] of [[p.source_url||p.source,'Open Kaggle dataset']]){const href=safeURL(url);if(href){const a=el('a','source',text);a.href=href;a.target='_blank';a.rel='noopener noreferrer';wrap.append(a)}}
  return wrap;
 }
 async function openDetails(p){onView?.(p);try{const full=await api('/api/products/'+encodeURIComponent(p.id));modal(full.name,[details({...full,score:p.score,score_breakdown:p.score_breakdown,scoring_weights:p.scoring_weights})])}catch(e){modal(p.name,[el('p','subtle','Could not load additional details. '+e.message),details(p)])}}
 return {budgetSlider,refinements,productImage,openDetails,query};
}
