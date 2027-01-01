/** Data-bound shopping controls. No sample product or price is synthesized. */
/* Illustrative category artwork for all 27 catalog categories. Shown ONLY
   when a product has no recorded photo or every recorded photo fails to
   load, and on category tiles. It is never presented as the product. */
export const CATEGORY_IMAGES={
 'Appliances':'/category-images/appliances.webp',
 'Automotive':'/category-images/automotive.webp',
 'Baby Care':'/category-images/baby-care.webp',
 'Beauty & Personal Care':'/category-images/beauty-personal-care.webp',
 'Books & Stationery':'/category-images/books-stationery.webp',
 'Cameras':'/category-images/cameras.webp',
 'Clothing':'/category-images/clothing.webp',
 'Computer Accessories':'/category-images/computer-accessories.webp',
 'Fashion Accessories':'/category-images/fashion-accessories.webp',
 'Footwear':'/category-images/footwear.webp',
 'Furniture':'/category-images/furniture.webp',
 'Groceries':'/category-images/groceries.webp',
 'Headphones':'/category-images/headphones.webp',
 'Home & Kitchen':'/category-images/home-kitchen.webp',
 'Laptops':'/category-images/laptops.webp',
 'Other':'/category-images/other.webp',
 'Other Electronics':'/category-images/other-electronics.webp',
 'Pet Supplies':'/category-images/pet-supplies.webp',
 'Services & Plans':'/category-images/services-plans.webp',
 'Smartphones':'/category-images/smartphones.webp',
 'Smartwatches':'/category-images/smartwatches.webp',
 'Sports & Fitness':'/category-images/sports-fitness.webp',
 'Tablets':'/category-images/tablets.webp',
 'Televisions':'/category-images/televisions.webp',
 'Tools & Hardware':'/category-images/tools-hardware.webp',
 'Toys & Games':'/category-images/toys-games.webp',
 'Watches':'/category-images/watches.webp'
};
export const GENERIC_CATEGORY_IMAGE='/category-images/generic-shopping-bag.webp';
const CATEGORY_ALIASES={'unclassified':'Other','gaming':'Other Electronics','computers':'Computer Accessories','mobiles & accessories':'Computer Accessories','beauty and personal care':'Beauty & Personal Care','home decor & festive needs':'Home & Kitchen','home furnishing':'Home & Kitchen','kitchen & dining':'Home & Kitchen','household supplies':'Home & Kitchen','food & nutrition':'Groceries','cameras & accessories':'Cameras','bags, wallets & belts':'Fashion Accessories','sunglasses':'Fashion Accessories','eyewear':'Fashion Accessories','jewellery':'Fashion Accessories','toys & school supplies':'Toys & Games','pens & stationery':'Books & Stationery','ebooks':'Books & Stationery','home improvement':'Tools & Hardware','health & personal care appliances':'Beauty & Personal Care','home entertainment':'Other Electronics','automation & robotics':'Other Electronics','wearable smart devices':'Smartwatches'};
export function categoryImage(category){
 if(typeof category!=='string')return GENERIC_CATEGORY_IMAGE;
 const name=category.trim();
 return CATEGORY_IMAGES[name]||CATEGORY_IMAGES[CATEGORY_ALIASES[name.toLowerCase()]]||GENERIC_CATEGORY_IMAGE;
}
/* ---- Readable product titles (mirror of backend/product_title.py) ----
   Catalog titles are often one unreadable spec blob. Derive a short
   display title, spec chips and a separate model code from the raw
   listing title without inventing specs; the raw title is preserved
   for the details/source view. Backend records already carry
   display_title/title_specs/model_code/raw_title; this parser covers
   saved/recent items stored before those fields existed and any
   payload that only has a raw name. Keep behaviour in sync with the
   backend parser. */
