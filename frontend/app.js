import {createShoppingUI} from './shopping-ui.js';
import {icon,hydrateIcons} from './icons.js';
import {animate} from 'motion/mini';
import '@fontsource-variable/nunito-sans';
const $=id=>document.getElementById(id);
const read=(k,d)=>{try{return JSON.parse(localStorage.getItem(k))??d}catch{return d}};
let sessions=read('ssSessions',[]),saved=read('ssSaved',[]),profile=read('ssProfile',{}),active=null,selected=[],busy=false;
const money=(n,currency='INR')=>{try{return new Intl.NumberFormat('en-IN',{style:'currency',currency,maximumFractionDigits:2}).format(Number(n))}catch{return String(currency)+' '+Number(n).toLocaleString('en-IN')}};
const el=(tag,cls,txt)=>{const a=document.createElement(tag);if(cls)a.className=cls;if(txt!==undefined)a.textContent=txt;return a};
const btn=(txt,fn,cls)=>{const a=el('button',cls,txt);a.type='button';a.onclick=fn;return a};
const API_BASE=(import.meta.env?.VITE_API_BASE||'').replace(/\/$/,'');
let authClient=null,user=null,syncTimer=null,syncQueue=Promise.resolve(),syncGeneration=0;
let accountNotice='',categories=[];
hydrateIcons();
if(!matchMedia('(prefers-reduced-motion: reduce)').matches)animate('.welcome-art img',{opacity:[0,1],transform:['translateY(9px) scale(.94)','translateY(0) scale(1)']},{duration:.55,ease:'easeOut'});
const workspaceData=()=>({sessions:sessions.slice(0,30).map(s=>({...s,messages:s.messages.slice(-40)})),saved:saved.slice(0,100),profile});
const store=()=>{
 if(!user){localStorage.setItem('ssSessions',JSON.stringify(sessions.slice(0,30)));localStorage.setItem('ssSaved',JSON.stringify(saved));localStorage.setItem('ssProfile',JSON.stringify(profile));return}
 clearTimeout(syncTimer);const generation=syncGeneration;
 $('syncStatus').textContent='Saving to cloud…';
 syncTimer=setTimeout(()=>{const payload=workspaceData();syncQueue=syncQueue.catch(()=>{}).then(async()=>{
   if(generation!==syncGeneration||!user)return;
   await api('/api/workspace',payload,'PUT');
   if(generation===syncGeneration)$('syncStatus').textContent='Cloud memory synced';
 }).catch(()=>{if(generation===syncGeneration)$('syncStatus').textContent='Cloud sync failed — try again'})},200)
};
async function api(path,body,method){
 const headers={};if(body!==undefined)headers['Content-Type']='application/json';
 if(user&&authClient&&['/api/chat','/api/workspace','/api/compare'].includes(path)){
  const {data,error}=await authClient.token();if(error||!data?.token)throw Error('Sign in again to refresh your session');headers.Authorization='Bearer '+data.token;
 }
 const r=await fetch(API_BASE+path,{method:method||(body===undefined?'GET':'POST'),headers,body:body===undefined?undefined:JSON.stringify(body)});
 const data=await r.json().catch(()=>({}));
 if(!r.ok)throw Error(typeof data.detail==='string'?data.detail:'Request failed ('+r.status+')');return data;
}
async function loadAccount(){
 if(!authClient)return false;
 const {data}=await authClient.getSession();
 if(!data?.user?.emailVerified)return false;
 user=data.user;syncGeneration++;
 try{
  const remote=await api('/api/workspace');const d=remote.data;
  sessions=Array.isArray(d.sessions)?d.sessions:[];saved=Array.isArray(d.saved)?d.saved:[];profile=d.profile||{};
  $('accountName').textContent=user.name||user.email;$('syncStatus').textContent='Cloud memory synced';active=null;selected=[];newChat();return true;
 }catch(e){user=null;syncGeneration++;throw e}
}
async function signOut(){
 clearTimeout(syncTimer);syncGeneration++;await syncQueue.catch(()=>{});
 await authClient.signOut();user=null;sessions=read('ssSessions',[]);saved=read('ssSaved',[]);profile=read('ssProfile',{});active=null;selected=[];
 $('accountName').textContent='Guest workspace';$('syncStatus').textContent='Saved on this device';$('modal').close();newChat();
}
function account(mode='signin',email='',notice=''){
 if(busy)return;
 if(user){modal('Your account',[el('p','',user.email),el('p','subtle','Your conversations, preferences and saved products are stored in your private cloud workspace.'),btn('Save to cloud now',()=>store(),'action'),btn('Sign out',()=>signOut().catch(e=>account('signin','',e.message)),'action')]);return}
 if(!authClient){modal('Account unavailable',[el('p','subtle','The account service is still connecting. Guest catalog chat remains available.')]);return}
 const form=el('form','auth-form'),msg=el('p','subtle',notice);
 const field=(name,label,type,value='')=>{const l=el('label','',label),i=el('input');i.name=name;i.type=type;i.required=true;i.value=value;if(type==='password'){i.minLength=10;i.autocomplete=mode==='signin'?'current-password':'new-password'}if(name==='otp'){i.inputMode='numeric';i.autocomplete='one-time-code';i.maxLength=8}l.append(i);form.append(l);return i};
 if(mode==='signup')field('name','Name','text');
 field('email','Email','email',email);
 if(mode==='verify')field('otp','Email verification code','text');
 else if(mode==='reset')field('otp','Password reset code','text');
 if(mode!=='verify'&&mode!=='forgot')field('password',mode==='reset'?'New password':'Password','password');
 const submit=el('button','action',mode==='signup'?'Create account':mode==='verify'?'Verify email':mode==='forgot'?'Send reset code':mode==='reset'?'Reset password':'Sign in');submit.type='submit';form.append(submit,msg);
 form.onsubmit=async e=>{e.preventDefault();submit.disabled=true;msg.textContent='Please wait…';const v=Object.fromEntries(new FormData(form));
 try{
  if(mode==='signup'){const r=await authClient.signUp.email({name:v.name,email:v.email,password:v.password});if(r.error)throw Error(r.error.message);account('verify',v.email,'Check your inbox for the verification code.');return}
  if(mode==='verify'){const r=await authClient.emailOtp.verifyEmail({email:v.email,otp:v.otp});if(r.error)throw Error(r.error.message);if(await loadAccount()){$('modal').close();return}account('signin',v.email,'Email verified. Sign in to your workspace.');return}
  if(mode==='forgot'){const r=await authClient.emailOtp.requestPasswordReset({email:v.email});if(r.error)throw Error(r.error.message);account('reset',v.email,'Check your inbox for the reset code.');return}
  if(mode==='reset'){const r=await authClient.emailOtp.resetPassword({email:v.email,otp:v.otp,password:v.password});if(r.error)throw Error(r.error.message);account('signin',v.email,'Password reset. Sign in.');return}
  const r=await authClient.signIn.email({email:v.email,password:v.password});
  if(r.error){if(r.error.code==='EMAIL_NOT_VERIFIED'||/verif/i.test(r.error.message||'')){account('verify',v.email,'Verify your email before signing in.');return}throw Error(r.error.message||'Sign-in failed')}
  if(await loadAccount()){$('modal').close();return}account('verify',v.email,'Please verify your email.');
 }catch(err){msg.textContent=err.message||'Account request failed'}finally{submit.disabled=false}};
 const links=el('div','chips');
 if(mode==='verify')links.append(btn('Resend code',async()=>{try{const v=form.elements.email.value;const r=await authClient.emailOtp.sendVerificationOtp({email:v,type:'email-verification'});msg.textContent=r.error?.message||'Code sent. Check your email.'}catch(e){msg.textContent=e.message}},'choice'));
 if(mode==='signin')links.append(btn('Create an account',()=>account('signup'),'choice'),btn('Forgot password',()=>account('forgot'),'choice'));
 else links.append(btn('Back to sign in',()=>account('signin',email),'choice'));
 modal(mode==='signup'?'Create a ShopSmart account':mode==='verify'?'Verify your email':mode==='forgot'||mode==='reset'?'Reset your password':'Sign in to ShopSmart AI',[el('p','subtle','Verified accounts get Groq-powered preference extraction and private cloud memory. Guest chats stay on this device.'),form,links])
}
$('account').onclick=()=>account();
$('lang').value=read('ssLanguage','auto');$('lang').onchange=()=>localStorage.setItem('ssLanguage',JSON.stringify($('lang').value));
async function initAuth(){try{const c=await api('/api/config');if(!c.auth_url)return;const {createAuthClient}=await import('@neon/auth');authClient=createAuthClient(c.auth_url);await loadAccount()}catch(e){$('syncStatus').textContent='Guest mode • account not connected'}}
function newChat(){if(busy)return;active={id:crypto.randomUUID(),title:'New chat',messages:[],preferences:{...profile}};selected=[];render();closeDrawers();if(matchMedia('(pointer:fine)').matches)$('input').focus()}
function addSession(){if(!sessions.some(s=>s.id===active.id))sessions.unshift(active);store()}
function history(){const q=$('historySearch').value.toLowerCase();$('history').replaceChildren(...sessions.filter(s=>s.title.toLowerCase().includes(q)).map(s=>btn(s.title,()=>{if(busy)return;active=s;selected=[];render();closeDrawers()},'history-item '+(active===s?'active':''))))}
const shoppingUI=createShoppingUI({el,btn,api,money,send,modal,icon});
function card(p){
 const a=el('article','product min-w-0');a.append(shoppingUI.productImage(p),el('small','subtle',[p.category,p.product_type&&p.product_type!==p.category?p.product_type:null].filter(Boolean).join(' / ')),el('h3','',p.name));
 if(p.brand||p.model)a.append(el('div','subtle',[p.brand,p.model].filter(Boolean).join(' · ')));
 if(p.labels?.length){const labels=el('div','recommendation-labels');p.labels.forEach(x=>labels.append(el('span','rec-label',x)));a.append(labels)}
 const price=el('div','price-row');price.append(el('strong','price',money(p.price,p.currency)));if(p.original_price!=null&&p.original_price>p.price)price.append(el('s','subtle',money(p.original_price,p.currency)));if(p.discount!=null)price.append(el('span','rec-label',p.discount+'% off'));a.append(price,el('div','subtle','Recorded price • '+(p.snapshot||'Date unknown')));
 a.append(el('div','rating-line',p.rating!=null?'★ '+p.rating+'/5 · '+(p.review_count!=null?p.review_count+' reviews':'Review count not recorded'):'Rating not recorded'));
 const specs=Object.entries(p.specs||{}).filter(([,v])=>v).slice(0,5);
 if(specs.length)a.append(el('div','spec',specs.map(([k,v])=>k.replaceAll('_',' ')+': '+v).join(' • ')));
 if(p.reason)a.append(el('p','reason',p.reason));if(p.score!=null)a.append(el('span','subtle','Match score '+p.score+'/100'));
 if(p.matched?.length)a.append(el('div','matched','Recorded match: '+p.matched.join(', ')));
 if(p.unknown?.length)a.append(el('div','unknown','Not established: '+p.unknown.join(', ')));
 function sourceLink(url,label,host){try{const u=new URL(url);if(u.protocol!=='https:'||u.username||u.password||host&&u.hostname!==host)return;const link=el('a','source',label);link.href=u.href;link.target='_blank';link.rel='noopener noreferrer';a.append(link)}catch{}}
 sourceLink(p.source,'View Kaggle source','www.kaggle.com');
 if(p.product_url)sourceLink(p.product_url,'View recorded product link');
 const actions=el('div','product-actions');
 const saveButton=btn('',()=>{saved=saved.some(x=>x.id===p.id)?saved.filter(x=>x.id!==p.id):[p,...saved];store();updateActions();render(false);if(modalMode==='saved')showSaved()});
 const compareButton=btn('',()=>{if(selected.some(x=>x.id===p.id))selected=selected.filter(x=>x.id!==p.id);else if(selected.length<5)selected.push(p);updateActions();render(false);if(modalMode==='saved')showSaved()});
 function updateActions(){const isSaved=saved.some(x=>x.id===p.id),isSelected=selected.some(x=>x.id===p.id);saveButton.replaceChildren(icon(isSaved?'check':'heart'),document.createTextNode(isSaved?'Saved':'Save'));saveButton.setAttribute('aria-pressed',String(isSaved));compareButton.replaceChildren(icon(isSelected?'check':'compare'),document.createTextNode(isSelected?'Selected':'Compare'));compareButton.setAttribute('aria-pressed',String(isSelected));compareButton.disabled=!isSelected&&selected.length>=5;compareButton.classList.toggle('selected',isSelected)}
 updateActions();actions.append(btn('View details',()=>shoppingUI.openDetails(p)),saveButton,compareButton);a.append(actions);return a
}
function showTable(data){const section=el('section','comparison-section');section.append(el('h3','','Compare your shortlist'));const wrap=el('div','comparison');wrap.tabIndex=0;wrap.setAttribute('aria-label','Scroll to compare product details');const table=el('table'),head=el('tr');head.append(el('th','','Specification'),...data.products.map(p=>{const th=el('th');th.append(shoppingUI.productImage(p,true),el('span','',p.name));return th}));table.append(head);data.rows.forEach(row=>{const tr=el('tr');tr.append(el('th','',row.label),...row.values.map(v=>el('td',new Set(row.values.filter(x=>x!=='Not recorded')).size>1&&v!=='Not recorded'?'different':'',v)));table.append(tr)});wrap.append(table);section.append(wrap,el('p','subtle',data.note));return section}
function render(scroll=true){history();const list=$('messages');list.replaceChildren();let empty=!active?.messages.length;$('welcome').hidden=!empty;$('prompts').hidden=!empty;document.querySelector('main').classList.toggle('welcome-mode',empty);(active?.messages||[]).forEach((m,index)=>{const outer=el('div','message '+m.role);if(m.role==='user')outer.textContent=m.text;else{const avatar=el('img','botmark');avatar.src='./shopsmart.svg';avatar.alt='';avatar.width=34;avatar.height=34;outer.append(avatar);const r=el('div','response');r.append(el('p','reply-text',m.text));if(m.provider){const mode=m.mode==='research'?'Web research · ':m.mode==='catalog'?'Catalog · ':'';r.append(el('p','subtle',mode+m.provider))}if(m.sources?.length){const group=el('section','web-sources');group.append(el('h4','','Web sources'));m.sources.forEach((source,i)=>{try{const u=new URL(source.url);if(u.protocol!=='https:'||u.username||u.password)return;const item=el('div','web-source');const a=el('a','source','['+(i+1)+'] '+source.title);a.href=u.href;a.target='_blank';a.rel='noopener noreferrer';item.append(a,el('small','subtle',source.domain||u.hostname),el('p','subtle',source.snippet));group.append(item)}catch{}});r.append(group)}if(m.choices?.length){const g=el('div','chips');m.choices.forEach(c=>g.append(btn(c,()=>send(c),'choice')));r.append(g)}if(m.budget_slider && index===active.messages.length-1)r.append(shoppingUI.budgetSlider(m.budget_slider,busy));if(m.products?.length){const g=el('div','results');m.products.forEach(p=>g.append(card(p)));r.append(g)}if(m.comparison)r.append(showTable(m.comparison));if(m.conclusion){const verdict=el('section','recommendation-conclusion');verdict.append(el('h3','','ShopSmart’s recommendation'),el('p','',m.conclusion));r.append(verdict)}if(m.refinements&&index===active.messages.length-1){r.append(shoppingUI.refinements(m.refinements,busy));if(m.matching_count>m.products?.length)r.append(btn('Show five more',()=>send('Show five more products'),'choice'))}outer.append(r)}list.append(outer)});if(busy)list.append(el('p','subtle','ShopSmart is thinking…'));const p=active?.preferences||profile;const lines=Object.entries({Category:p.category,Budget:p.budget?money(p.budget):p.budget_answered?'No limit':null,Use:p.use_case,Priorities:p.priorities?.join(', '),Brand:p.brand,Product:p.product_type}).filter(([,v])=>v);$('prefList').replaceChildren(...(lines.length?lines.map(([k,v])=>{let l=el('div','pref-line');l.append(el('span','',k),el('strong','',v));return l}):[el('p','subtle','Your requirements will appear as we talk.')]));$('shortlist').replaceChildren(...(selected.length?selected.map(p=>{let r=el('div','short',p.name);const remove=btn('',()=>{selected=selected.filter(x=>x.id!==p.id);render(false)});remove.append(icon('x'));remove.setAttribute('aria-label','Remove '+p.name+' from comparison');r.append(remove);return r}):[el('span','subtle','Select products to compare.')]));$('count').textContent=selected.length;$('compare').disabled=busy||selected.length<2;$('send').disabled=busy;$('input').disabled=busy;if(scroll)requestAnimationFrame(()=>{if(empty)$('content').scrollTop=0;else if(busy)$('content').scrollTop=$('content').scrollHeight;else $('messages').lastElementChild?.scrollIntoView({block:'start',behavior:'instant'})})}
async function send(t,action){if(busy||!t.trim())return;if(!active)newChat();t=t.trim();const history=active.messages.slice(-10).map(m=>({role:m.role,text:String(m.text||'').slice(0,900)}));const recent=active.messages.slice().reverse().find(m=>m.role==='assistant'&&m.products?.length)?.products?.map(p=>p.id)||[];if(!active.messages.length)active.title=t.slice(0,70);active.messages.push({role:'user',text:t});$('input').value='';busy=true;addSession();render();try{const d=await api('/api/chat',{message:t,preferences:active.preferences,language:$('lang').value,history,recent_product_ids:recent.slice(0,12),session_id:active.serverSession||undefined,action:action||undefined});active.serverSession=d.session_id||active.serverSession;active.preferences=d.preferences;active.messages.push({role:'assistant',...d});}catch(err){active.messages.push({role:'assistant',text:'Could not complete your request. Check your backend connection and try again. '+err.message});}finally{busy=false;store();render();if(matchMedia('(pointer:fine)').matches)$('input').focus()}}
let modalMode='';
function modal(title,children,mode=''){modalMode=mode;const heading=el('h2','',title);heading.id='modalHeading';$('modalContent').replaceChildren(heading,...children);if(!$('modal').open)$('modal').showModal()}
function showSaved(){const g=el('div','results');saved.forEach(p=>g.append(card(p)));modal('Saved products',[saved.length?g:el('p','subtle','Save recommended products to revisit them here.')],'saved')}
function edit(){const p=active?.preferences||profile;const form=el('form');const fields=[['budget','Maximum budget (₹)',p.budget||''],['brand','Preferred brand',p.brand||''],['use_case','Main use',p.use_case||''],['priorities','Priorities (comma separated)',(p.priorities||[]).join(', ')]];for(const [key,label,value] of fields){const l=el('label','subtle',label),i=el('input');i.name=key;i.value=value;if(key==='budget'){i.type='number';i.min='1';i.max='9999999'}l.append(i);form.append(l)}const save=el('button','action','Save preferences');save.type='submit';form.append(save);form.onsubmit=e=>{e.preventDefault();const v=Object.fromEntries(new FormData(form));const n={...p,budget:v.budget?Number(v.budget):null,budget_answered:!!v.budget,brand:v.brand,use_case:v.use_case,priorities:v.priorities.split(',').map(x=>x.trim()).filter(Boolean)};profile=n; if(active)active.preferences={...active.preferences,...n};store();$('modal').close();render()};modal('My preferences',[form])}
$('new').onclick=newChat;$('historySearch').oninput=history;$('saved').onclick=showSaved;$('edit').onclick=edit;$('pref').onclick=edit;$('closeModal').onclick=()=>$('modal').close();$('about').onclick=async()=>{modal('Catalog & data sources',[el('p','subtle','Loading source audit…')]);try{const d=await api('/api/datasets/statistics');const rows=el('div','dataset-list');for(const x of d.datasets){const row=el('article','dataset-item');const a=el('a','source',x.dataset);a.href=x.source_url;a.target='_blank';a.rel='noopener noreferrer';row.append(a,el('p','',x.total_products.toLocaleString('en-IN')+' records · '+x.unique_brands+' documented brands'),el('p','subtle','License: '+(x.license||'Not recorded')+' · '+(x.snapshot||'Date unknown')),el('p','subtle',x.quality_status));rows.append(row)}modal('Catalog & data sources',[el('p','',d.total_products.toLocaleString('en-IN')+' records · '+d.unique_brands+' brands · '+d.category_count+' categories'),el('p','subtle','Historical Kaggle snapshots, not verified live prices or stock. Missing images, reviews and features remain unknown.'),rows])}catch(e){modal('Catalog & data sources',[el('p','subtle',e.message)])}};