const TITLE_ACTION_PREFIX=/^(?:select|buy|purchase|order)\s+(?=\S)/i;
const TITLE_GENERATION=/^\d+(?:st|nd|rd|th)\s*gen(?:eration)?$/i;
const TITLE_PROCESSOR=/\b(?:intel\s+core|core\s+i[3579]\b|core\s+ultra|amd\s+ryzen|ryzen\s+[3579]\b|snapdragon|dimensity|helio|exynos|apple\s+m\d|celeron|pentium|athlon)\b/i;
const TITLE_SPEC_HINT=/\b(?:ram|ssd|hdd|storage|rom|gb|tb|mb|inch|hz|fhd|qhd|uhd|wuxga|oled|amoled|ips|windows|keyboard|backlit|battery|wh|whr|kg|graphics|gpu|igpu|display|touchscreen|warranty|pack\s+of|bluetooth|wi-?fi|usb|hdmi|mah|mp|camera|processor|refresh)\b|\d\s*"|\d\s*(?:gb|tb|hz|wh|kg|mah|mp)\b/i;
const TITLE_COLOUR=/^(?:quiet\s+|midnight\s+|space\s+|rose\s+|sky\s+|ocean\s+|forest\s+)?(?:black|white|blue|red|green|grey|gray|silver|gold|pink|purple|brown|beige|yellow|orange|teal|violet|cream|charcoal|graphite|ivory|maroon|navy|olive)$/i;
const TITLE_NOT_MODEL=/^(?:rtx|gtx|ddr\d?|usb|hdmi|wifi|wi-fi|i[3579]-|m\d|a\d{2}\b)/i;
function cleanTitleSegment(segment){
 let s=String(segment||'').replace(/\s+/g,' ').replace(/^[\s,;/|·\-–—]+|[\s,;/|·\-–—]+$/g,'');
 s=s.replace(/\(\s+/g,'(').replace(/\s+\)/g,')');
 s=s.replace(/(\d(?:\.\d+)?)\s*kg\b/gi,'$1 kg').replace(/(\d(?:\.\d+)?)\s*whr\b/gi,'$1 Wh');
 s=s.replace(/(\d)\s*year\b/gi,'$1 Year').replace(/(\d)\s+"/g,'$1"');
 return s.trim();
}
function isModelCode(token){
 const t=String(token||'').trim();
 if(t.length<6||!/^[A-Z0-9]+(?:-[A-Z0-9]+)*$/.test(t)||TITLE_NOT_MODEL.test(t))return false;
 const letters=(t.match(/[A-Z]/g)||[]).length,digits=(t.match(/\d/g)||[]).length;
 return letters>=2&&digits>=2;
}
function splitTitleTop(text,separators){
 const parts=[];let depth=0,start=0;
 for(let i=0;i<text.length;i++){
  const ch=text[i];
  if(ch==='('||ch==='[')depth++;
  else if(ch===')'||ch===']')depth=Math.max(0,depth-1);
  else if(depth===0&&separators.includes(ch)){
   // Thousands separator (1,000) only; "15,13th Gen" still splits.
   if(ch===','&&i>0&&/\d/.test(text[i-1])&&/^\d{3}(?!\d)/.test(text.slice(i+1)))continue;
   parts.push(text.slice(start,i));start=i+1;
  }
 }
 parts.push(text.slice(start));
 return parts.map(x=>x.trim()).filter(Boolean);
}
function titlePieces(text){
 const out=[];let depth=0,start=0,groupStart=null;
 const pushText=chunk=>{for(const seg of splitTitleTop(chunk,',|'))for(const s of seg.split(/\s+[-–—]\s+/))if(s.trim())out.push(['text',s])};
 for(let i=0;i<text.length;i++){
  const ch=text[i];
  if(ch==='('||ch==='['){if(depth===0)groupStart=i;depth++}
  else if(ch===')'||ch===']'){
   depth--;
   if(depth===0&&groupStart!==null){pushText(text.slice(start,groupStart));out.push(['group',text.slice(groupStart+1,i)]);start=i+1;groupStart=null}
   else if(depth<0)depth=0;
  }
 }
 pushText(text.slice(start));
 return out;
}
function titleSpecParts(segment){
 if(!segment.includes('/'))return[segment];
 const parts=splitTitleTop(segment,'/');
 return parts.length>1&&parts.every(p=>TITLE_SPEC_HINT.test(p)||/\d/.test(p))?parts:[segment];
}
function mergeDisplayFragments(specs){
 const kind=s=>/^\d+(?:\.\d+)?\s*(?:"|inch(?:es)?)$/i.test(s)?'size':/^(?:fhd|hd|qhd|uhd|wuxga|2k|2\.8k|4k|oled|amoled|ips|retina)$/i.test(s)?'res':/^\d+\s*hz$/i.test(s)?'hz':null;
 const kinds=specs.map(kind);
 if(new Set(kinds.filter(Boolean)).size<2)return specs;
 const size=specs[kinds.indexOf('size')],hz=specs[kinds.indexOf('hz')];
 const merged=[size,...specs.filter((s,i)=>kinds[i]==='res'),hz].filter(Boolean).join(' ');
 const out=[];let placed=false;
 specs.forEach((s,i)=>{if(kinds[i]){if(!placed){out.push(merged);placed=true}}else out.push(s)});
 return out;
}
export function parseProductTitle(raw,model=null){
 const rawTitle=String(raw||'').replace(/\s+/g,' ').trim();
 let text=rawTitle.replace(TITLE_ACTION_PREFIX,'').trim();
 const modelFallback=isModelCode(model)?String(model).trim():null;
 if(!text)return{displayTitle:'',rawTitle,titleSpecs:[],modelCode:null};
 let modelCode=null,m;
 if((m=text.match(/\)\s*([A-Z0-9]+(?:-[A-Z0-9]+)*)\s*$/))&&isModelCode(m[1])){modelCode=m[1];text=text.slice(0,m.index+1).trim()}
 if(!modelCode&&(m=text.match(/\(\s*([A-Z0-9]+(?:-[A-Z0-9]+)*)\s*\)\s*$/))&&isModelCode(m[1])&&text.slice(0,m.index).trim().length>=8){modelCode=m[1];text=text.slice(0,m.index).trim()}
 if(!modelCode&&(m=text.match(/[\s,]([A-Z0-9]+(?:-[A-Z0-9]+)*)\s*$/))&&isModelCode(m[1])&&text.slice(0,m.index).trim().length>=8&&!/\bcore\s*$/i.test(text.slice(0,m.index))){modelCode=m[1];text=text.slice(0,m.index).replace(/[\s,]+$/,'')}
 const pieces=titlePieces(text);
 const groupParts=pieces.filter(([k])=>k==='group').map(([,seg])=>splitTitleTop(seg,'/,').length);
 if(text.length<=72&&pieces.length<=2&&groupParts.every(n=>n<=1))
  return{displayTitle:cleanTitleSegment(text),rawTitle,titleSpecs:[],modelCode:modelCode||modelFallback};
 let base='',processor=null;const descriptors=[],specs=[];
 for(const[kind,segment]of pieces){
  if(kind==='group'){
   const parts=splitTitleTop(segment,'/,').map(cleanTitleSegment).filter(Boolean);
   if(parts.length===1&&parts[0].length<=32&&!TITLE_SPEC_HINT.test(parts[0])&&!TITLE_COLOUR.test(parts[0])&&(TITLE_GENERATION.test(parts[0])||base)){descriptors.push(parts[0]);continue}
   for(const part of parts)specs.push(...titleSpecParts(part));
   continue;
  }
  const seg=cleanTitleSegment(segment);
  if(!seg)continue;
  if(!base){
   const pm=seg.match(TITLE_PROCESSOR);
   if(pm&&pm.index>=10&&seg.length>60){base=seg.slice(0,pm.index).replace(/[\s,\-]+$/,'');processor=seg.slice(pm.index)}
   else base=seg;
   continue;
  }
  if(TITLE_GENERATION.test(seg))descriptors.push(seg);
  else if(!processor&&TITLE_PROCESSOR.test(seg)&&seg.length<=48)processor=seg;
  else specs.push(...titleSpecParts(seg));
 }
 if(base.length>84){const cut=base.lastIndexOf(' ',84);if(cut>=24){specs.unshift(base.slice(cut+1));base=base.slice(0,cut)}}
 if(processor&&processor.length>48){specs.unshift(processor);processor=null}
 let display=base;
 for(const d of descriptors)if(!display.toLowerCase().includes(d.toLowerCase()))display+=' ('+d+')';
 if(processor&&!display.toLowerCase().includes(processor.toLowerCase())){
  if(display.length+processor.length+3<=96)display+=' — '+processor;else specs.unshift(processor);
 }
 const cleaned=[],seen=new Set();
 for(const rawSpec of specs){
  const spec=cleanTitleSegment(rawSpec);
  if(!spec)continue;
  if(spec.length>64){
   let chunk='';
   for(const w of spec.split(' ')){
    if(chunk&&chunk.length+w.length+1>56){cleaned.push(chunk);chunk=w}
    else chunk=(chunk+' '+w).trim();
   }
   if(chunk)cleaned.push(chunk);
   continue;
  }
  const key=spec.toLowerCase();
  if(seen.has(key)||key===display.toLowerCase()||(modelCode&&key===modelCode.toLowerCase()))continue;
  seen.add(key);cleaned.push(spec);
 }
 return{displayTitle:display||cleanTitleSegment(text),rawTitle,
  titleSpecs:mergeDisplayFragments(cleaned).slice(0,14),modelCode:modelCode||modelFallback};
}
/** Display fields for a product: backend fields win, raw name parsed
    as fallback (saved/recent/legacy payloads). */
export function productDisplay(p){
 const raw=p?.raw_title||p?.name||p?.title||'';
 if(p?.display_title)return{title:p.display_title,specs:Array.isArray(p.title_specs)?p.title_specs:[],modelCode:p.model_code||null,rawTitle:raw};
 const parsed=parseProductTitle(raw,p?.model_is_compatibility?null:p?.model);
 return{title:parsed.displayTitle||raw,specs:parsed.titleSpecs,modelCode:parsed.modelCode,rawTitle:raw};
}
/** Old stored "Select <raw spec blob>" chat messages render readably;
    the stored text itself is untouched (edit/replay keep the original). */
export function cleanSelectMessage(text){
 const t=String(text||'');
 if(!/^select\s+/i.test(t))return t;
 const parsed=parseProductTitle(t);
 if(!parsed.titleSpecs.length&&!parsed.modelCode&&parsed.displayTitle.length>72)return t;
 if(parsed.displayTitle===t.replace(/^select\s+/i,'').trim())return t;
 const lines=['Select '+parsed.displayTitle];
 if(parsed.titleSpecs.length)lines.push(parsed.titleSpecs.join(' · '));
 if(parsed.modelCode)lines.push('Model: '+parsed.modelCode);
 return lines.join('\n');
}
export function createShoppingUI({el,btn,api,money,send,modal,icon,onView,advancedTools,apiBase}) {
 const detailsCache=new Map();
 const reducedMotion=()=>matchMedia('(prefers-reduced-motion: reduce)').matches||document.documentElement.dataset.motionProfile==='reduced';
 /* Shared-element photo morph where View Transitions exist; otherwise the
    update runs instantly and the caller restores scroll/focus on close. */
 function sharedPhoto(sourceImg,update,targetSelector){
  if(!sourceImg?.isConnected||typeof document.startViewTransition!=='function'||reducedMotion()||document.hidden){update();return}
  sourceImg.style.viewTransitionName='product-photo';
  try{
   const transition=document.startViewTransition(()=>{update();const target=document.querySelector('#modalContent '+(targetSelector||'.product-photo img'));if(target)target.style.viewTransitionName='product-photo'});
   const cleanup=()=>{sourceImg.style.viewTransitionName='';document.querySelectorAll('#modalContent img').forEach(i=>i.style.viewTransitionName='')};
   transition.finished.then(cleanup,cleanup);
  }catch{sourceImg.style.viewTransitionName='';update()}
 }
 const query=(f)=>{const qs=new URLSearchParams();Object.entries(f||{}).forEach(([k,v])=>{if(v!==null&&v!==undefined&&v!=='')qs.set(k,typeof v==='object'?JSON.stringify(v):String(v))});return qs};
 const displayBrand=v=>{if(!v)return v;const t=String(v).trim().replace(/[-_]+$/,'').replace(/\s+/g,' ');return /^(hp|lg|mi|tv)$/i.test(t)?t.toUpperCase():t};
 const safeURL=value=>{try{const u=new URL(value);return u.protocol==='https:'&&!u.username&&!u.password?u.href:null}catch{return null}};
 const imageURL=value=>typeof value==='string'&&/^\/api\/v3\/images\/[a-f0-9]{64}$/.test(value)?apiBase+value:safeURL(value);
 /* Labeled illustrative artwork, used only when no real product photo is
    recorded or every recorded photo fails to load. Never the product. */
 function categoryFallback(p,small=false){
  const cat=typeof p?.category==='string'&&p.category.trim()?p.category.trim():'Shopping';
  const wrap=el('div','category-fallback');
  const img=el('img','category-fallback-img');img.alt=cat+' category image (illustrative, not this product)';img.width=320;img.height=220;img.loading='lazy';img.decoding='async';
  img.onerror=()=>wrap.replaceChildren(icon('bag'),el('span','','Image not recorded'));
  img.src=categoryImage(cat);
  wrap.append(img,el('span','category-fallback-label',small?'Category image':'Category image \u00b7 illustrative \u2014 not this product'));
  return wrap;
 }
 function productImage(p,small=false){
  const box=el('div',small?'product-photo small-photo':'product-photo');
  const urls=[...new Set([p.image,...(p.images||[])].map(imageURL).filter(Boolean))];
  let failed=0,nav=null;
  if(urls.length){
   const rail=el('div','image-carousel');rail.setAttribute('aria-label','Product photographs of '+(productDisplay(p).title||'product'));rail.setAttribute('role','region');rail.setAttribute('aria-roledescription','carousel');
   const tiles=[];
   for(const url of (small?urls.slice(0,1):urls)){
    const img=el('img');img.alt=productDisplay(p).title;img.width=320;img.height=220;img.loading='lazy';img.decoding='async';img.referrerPolicy='no-referrer';
    if(small){img.onerror=()=>img.replaceWith(categoryFallback(p,true));img.src=url;rail.append(img);continue}
    const expand=btn('',()=>{const full=el('img','expanded-product');full.src=url;full.alt=productDisplay(p).title;full.referrerPolicy='no-referrer';full.onerror=()=>full.replaceWith(el('p','subtle','Image unavailable'));const viewport=el('div','zoom-viewport');viewport.append(full);const zoom=btn('Zoom in',()=>{const enabled=viewport.classList.toggle('zoomed');zoom.textContent=enabled?'Zoom out':'Zoom in';zoom.setAttribute('aria-pressed',String(enabled))},'choice');zoom.setAttribute('aria-pressed','false');const back=btn('Back to details',()=>{const cached=detailsCache.get(p.id)||p;sharedPhoto(full,()=>modal(productDisplay(cached).title||productDisplay(p).title,[details(cached)],'',{sharedPhoto:true}))},'text-button');sharedPhoto(img,()=>modal(productDisplay(p).title,[viewport,zoom,back],'',{sharedPhoto:true}),'.expanded-product')},'image-tile');
    expand.setAttribute('aria-label','Expand product image '+(tiles.length+1));img.onerror=()=>{expand.disabled=true;expand.hidden=true;failed++;if(failed>=tiles.length){rail.replaceWith(categoryFallback(p));if(nav)nav.remove()}};img.src=url;expand.append(img);rail.append(expand);tiles.push(expand)
   }
   box.append(rail);
   if(tiles.length>1){
    let index=0;nav=el('div','carousel-navigation');const label=el('span','subtle');label.setAttribute('aria-live','polite');
    const move=delta=>{index=Math.max(0,Math.min(tiles.length-1,index+delta));rail.scrollTo({left:tiles[index].offsetLeft-tiles[0].offsetLeft,behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'});update()};
    const prev=btn('Previous',()=>move(-1),'mini'),next=btn('Next',()=>move(1),'mini');prev.setAttribute('aria-label','Previous photograph');next.setAttribute('aria-label','Next photograph');rail.tabIndex=0;rail.addEventListener('keydown',e=>{if(e.key==='ArrowRight'){e.preventDefault();move(1)}else if(e.key==='ArrowLeft'){e.preventDefault();move(-1)}else if(e.key==='Home'){e.preventDefault();index=0;move(0)}else if(e.key==='End'){e.preventDefault();index=tiles.length-1;move(0)}});
    const update=()=>{label.textContent=(index+1)+' / '+tiles.length;prev.disabled=index===0;next.disabled=index===tiles.length-1};
    nav.append(prev,label,next);box.append(nav);update();
    let frame=0;rail.addEventListener('scroll',()=>{if(frame)return;frame=requestAnimationFrame(()=>{frame=0;const left=rail.getBoundingClientRect().left;let nearest=0,dist=Infinity;tiles.forEach((tile,i)=>{const d=Math.abs(tile.getBoundingClientRect().left-left);if(d<dist){dist=d;nearest=i}});index=nearest;update()})},{passive:true});
   }
  }
  else box.append(categoryFallback(p,small));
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
  const status=el('p','subtle budget-status','Old saved prices, not today\'s prices. Drag, or type an exact budget below.');
  const actions=el('div','budget-actions');
  const apply=btn('Apply budget',()=>{if(valid())send('Apply '+fmt(values[0])+' – '+fmt(values[1]),{type:'budget',min_price:values[0],max_price:values[1]})},'action');
  const reset=btn('Reset',()=>{values=[lo,hi];sync(true);schedule()},'choice');actions.append(reset,apply);
  const valid=()=>numberFields.every(n=>n.value.trim()!==''&&n.validity.valid)&&Number.isFinite(values[0])&&Number.isFinite(values[1])&&values[0]>=0&&values[0]<=values[1];
  function sync(writeFields=false){
   if(writeFields)numberFields.forEach((n,i)=>n.value=String(values[i]));
   handles.forEach((n,i)=>n.value=String(Math.max(lo,Math.min(hi,values[i]))));
   const span=hi-lo||1,left= Math.max(0,Math.min(100,(values[0]-lo)/span*100)),right= Math.max(0,Math.min(100,(values[1]-lo)/span*100));
   selected.style.left=left+'%';selected.style.width=Math.max(0,right-left)+'%';
   summary.textContent=fmt(values[0])+' – '+fmt(values[1]);apply.disabled=disabled||!valid();handles.forEach((n,i)=>n.setAttribute('aria-valuetext',fmt(values[i])));
   if(!valid())count.textContent='Enter a valid range';
  }
  let shownCount=Number(data.count??0),countFrame=0;
  function setCount(to){
   cancelAnimationFrame(countFrame);
   const renderCount=n=>{count.textContent=n.toLocaleString('en-IN')+(n===1?' match':' matches')};
   if(!Number.isFinite(to)){count.textContent='Count unavailable – retry';return}
   if(shownCount===to||matchMedia('(prefers-reduced-motion: reduce)').matches){shownCount=to;renderCount(to);return}
   const from=shownCount,start=performance.now();
   const step=now=>{const p=(now-start)/260;shownCount=easedCount(from,to,p);renderCount(shownCount);if(p<1)countFrame=requestAnimationFrame(step);else shownCount=to};
   countFrame=requestAnimationFrame(step);
  }
  async function loadCount(){
   if(!valid()||disabled)return;
   const id=++seq;
   try{const data2=await api('/api/products/price-range?'+query({...data.criteria,currency,min_price:values[0],max_price:values[1]}));if(id===seq&&box.isConnected)setCount(Number(data2.count))}
   catch{if(id===seq&&box.isConnected)count.textContent='Count unavailable – retry'}
  }
  function schedule(){clearTimeout(timer);seq++;if(valid())timer=setTimeout(loadCount,200)}
  handles.forEach((n,i)=>n.oninput=()=>{const snapped=snapBudgetValue(Number(n.value),lo,hi);const changed=snapped!==values[i];values[i]=snapped;if(i===0&&values[0]>values[1])values[1]=values[0];if(i===1&&values[1]<values[0])values[0]=values[1];if(changed&&matchMedia('(pointer: coarse)').matches&&!matchMedia('(prefers-reduced-motion: reduce)').matches)navigator.vibrate?.(6);sync(true);schedule()});
  numberFields.forEach((n,i)=>n.oninput=()=>{values[i]=Number(n.value);sync();schedule()});
  setCount(shownCount);sync(true);reset.disabled=disabled;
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
  const disp=productDisplay(p);
  const wrap=el('div','detail-body');wrap.append(productImage(p),el('p','price',money(p.price,p.currency)),el('p','subtle',p.price_note||'Historical product record'));
  if(disp.specs.length){const chips=el('div','title-specs');disp.specs.forEach(spec=>chips.append(el('span','spec-chip',spec)));wrap.append(chips)}
  if(disp.modelCode)wrap.append(el('p','subtle model-code','Model: '+disp.modelCode));
  const fields=el('dl','detail-fields');
  const append=(key,value)=>{fields.append(el('dt','',key),el('dd','',value===null||value===undefined||value===''?'Not recorded':String(value)))};
  for(const [k,v] of [['Brand',displayBrand(p.brand)],['Brand evidence',p.brand_evidence],['Manufacturer',p.manufacturer],['Model',p.model],['Department',p.department],['Category',p.category],['Subcategory',p.subcategory],['Product type',p.product_type],['Rating',p.rating],['Review count',p.review_count],['Original price',p.original_price],['Discount',p.discount===null||p.discount===undefined?null:p.discount+'%'],['Condition',p.condition_label||(p.condition&&p.condition!=='unknown'?p.condition:'Condition unknown — not verified new')],['Colour variants',p.variant_colours?.length?p.variant_colours.join(', '):null],['Seller',p.seller],['Availability (historical)',p.availability],['Warranty',p.warranty],['Snapshot',p.snapshot],['Last updated',p.last_updated],['Dataset',p.dataset],['Description',p.description]])append(k,v);
  for(const [k,a] of Object.entries(p.attributes||{}))append(k.replaceAll('_',' '),a.value+(a.unit?' '+a.unit:'')+' — '+a.evidence+(a.raw!==a.value?' (source: '+a.raw+')':''));
  if(p.data_quality_flags?.length)wrap.append(el('p','unknown',p.data_quality_flags.join('; ')));
  if(p.score!=null){append('Recommendation score',p.score+' / 100 (relative to this shortlist)');for(const [k,v] of Object.entries(p.score_breakdown||{}))append(k+' evidence score',v+' / 100');append('Ranking weights',Object.entries(p.scoring_weights||{}).map(([k,v])=>k+' '+Math.round(v*100)+'%').join(', '));}
  wrap.append(fields);
  // Raw listing title preserved verbatim for source verification.
  if(disp.rawTitle&&disp.rawTitle!==disp.title){const rawBox=el('details','raw-title');rawBox.append(el('summary','','Source listing title'),el('p','subtle',disp.rawTitle));wrap.append(rawBox)}
  if(advancedTools)wrap.append(advancedTools(p));
  for(const [url,text] of [[p.source_url||p.source,'Open Kaggle dataset']]){const href=safeURL(url);if(href){const a=el('a','source',text);a.href=href;a.target='_blank';a.rel='noopener noreferrer';wrap.append(a)}}
  return wrap;
 }
 async function openDetails(p,sourceImg,opener){
  onView?.(p);
  const content=document.querySelector('#content'),scrollTop=content?.scrollTop,returnFocus=opener||document.activeElement;
  let full;
  try{const fetched=await api('/api/products/'+encodeURIComponent(p.id));full={...fetched,score:p.score,score_breakdown:p.score_breakdown,scoring_weights:p.scoring_weights};detailsCache.set(p.id,full)}
  catch(e){full=null;var loadError=e}
  const show=()=>modal(productDisplay(full||p).title,full?[details(full)]:[el('p','subtle','Could not load additional details. '+loadError.message),details(p)],'',{sharedPhoto:true,returnFocus,scrollTop});
  sharedPhoto(sourceImg,show);
 }
 return {budgetSlider,refinements,productImage,openDetails,query};
}

/* ---- Dynamic UI plan validation (pure; unit-tested) ----
   The backend ui_plan proposes layout; the client alone decides what renders.
   Unknown types are ignored, every component must be backed by real data on
   the message (or on the component itself), interactive components only live
   on the latest message, and greeting/help turns never show commerce UI. */
export const KNOWN_COMPONENTS=new Set(['text','markdown','product_cards','budget_slider','category_selector','filter_chips','quick_replies','comparison_table','spec_table','review_summary','clarification','empty_state','error_state','purchase_links','chart','data_table','product_carousel','product_grid','image_gallery','variant_selector','filter_form','pros_cons','source_freshness','share_conversation']);
/* Generative UI registry mirror (backend/ui_plan.py COMPONENT_REGISTRY).
   Same types, same real-data gates; unknown types never render. */
export const COMPONENT_REGISTRY={
 text:{category:'content',interactive:false},markdown:{category:'content',interactive:false},
 product_cards:{category:'products',interactive:false},product_carousel:{category:'products',interactive:false},
 product_grid:{category:'products',interactive:false},image_gallery:{category:'products',interactive:false},
 variant_selector:{category:'products',interactive:true},budget_slider:{category:'input',interactive:true},
 category_selector:{category:'input',interactive:true},filter_chips:{category:'input',interactive:true},
 filter_form:{category:'input',interactive:true},quick_replies:{category:'input',interactive:true},
 clarification:{category:'input',interactive:true},comparison_table:{category:'data',interactive:false},
 data_table:{category:'data',interactive:true},spec_table:{category:'data',interactive:false},
 chart:{category:'data',interactive:false},review_summary:{category:'reviews',interactive:false},
 pros_cons:{category:'reviews',interactive:false},source_freshness:{category:'trust',interactive:false},
 purchase_links:{category:'commerce',interactive:true},share_conversation:{category:'actions',interactive:true},
 empty_state:{category:'state',interactive:false},error_state:{category:'state',interactive:false}};
export const CHART_KINDS=['bar','radar','spec','line','sentiment'];
/* Prompt-injection / markup sanitiser: model or user text is data.
   Strip tags, script URLs and event handlers; cap length. Rendering
   still uses textContent everywhere, so this is defence in depth. */
export function sanitizeText(value,limit=600){
 let text=String(value??'').replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/g,'');
 text=text.replace(/<[^>]*>/g,'');
 text=text.replace(/\[([^\]]{0,120})\]\(([^)\s]+)\)/g,(m,label,url)=>safeHttpsUrl(url)?`[${label}](${safeHttpsUrl(url)})`:label);
 text=text.replace(/\b(?:javascript|data|vbscript)\s*:/gi,'').replace(/\bon\w+\s*=/gi,'');
 return text.replace(/[ \t]{2,}/g,' ').trim().slice(0,limit);
}
export function safeHttpsUrl(value){
 try{const u=new URL(String(value||''));return u.protocol==='https:'&&!u.username&&!u.password?u.href:null}catch{return null}
}
const finiteNum=v=>{const n=Number(v);return Number.isFinite(n)?n:null};
export function validChart(raw){
 const kind=str(raw?.chart_kind);if(!CHART_KINDS.includes(kind))return null;
 const series=(Array.isArray(raw.series)?raw.series:[]).slice(0,6).map(s=>({
  label:sanitizeText(s?.label,120),
  points:(Array.isArray(s?.points)?s.points:[]).slice(0,24).map(pt=>({
   label:sanitizeText(pt?.label,120),value:finiteNum(pt?.value),
   date:/^\d{4}-\d{2}-\d{2}$/.test(String(pt?.date||''))?String(pt.date):null,
   product_id:pt?.product_id?String(pt.product_id):null}))
   .filter(pt=>pt.label&&pt.value!==null)})).filter(s=>s.label&&s.points.length);
 const points=series.flatMap(s=>s.points);
 if(!points.length)return null;
 if((kind==='bar'||kind==='spec')&&points.length<2)return null;
 if(kind==='radar'){
  if(series.length<2||series.some(s=>s.points.length<3))return null;
  const axes=series[0].points.map(p=>p.label).sort().join('|');
  if(series.some(s=>s.points.map(p=>p.label).sort().join('|')!==axes))return null;
  if(points.some(p=>p.value<0||p.value>100))return null;
 }
 if(kind==='line'){
  const dates=new Set(points.map(p=>p.date).filter(Boolean));
  if(points.length<2||dates.size<2||!str(raw.source))return null;
 }
 if(kind==='sentiment'){
  if(raw.review_gate?.summary_allowed!==true)return null;
  if(points.some(p=>p.value<0))return null;
 }
 return{type:'chart',chart_kind:kind,title:sanitizeText(raw.title,160)||'Chart',
  unit:sanitizeText(raw.unit,30),series,source:sanitizeText(raw.source,120),
  freshness:['historical','live','observed','unknown'].includes(raw.freshness)?raw.freshness:'unknown',
  note:sanitizeText(raw.note,300)};
}
export function plainTextFallback(components,message={}){
 const parts=[];const products=Array.isArray(message.products)?message.products:[];
 if(str(message.text))parts.push(sanitizeText(message.text,4000));
 for(const comp of components||[]){
  let text='';
  if(comp.type==='chart')text=[comp.title,...comp.series.flatMap(s=>s.points.map(p=>`- ${s.label}: ${p.label} = ${p.value}${comp.unit||''}`)),comp.note].filter(Boolean).join('\n');
  else if(comp.type==='data_table')text=[comp.title,...comp.rows.map(r=>Object.values(r.cells).join(' | '))].filter(Boolean).join('\n');
  else if(['product_cards','product_carousel','product_grid'].includes(comp.type))
   text=(comp.products||products).map((p,i)=>`${i+1}. ${productDisplay(p).title}${p.price!=null?' — ₹'+Number(p.price).toLocaleString('en-IN'):''}`).join('\n');
  else if(comp.type==='pros_cons')text=[comp.pros?.length?'Good points: '+comp.pros.join('; '):'',comp.cons?.length?'Watch out: '+comp.cons.join('; '):''].filter(Boolean).join('\n');
  else if(comp.type==='source_freshness')text=comp.sources.map(s=>`Source: ${s.label} (${s.freshness})${s.note?' — '+s.note:''}`).join('\n');
  else if(comp.type==='clarification')text=comp.question||'';
  else if(comp.type==='filter_form')text=comp.fields.map(f=>`${f.label}: ${(f.options||[]).join(', ')}`).join('\n');
  else if(comp.type==='variant_selector')text=comp.groups.map(g=>`${g.name}: ${g.options.join(', ')}`).join('\n');
  else if(comp.type==='image_gallery')text=comp.images.map(i=>i.alt||'Product photo').join('\n');
  else if(comp.type==='share_conversation')text=comp.share_url||'';
  else if(['text','markdown','empty_state','error_state'].includes(comp.type))text=message.text?'':(comp.content||'');
  else if(comp.type==='spec_table')text=comp.rows.map(r=>`${r.label}: ${r.value}`).join('\n');
  else if(comp.type==='comparison_table'&&comp.data?.rows)text=comp.data.rows.map(r=>`${r.label}: ${(r.values||[]).join(' | ')}`).join('\n');
  if(text&&!parts.includes(text))parts.push(text);
 }
 return parts.join('\n\n');
}
const INTERACTIVE=new Set(['budget_slider','category_selector','filter_chips','quick_replies','clarification','filter_form','variant_selector','share_conversation']);
const COMMERCE=new Set(['product_cards','product_carousel','product_grid','image_gallery','variant_selector','budget_slider','category_selector','filter_chips','filter_form','comparison_table','data_table','spec_table','chart','pros_cons','purchase_links']);
const GREETING_TYPES=new Set(['greeting','chitchat','help','small_talk']);
const str=v=>typeof v==='string'?v.trim():'';
export function normalizeOptions(raw,cap=8){
 const out=[],seen=new Set();
 for(const item of Array.isArray(raw)?raw:[]){
  const label=str(typeof item==='string'?item:item?.label??item?.name??item?.text);
  const value=str(typeof item==='string'?item:item?.value??item?.label??item?.name) || label;
  if(!label||label.length>120||seen.has(label.toLowerCase()))continue;
  seen.add(label.toLowerCase());out.push({label,value});
  if(out.length>=cap)break;
 }
 return out;
}
const validSlider=d=>d&&Number.isFinite(Number(d.min))&&Number.isFinite(Number(d.max))&&Number(d.max)>Number(d.min);
export function validateUiPlan(plan,message={},isLatest=true){
 if(!plan||typeof plan!=='object'||!Array.isArray(plan.components))return null;
 const greeting=GREETING_TYPES.has(str(plan.response_type).toLowerCase())||(Array.isArray(message.intents)&&message.intents.some(i=>GREETING_TYPES.has(str(i).toLowerCase())));
 const products=Array.isArray(message.products)?message.products.filter(p=>p&&p.id):[];
 const out=[],seen=new Set();
 for(const raw of plan.components){
  if(!raw||typeof raw!=='object')continue;
  const type=str(raw.type);
  if(!KNOWN_COMPONENTS.has(type)||seen.has(type))continue;
  if(greeting&&COMMERCE.has(type))continue;
  if(INTERACTIVE.has(type)&&!isLatest&&type!=='clarification')continue;
  let comp=null;
  if(type==='text'||type==='markdown'){
   const content=str(raw.text??raw.content??raw.markdown)||str(message.text);
   if(content)comp={type,content};
  }else if(type==='product_cards'){
   const ids=Array.isArray(raw.product_ids)?raw.product_ids.map(String):null;
   const list=ids?products.filter(p=>ids.includes(String(p.id))):products;
   if(list.length)comp={type,products:list.slice(0,20)};
  }else if(type==='budget_slider'){
   const data=validSlider(raw)?raw:message.budget_slider;
   if(validSlider(data))comp={type,data};
  }else if(type==='category_selector'){
   const options=normalizeOptions(raw.options??raw.categories??message.categories,12);
   if(options.length)comp={type,options};
  }else if(type==='filter_chips'){
   const options=normalizeOptions(raw.options??raw.chips??raw.filters,12);
   if(options.length)comp={type,options};
   else if(message.refinements&&isLatest)comp={type,refinements:message.refinements};
  }else if(type==='quick_replies'){
   const options=normalizeOptions(raw.options??raw.replies??raw.choices??message.choices,6);
   if(options.length)comp={type,options};
  }else if(type==='comparison_table'){
   const data=raw.comparison??message.comparison;
   if(data&&Array.isArray(data.products)&&data.products.length>=2&&Array.isArray(data.rows)&&data.rows.length)comp={type,data};
  }else if(type==='spec_table'){
   let rows=[];
   if(Array.isArray(raw.rows))rows=raw.rows.filter(r=>r&&str(r.label)).map(r=>({label:str(r.label),value:String(r.value??'Not recorded')}));
   else if(raw.specs&&typeof raw.specs==='object')rows=Object.entries(raw.specs).filter(([,v])=>v!=null&&v!=='').map(([k,v])=>({label:specLabel(k),value:specValue(k,v)||sanitizeText(v,160)}));
   else if(products.length===1&&products[0].specs)rows=readableSpecs(products[0].specs,12).map(line=>{const i=line.indexOf(': ');return{label:line.slice(0,i),value:line.slice(i+2)}});
   if(rows.length)comp={type,rows:rows.slice(0,30),title:sanitizeText(raw.title,120)||'Details'};
  }else if(type==='review_summary'){
   const data=raw.data??message.review_insights;
   if(data&&(data.message||data.intelligence||data.rating!=null))comp={type,data};
   else if(str(raw.text??raw.content))comp={type,text:str(raw.text??raw.content)};
  }else if(type==='clarification'){
   const src=raw.question||raw.options?raw:(typeof message.clarification==='object'?message.clarification:{question:message.clarification});
   const question=str(src?.question??src?.text);
   const options=isLatest?normalizeOptions(src?.options??src?.choices,6):[];
   if(question||options.length)comp={type,question,options};
  }else if(type==='empty_state'||type==='error_state'){
   const content=str(raw.text??raw.content??raw.message)||str(message.text);
   if(content)comp={type,content};
  }else if(type==='product_carousel'||type==='product_grid'){
   const ids=Array.isArray(raw.product_ids)?raw.product_ids.map(String):null;
   const list=ids?products.filter(p=>ids.includes(String(p.id))):products;
   if(list.length>=2)comp={type,products:list.slice(0,20),title:sanitizeText(raw.title,120)};
  }else if(type==='chart'){
   comp=validChart(raw);
  }else if(type==='data_table'){
   const columns=(Array.isArray(raw.columns)?raw.columns:[]).slice(0,12)
    .filter(c=>c&&str(c.key)).map(c=>({key:str(c.key),label:sanitizeText(c.label,80)||str(c.key),sortable:c.sortable!==false}));
   const keys=new Set(columns.map(c=>c.key));
   const rows=(Array.isArray(raw.rows)?raw.rows:[]).slice(0,50)
    .filter(r=>r&&r.cells&&typeof r.cells==='object')
    .map(r=>({cells:Object.fromEntries(Object.entries(r.cells).filter(([k])=>keys.has(k)).map(([k,v])=>[k,sanitizeText(v,160)]))}))
    .filter(r=>Object.keys(r.cells).length);
   if(columns.length&&rows.length)comp={type,title:sanitizeText(raw.title,120),columns,rows,
    sortable:raw.sortable!==false,filterable:raw.filterable!==false,
    sticky_first_column:raw.sticky_first_column!==false,
    highlight_differences:raw.highlight_differences!==false};
  }else if(type==='image_gallery'){
   const product=products.find(p=>String(p.id)===String(raw.product_id));
   const images=(Array.isArray(raw.images)?raw.images:[]).slice(0,12)
    .map(i=>({url:safeHttpsUrl(i?.url),alt:sanitizeText(i?.alt,160)}))
    .filter(i=>i.url);
   if(product&&images.length)comp={type,product,images,title:sanitizeText(raw.title,120)};
  }else if(type==='variant_selector'){
   const product=products.find(p=>String(p.id)===String(raw.product_id));
   const groups=(Array.isArray(raw.groups)?raw.groups:[]).slice(0,6)
    .map(g=>({name:sanitizeText(g?.name,60),options:normalizeOptions(g?.options,24).map(o=>o.label)}))
    .filter(g=>g.name&&g.options.length>=2);
   if(product&&groups.length&&isLatest)comp={type,product,groups,title:sanitizeText(raw.title,120)};
  }else if(type==='filter_form'){
   const fields=(Array.isArray(raw.fields)?raw.fields:[]).slice(0,8)
    .filter(f=>f&&str(f.name)&&['select','radio','checkbox','range','text'].includes(f.kind))
    .map(f=>({name:str(f.name),label:sanitizeText(f.label,80)||str(f.name),kind:f.kind,
     options:normalizeOptions(f.options,40).map(o=>o.label),
     min:finiteNum(f.min),max:finiteNum(f.max),value:f.value??null}))
    .filter(f=>!['select','radio','checkbox'].includes(f.kind)||f.options.length);
   if(fields.length&&isLatest)comp={type,fields,title:sanitizeText(raw.title,120),
    submit_label:sanitizeText(raw.submit_label,60)||'Show products'};
  }else if(type==='pros_cons'){
   const pros=(Array.isArray(raw.pros)?raw.pros:[]).slice(0,4).map(x=>sanitizeText(x,200)).filter(Boolean);
   const cons=(Array.isArray(raw.cons)?raw.cons:[]).slice(0,4).map(x=>sanitizeText(x,200)).filter(Boolean);
   if(pros.length||cons.length)comp={type,pros,cons,title:sanitizeText(raw.title,120)};
  }else if(type==='source_freshness'){
   const sources=(Array.isArray(raw.sources)?raw.sources:[]).slice(0,8)
    .filter(s=>s&&str(s.label)&&['historical','live','observed','unknown'].includes(s.freshness))
    .map(s=>({label:sanitizeText(s.label,120),freshness:s.freshness,url:safeHttpsUrl(s.url),note:sanitizeText(s.note,200)}));
   if(sources.length)comp={type,sources,title:sanitizeText(raw.title,120)};
  }else if(type==='share_conversation'){
   const shareUrl=safeHttpsUrl(raw.share_url);
   let actions=(Array.isArray(raw.actions)?raw.actions:[]).filter(a=>['copy_text','copy_link','native_share','download_text'].includes(a));
   if(!shareUrl)actions=actions.filter(a=>a!=='copy_link');
   if(actions.length&&isLatest)comp={type,actions:[...new Set(actions)],share_url:shareUrl,title:sanitizeText(raw.title,80)};
  }else if(type==='purchase_links'){
   if(message.purchase)comp={type,purchase:message.purchase};
   else{
    const links=(Array.isArray(raw.links)?raw.links:[]).filter(l=>{try{const u=new URL(l?.url);return u.protocol==='https:'&&!u.username&&!u.password}catch{return false}}).map(l=>({label:str(l.label)||'View product',url:new URL(l.url).href,retailer:str(l.retailer)}));
    if(links.length)comp={type,links:links.slice(0,6)};
   }
  }
  if(comp){seen.add(type);out.push(comp)}
 }
 // Identical text+markdown is one answer, not two.
 const texts=out.filter(c=>c.type==='text'||c.type==='markdown');
 if(texts.length===2&&texts[0].content===texts[1].content)out.splice(out.indexOf(texts[1]),1);
 // Never lose the answer itself because the plan omitted a text component.
 if(!out.some(c=>['text','markdown','empty_state','error_state'].includes(c.type))&&str(message.text))out.unshift({type:'text',content:str(message.text)});
 return out;
}
/* Safe markdown subset -> block/token tree. Renderer builds DOM with
   textContent only; raw HTML in LLM text stays inert literal text. */
export function parseInline(text){
 const tokens=[];let rest=String(text);
 const pattern=/(\*\*([^*]+)\*\*)|(\*([^*\n]+)\*)|(`([^`\n]+)`)|(\[([^\]]+)\]\((https:\/\/[^\s)]+)\))/;
 while(rest){
  const m=rest.match(pattern);
  if(!m){tokens.push({kind:'text',text:rest});break}
  if(m.index>0)tokens.push({kind:'text',text:rest.slice(0,m.index)});
  if(m[2])tokens.push({kind:'strong',text:m[2]});
  else if(m[4])tokens.push({kind:'em',text:m[4]});
  else if(m[6])tokens.push({kind:'code',text:m[6]});
  else if(m[8])tokens.push({kind:'link',text:m[8],href:m[9]});
  rest=rest.slice(m.index+m[0].length);
 }
 return tokens;
}
const splitRow=line=>line.trim().replace(/^\||\|$/g,'').split('|').map(c=>c.trim());
const isTableSep=line=>/^\s*\|?[\s:|-]+\|?\s*$/.test(line)&&line.includes('-')&&line.includes('|');
export function parseMarkdown(text){
 const blocks=[];let list=null,quote=null;
 const flush=()=>{if(list){blocks.push(list);list=null}if(quote){blocks.push(quote);quote=null}};
 const lines=String(text||'').split('\n');
 for(let i=0;i<lines.length;i++){
  const line=lines[i];
  // Pipe table: header row followed by a --- separator row. Cells stay
  // inert tokens; a malformed table falls back to plain paragraphs.
  if(line.includes('|')&&i+1<lines.length&&isTableSep(lines[i+1])){
   const head=splitRow(line);flush();const rows=[];i+=2;
   while(i<lines.length&&lines[i].includes('|')&&lines[i].trim()){const cells=splitRow(lines[i]);rows.push(head.map((_,c)=>parseInline(cells[c]||'')));i++}
   i--;blocks.push({kind:'table',head:head.map(h=>parseInline(h)),rows});continue;
  }
  const heading=line.match(/^(#{1,3})\s+(.+)/),bullet=line.match(/^\s*[-*]\s+(.+)/),numbered=line.match(/^\s*\d+[.)]\s+(.+)/),quoted=line.match(/^>\s?(.*)/);
  if(quoted){if(list){blocks.push(list);list=null}if(!quote)quote={kind:'quote',items:[]};if(quoted[1].trim())quote.items.push(parseInline(quoted[1].trim()))}
  else if(heading){flush();blocks.push({kind:'heading',level:heading[1].length,tokens:parseInline(heading[2])})}
  else if(bullet||numbered){if(quote){blocks.push(quote);quote=null}const ordered=Boolean(numbered);if(!list||list.ordered!==ordered){flush();list={kind:'list',ordered,items:[]}}list.items.push(parseInline((bullet||numbered)[1]))}
  else if(line.trim()){flush();blocks.push({kind:'paragraph',tokens:parseInline(line.trim())})}
  else flush();
 }
 flush();return blocks;
}
/* Wishlist / recently-viewed list logic (pure). */
export function snapBudgetValue(value,min,max){
 const lo=Number(min),hi=Number(max),v=Number(value);
 if(!Number.isFinite(v))return lo;
 if(v<=lo)return lo;if(v>=hi)return hi;
 const span=hi-lo,step=span<=2000?50:span<=10000?100:span<=50000?500:span<=200000?1000:5000;
 return Math.max(lo,Math.min(hi,Math.round(v/step)*step));
}
export function sheetDragDecision({offset=0,velocity=0,expanded=false}={}){
 if(expanded)return offset>110||(offset>28&&velocity>0.55)?'collapse':'stay';
 return offset<-50||(offset<-18&&velocity<-0.55)?'expand':'stay';
}
export const toggleSaved=(list,p)=>list.some(x=>x.id===p.id)?list.filter(x=>x.id!==p.id):[p,...list].slice(0,100);
// Revert this product alone; later changes to other products must survive.
export function rollbackSavedMembership(list,previous,productId){
 const original=previous.find(x=>String(x.id)===String(productId));
 const remaining=list.filter(x=>String(x.id)!==String(productId));
 if(!original)return remaining;
 const index=previous.findIndex(x=>String(x.id)===String(productId));
 remaining.splice(Math.min(index,remaining.length),0,original);
 return remaining.slice(0,100);
}
export const pushRecent=(list,p,cap=100)=>[p,...list.filter(x=>x.id!==p.id)].slice(0,cap);
/* Auto-scroll only when the reader is already near the bottom. */
export const isNearBottom=({scrollTop,scrollHeight,clientHeight},threshold=160)=>scrollHeight-scrollTop-clientHeight<=threshold;
/* ---- Homepage / catalog helpers (pure; unit-tested) ---- */
/** Popular starter queries derived only from categories the API reports,
    largest first; categories with no records never produce a query. */
export function popularQueries(categories,cap=6){
 return (Array.isArray(categories)?categories:[])
  .filter(c=>c&&typeof c.name==='string'&&c.name.trim()&&Number(c.count)>0)
  .slice().sort((a,b)=>Number(b.count)-Number(a.count)).slice(0,cap)
  .map(c=>({label:'Best '+c.name.toLowerCase()+' for my budget',value:'Show me '+c.name+'. Ask my budget first.',category:c.name,count:Number(c.count)}));
}
/** Honest price provenance label: only an explicit live flag may say live. */
export const priceKindLabel=p=>p&&(p.price_kind==='live'||p.live_price===true)?'Live price — check at checkout':'Old saved (historical) price';
/* ---- Plain-language helpers (mirror backend/plain_language.py) ----
   Readable spec names/values and jargon-free text for anything the
   frontend renders itself. Raw keys and IDs never reach the user. */
const SPEC_LABELS={ram_gb:'RAM',ram:'RAM',storage_gb:'Storage',storage:'Storage',battery_mah:'Battery',battery:'Battery',battery_info:'Battery',battery_life_h:'Battery life',screen_inches:'Screen size',display:'Screen',display_type:'Screen type',resolution:'Screen clarity',refresh_rate_hz:'Refresh rate',processor:'Processor',cpu_name:'Processor',chipset:'Processor',gpu_name:'Graphics',graphics_card:'Graphics',weight_kg:'Weight',camera:'Camera',rear_camera_mp:'Rear camera',front_camera_mp:'Front camera',charging_w:'Charging',network:'Network',sim:'SIM',connectivity:'Connection',connection_type:'Connection',noise_cancellation:'Noise cancellation',operating_system:'Operating system',colour:'Colour',color:'Colour',size:'Size',size_system:'Size type',material:'Material',pattern:'Pattern',gender:'For',fit:'Fit',occasion:'Occasion',watch_type:'Watch type',skin_type:'Skin type',pack_size:'Pack size',capacity_l:'Capacity',net_weight_g:'Net weight',quantity_ml:'Quantity',catalog_category:'Category',product_type:'Type',warranty:'Warranty',ports:'Ports',smart_tv:'Smart TV',storage_type:'Storage type',use_case:'Good for',review_count:'Number of reviews'};
export function specLabel(key){
 const k=String(key||'').trim().toLowerCase();
 if(SPEC_LABELS[k])return SPEC_LABELS[k];
 const words=k.split(/[_\s]+/).filter(w=>w&&w!=='gb'&&w!=='mah');
 return words.map(w=>['ram','cpu','gpu','usb','tv'].includes(w)?w.toUpperCase():w[0].toUpperCase()+w.slice(1)).join(' ')||'Detail';
}
const SPEC_UNITS={ram_gb:'GB',storage_gb:'GB',battery_mah:'mAh',screen_inches:'inch',refresh_rate_hz:'Hz',weight_kg:'kg',rear_camera_mp:'MP',front_camera_mp:'MP',charging_w:'W',battery_life_h:'hours',capacity_l:'litres',net_weight_g:'g',quantity_ml:'ml'};
export function specValue(key,value){
 const text=String(value??'').replace(/\s+/g,' ').trim();
 if(!text||['unknown','not recorded','none','null','n/a','-'].includes(text.toLowerCase()))return'';
 const unit=SPEC_UNITS[String(key||'').toLowerCase()];
 if(unit&&/^\d[\d,]*(\.\d+)?$/.test(text)){const n=Number(text.replaceAll(',',''));return (Number.isInteger(n)?n.toLocaleString('en-IN'):n)+' '+unit}
 return text;
}
const SKIP_SPEC_KEYS=new Set(['id','product_id','sku','dataset','source','source_url','product_url','image','images','fingerprint','external_id','snapshot','license','price_kind','currency','category']);
export function readableSpecs(specs,limit=4){
 if(!specs||typeof specs!=='object')return[];
 const order=['ram_gb','storage_gb','processor','cpu_name','battery_mah','screen_inches','display_type','refresh_rate_hz','camera','rear_camera_mp','network','colour','color','size','material','weight_kg','connectivity','noise_cancellation'];
 const keys=[...order.filter(k=>k in specs),...Object.keys(specs).filter(k=>!order.includes(k))];
 const out=[],seen=new Set();
 for(const key of keys){
  if(SKIP_SPEC_KEYS.has(String(key).toLowerCase()))continue;
  const label=specLabel(key);let value=specValue(key,specs[key]);
  if(!value||seen.has(label)||/\b[0-9a-f]{24}\b/i.test(value))continue;
  if(value.length>60)value=value.slice(0,57).trimEnd()+'…';
  seen.add(label);out.push(label+': '+value);
  if(out.length>=limit)break;
 }
 return out;
}
const JARGON_SWAPS=[[/historical dataset prices?/gi,'old saved (historical) price'],[/historical catalog prices?/gi,'old saved (historical) price'],[/recorded catalog/gi,'saved list'],[/catalog records?/gi,'saved products'],[/documented attributes?/gi,'saved details'],[/recorded price/gi,'saved price'],[/recorded rating/gi,'saved rating'],[/specifications?/gi,'details'],[/attributes?/gi,'details'],[/shortlist/gi,'list'],[/implausible/gi,'looks wrong'],[/insufficient (?:review )?evidence/gi,'not enough reviews'],[/authorized (?:live )?(?:retailer )?feed/gi,'live shop connection'],[/dataset/gi,'saved list'],[/recorded/gi,'saved'],[/documented/gi,'saved']];
export function plainText(text){
 let out=String(text||'').replace(/\b(?:[0-9a-f]{24}|[0-9a-f]{8}-[0-9a-f-]{27,})\b/gi,'');
 for(const[pattern,replacement]of JARGON_SWAPS)out=out.replace(pattern,replacement);
 out=out.replace(/\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b/g,m=>specLabel(m));
 return out.replace(/; /g,'. ').replace(/[ \t]{2,}/g,' ').trim();
}
export const JARGON_BLOCKLIST=['historical dataset','dataset-backed','recorded catalog','documented attributes','evidence-based','value proxy','rating reliability','specification unknown','minimum not established','implausible','shortlist','insufficient evidence','authorized feed','blocked_by_authorization','historical_catalog','score_breakdown','validated catalog','exact sku','embeddings','consented memory','memory consent','personal ranking'];
export function readabilityIssues(text,maxWords=22){
 const raw=String(text||''),low=raw.toLowerCase(),issues=[];
 for(const term of JARGON_BLOCKLIST)if(low.includes(term))issues.push('jargon: '+term);
 const snake=raw.match(/\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b/);if(snake)issues.push('raw key: '+snake[0]);
 if(/\b[0-9a-f]{24}\b/i.test(raw))issues.push('raw id');
 for(const line of raw.split('\n')){
  const clean=line.trim().replace(/^•\s*/,'').replace(/^[^:]{2,30}:\s+/,'');
  for(const sentence of clean.split(/(?<=[.!?।])\s+/)){
   const words=sentence.trim().split(/\s+/).filter(Boolean).length;
   if(words>maxWords)issues.push('long sentence ('+words+' words): '+sentence.slice(0,80));
  }
 }
 return issues;
}
/** Rows whose recorded values actually differ across the shown columns. */
export function differingRows(rows,shown){
 return (Array.isArray(rows)?rows:[]).map(row=>{
  const values=(shown||[]).map(i=>row.values?.[i]).filter(v=>v!==undefined&&v!=='Not recorded');
  return new Set(values).size>1;
 });
}
/** Clamp a compare shortlist to the supported 2–4 product table. */
export const MAX_COMPARE=4;
export const canAddCompare=(selected,p)=>selected.some(x=>x.id===p.id)||selected.length<MAX_COMPARE;

/* ---- Gap-audit helpers (pure; unit-tested) ---- */
/** Honest upload validation shared by picker, drag-drop and paste.
    Only the image-search API exists; there is no generic document upload. */
export const IMAGE_UPLOAD={types:['image/png','image/jpeg','image/webp'],maxBytes:2000000};
export function validateUpload(file,{types=IMAGE_UPLOAD.types,maxBytes=IMAGE_UPLOAD.maxBytes}={}){
 if(!file)return{ok:false,error:'Choose a PNG, JPEG or WebP image first.'};
 if(!types.includes(file.type))return{ok:false,error:'That file type is not supported. Use a PNG, JPEG or WebP image — documents and PDFs cannot be uploaded.'};
 if(!file.size)return{ok:false,error:'That file is empty. Choose another image.'};
 if(file.size>maxBytes)return{ok:false,error:'That image is '+(file.size/1000000).toFixed(1)+' MB — the limit is '+(maxBytes/1000000)+' MB. Choose a smaller image.'};
 return{ok:true,error:''};
}
/** Message-list windowing (virtualization-lite): render only the latest
    window; earlier messages stay in storage and load on demand. */
export const MESSAGE_WINDOW=24;
export function messageWindow(total,shown=MESSAGE_WINDOW){
 const t=Math.max(0,total|0),s=Math.min(t,Math.max(MESSAGE_WINDOW,shown|0));
 return{start:t-s,hidden:t-s,shown:s};
}
/** Dedupe/cap real server status steps for the streaming indicator. */
export function nextStatusSteps(steps,message,cap=6){
 const text=String(message||'').trim();if(!text)return steps||[];
 const out=[...(steps||[])];if(out[out.length-1]!==text)out.push(text);
 return out.slice(-cap);
}
/** Data-backed suggested follow-ups only: derived from products/counts
    actually in the message, never invented offers. Empty when the backend
    already supplied choices/clarification or there is nothing to act on. */
export function suggestedFollowups(m){
 if(!m||m.error||m.stopped||m.authRequired)return[];
 const products=Array.isArray(m.products)?m.products:[];
 const hasChoices=(Array.isArray(m.choices)&&m.choices.length)||m.clarification;
 if(hasChoices||!products.length)return[];
 const out=[];
 if(products.length>=2)out.push({label:'Compare the top two',value:'Compare the top two products'});
 out.push({label:'Show cheaper options',value:'Show cheaper options'});
 if(Number(m.matching_count)>products.length)out.push({label:'Show five more',value:'Show five more products'});
 out.push({label:'Why these?',value:'Why did you recommend these?'});
 return out.slice(0,4);
}
/** Catalog filter <-> URL sync (shareable, restorable deep links). */
export const CATALOG_PARAMS=['cq','category','brand','budget','min_rating','sort'];
export function parseCatalogParams(search){
 const q=new URLSearchParams(String(search||'').replace(/^\?/,''));const out={};
 for(const k of CATALOG_PARAMS){const v=q.get(k);if(v)out[k]=v.slice(0,150)}
 if(out.budget&&(!Number.isFinite(Number(out.budget))||Number(out.budget)<1))delete out.budget;
 if(out.min_rating&&!['3','4','4.5'].includes(out.min_rating))delete out.min_rating;
 if(out.sort&&!['recommended','price_asc','price_desc','rating','reviews'].includes(out.sort))delete out.sort;
 return out;
}
export function catalogParamsQuery(filters){
 const q=new URLSearchParams();
 for(const k of CATALOG_PARAMS){const v=filters?.[k];if(v!==undefined&&v!==null&&String(v).trim()&&!(k==='sort'&&v==='recommended'))q.set(k,String(v).trim())}
 return q.toString();
}
/** Comparison table as copyable markdown; optionally differences only. */
export function comparisonMarkdown(data,shown,diffOnly=false){
 const idx=(shown?.length?shown:(data?.products||[]).map((_,i)=>i)).filter(i=>data?.products?.[i]);
 if(idx.length<2)return'';
 const esc=v=>String(v??'Not recorded').replaceAll('|','\\|').replaceAll('\n',' ');
 const differs=differingRows(data.rows,idx);
 const lines=['| Detail | '+idx.map(i=>esc(productDisplay(data.products[i]).title)).join(' | ')+' |','|---|'+idx.map(()=>'---').join('|')+'|'];
 (data.rows||[]).forEach((row,ri)=>{if(diffOnly&&!differs[ri])return;lines.push('| '+esc(row.label)+' | '+idx.map(i=>esc(row.values?.[i])).join(' | ')+' |')});
 return lines.join('\n');
}
/** Bounded toast queue: newest replaces duplicates, cap prevents pile-up. */
export function enqueueToast(queue,text,cap=3){
 const t=String(text||'').trim();if(!t)return queue||[];
 return[...(queue||[]).filter(x=>x!==t),t].slice(-cap);
}

/* ---- Premium-site-audit helpers (pure; unit-tested) ---- */
/** Eased integer for count-up/down; progress is clamped, ends exact. */
export function easedCount(from,to,progress){
 const p=Math.min(1,Math.max(0,Number(progress)||0));
 const a=Number(from)||0,b=Number(to)||0;
 return Math.round(a+(b-a)*(1-(1-p)**3));
}
/** Undo a clear/remove: restored items first, anything added meanwhile
    kept, duplicates by id dropped, capped like the saved/recent lists. */
export function restoreList(current,restored,cap=100){
 const keep=(Array.isArray(restored)?restored:[]).slice();
 const ids=new Set(keep.map(x=>x?.id));
 for(const item of Array.isArray(current)?current:[])if(!ids.has(item?.id))keep.push(item);
 return keep.slice(0,cap);
}
/** View transitions only when supported, visible and motion is allowed. */
export const shouldViewTransition=({supported,reduced,hidden}={})=>Boolean(supported&&!reduced&&!hidden);
/** True when a dialog click landed on the backdrop, outside its box. */
export function isBackdropClick(rect,x,y){
 if(!rect)return false;
 return x<rect.left||x>rect.right||y<rect.top||y>rect.bottom;
}