$('composer').onsubmit=e=>{e.preventDefault();send($('input').value)};$('input').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();send($('input').value)}};document.querySelectorAll('.promptgrid button').forEach(b=>b.onclick=()=>send(b.textContent));function updateDrawers(){
 const rail=$('rail').classList.contains('open'),context=$('context').classList.contains('open');
 $('scrim').hidden=!rail&&!context;$('openRail').setAttribute('aria-expanded',String(rail));
 $('contextToggle').setAttribute('aria-expanded',String(context||(!matchMedia('(max-width:1150px)').matches&&!document.querySelector('.app').classList.contains('context-hidden'))));
}
function closeDrawers(){ $('rail').classList.remove('open');$('context').classList.remove('open');updateDrawers() }
$('openRail').onclick=()=>{closeDrawers();$('rail').classList.add('open');updateDrawers();$('closeRail').focus()};
$('closeRail').onclick=()=>{closeDrawers();$('openRail').focus()};
$('contextToggle').onclick=()=>{if(matchMedia('(max-width:1150px)').matches){const was=$('context').classList.contains('open');closeDrawers();if(!was){$('context').classList.add('open');$('closeContext').focus()}}else document.querySelector('.app').classList.toggle('context-hidden');updateDrawers()};
$('closeContext').onclick=()=>{if(matchMedia('(max-width:1150px)').matches)closeDrawers();else document.querySelector('.app').classList.add('context-hidden');updateDrawers();$('contextToggle').focus()};
$('scrim').onclick=closeDrawers;document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!$('modal').open)closeDrawers()});
matchMedia('(max-width:1150px)').addEventListener('change',closeDrawers);
$('modal').addEventListener('close',()=>{modalMode=''});
function browseCatalog(initialCategory=''){
 closeDrawers();const form=el('form','catalog-form'),grid=el('div','catalog-results'),status=el('p','subtle','Search real catalog product names. Prices are historical, not store offers.');status.setAttribute('role','status');
 const query=el('input');query.type='search';query.name='q';query.placeholder='Product name, e.g. iPhone 13';query.maxLength=150;query.autocomplete='off';
 const category=el('select');category.name='category';category.append(new Option('All categories',''),...categories.map(c=>new Option(c.name,c.name)));category.value=initialCategory;
 const budget=el('input');budget.type='number';budget.name='budget';budget.min=1;budget.max=9999999;budget.placeholder='No limit';
 for(const [name,field] of [['Product name',query],['Category',category],['Maximum price (₹)',budget]]){const label=el('label','',name);label.append(field);form.append(label)}
 const submit=el('button','action','Search catalog');submit.type='submit';form.append(submit);
 let sequence=0;
 async function search(){const id=++sequence;submit.disabled=true;status.textContent='Searching catalog…';grid.replaceChildren();const params=new URLSearchParams();for(const [k,v] of new FormData(form))if(v.trim())params.set(k,v.trim());
  try{if(params.has('budget')){params.set('max_price',params.get('budget'));params.delete('budget')}const found=await api('/api/products/search?'+params);const rows=found.items;if(id!==sequence||modalMode!=='catalog')return;status.textContent=rows.length?found.total+' matching records • showing '+rows.length+' • historical prices':'No documented matches. Try another name, category or budget.';const results=el('div','results');rows.forEach(p=>results.append(card(p)));grid.replaceChildren(results)}
  catch(e){if(id===sequence)status.textContent='Could not search the catalog. '+e.message}
  finally{if(id===sequence)submit.disabled=false}
 }
 const compareNow=btn('Compare selected products',()=>{if(selected.length>=2){$('modal').close();$('compare').click()}else status.textContent='Select at least two products using Compare.'},'action');form.onsubmit=e=>{e.preventDefault();if(form.reportValidity())search()};modal('Find products',[form,status,compareNow,grid],'catalog');if(initialCategory)search();
}
$('catalog').onclick=()=>browseCatalog();$('browseWelcome').onclick=()=>browseCatalog();
$('compare').onclick=async()=>{if(busy||selected.length<2)return;if(!active)newChat();busy=true;render();try{const d=await api('/api/compare',{ids:selected.map(p=>p.id),session_id:active.serverSession||undefined});active.messages.push({role:'assistant',text:'Here is the comparison using recorded catalog specifications.',comparison:d});addSession();}catch(e){active.messages.push({role:'assistant',text:'Comparison failed. '+e.message})}finally{busy=false;store();render();closeDrawers()}};
newChat();updateDrawers();initAuth();Promise.all([api('/health'),api('/api/categories')]).then(([h,c])=>{$('status').textContent=h.groq_configured?'Catalog connected':'Catalog mode';$('catalogInfo').textContent=h.catalog_count.toLocaleString('en-IN')+' products • '+c.length+' categories • '+h.database;c.sort((a,b)=>b.count-a.count);categories=c;$('cats').replaceChildren(...c.map(x=>btn(x.name,()=>browseCatalog(x.name),'chip')))}).catch(()=>{$('status').textContent='Backend unavailable'});

