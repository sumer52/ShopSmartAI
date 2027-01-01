import { normalizeCatalogCategories, catalogCountText, CATALOG_SLOW_MS, CATALOG_TIMEOUT_MS } from './catalog-status.js';
import {createShoppingUI,validateUiPlan,parseMarkdown,normalizeOptions,toggleSaved,rollbackSavedMembership,pushRecent,isNearBottom,priceKindLabel,differingRows,canAddCompare,MAX_COMPARE,validateUpload,IMAGE_UPLOAD,messageWindow,MESSAGE_WINDOW,nextStatusSteps,suggestedFollowups,parseCatalogParams,catalogParamsQuery,comparisonMarkdown,enqueueToast,easedCount,restoreList,shouldViewTransition,isBackdropClick,snapBudgetValue,sheetDragDecision,categoryImage,productDisplay,cleanSelectMessage,specLabel,readableSpecs,plainText,plainTextFallback,sanitizeText} from './shopping-ui.js';
import {icon,hydrateIcons} from './icons.js';
import {sanitizeMemory,memoryForChat,memorySummary,deleteMemoryField,WHY_NOT_REASONS,applyFeedback,retailerStatusRows,reviewEvidenceLabel,voiceConfidence,imageConfidence,sanitizeWatches,addWatch,removeWatch,evaluateWatches,isCacheFresh} from './chatbot-experience.js';
let animate=null;
// Motion is decoration: load it at idle, not on the critical path.
const loadMotion=()=>import('motion/mini').then(m=>{animate=m.animate}).catch(()=>{});
if('requestIdleCallback' in window)requestIdleCallback(loadMotion,{timeout:2500});else setTimeout(loadMotion,800);
import '@fontsource-variable/nunito-sans';
const $=id=>document.getElementById(id);
const read=(k,d)=>{try{return JSON.parse(localStorage.getItem(k))??d}catch{return d}};
let sessions=read('ssSessions',[]),saved=read('ssSaved',[]),profile=read('ssProfile',{}),recentlyViewed=read('ssRecent',[]),watches=sanitizeWatches(read('ssWatches',[])),active=null,selected=[],busy=false;
let guestCapability=read('ssGuestCapability',null);
if(typeof guestCapability!=='string'||!/^[0-9a-f]{64}$/.test(guestCapability)){
 guestCapability=Array.from(crypto.getRandomValues(new Uint8Array(32)),n=>n.toString(16).padStart(2,'0')).join('');
 // Existing unbound guest server IDs cannot be safely claimed. Preserve local messages/preferences.
 sessions=sessions.map(s=>({...s,serverSession:undefined}));
 try{localStorage.setItem('ssGuestCapability',JSON.stringify(guestCapability));localStorage.setItem('ssSessions',JSON.stringify(sessions))}catch{}
}
let workspaceEpoch=null;
const guestPath=path=>path==='/api/chat'||path==='/api/compare'||path==='/api/v3/bundles'||path.startsWith('/api/chat/');

const money=(n,currency='INR')=>{if(n===null||n===undefined||n===''||!Number.isFinite(Number(n)))return 'Price not recorded';try{return new Intl.NumberFormat('en-IN',{style:'currency',currency,minimumFractionDigits:0,maximumFractionDigits:2}).format(Number(n))}catch{return String(currency)+' '+Number(n).toLocaleString('en-IN')}};
const displayBrand=v=>{if(!v)return v;const t=String(v).trim().replace(/[-_]+$/,'').replace(/\s+/g,' ');return /^(hp|lg|mi|tv)$/i.test(t)?t.toUpperCase():t};
const el=(tag,cls,txt)=>{const a=document.createElement(tag);if(cls)a.className=cls;if(txt!==undefined)a.textContent=txt;return a};
const btn=(txt,fn,cls)=>{const a=el('button',cls,txt);a.type='button';a.onclick=fn;return a};
const API_BASE=(import.meta.env?.VITE_API_BASE||'').replace(/\/$/,'');
let authClient=null,user=null,syncTimer=null,syncQueue=Promise.resolve(),syncGeneration=0;
let accountNotice='',categories=[],activeRequest=null,sheetExpanded=false,semanticConfigured=false,archiveConfigured=false;
hydrateIcons();
const motionPreference=matchMedia('(prefers-reduced-motion: reduce)');
const pointerPreference=matchMedia('(hover: hover) and (pointer: fine)');
const constrained=()=>Boolean(navigator.connection?.saveData||(navigator.deviceMemory&&navigator.deviceMemory<=2)||(navigator.hardwareConcurrency&&navigator.hardwareConcurrency<=2));
const profiles=['auto','high','balanced','reduced'];
let requestedProfile=read('ssMotionProfile','auto');
if(!profiles.includes(requestedProfile))requestedProfile='auto';
let motionProfile='balanced';
function syncAmbient(){
 const fixed=motionPreference.matches||constrained();
 // Touch and non-hover devices never receive full decorative effects, even with a manual preference.
 motionProfile=fixed||requestedProfile==='reduced'?'reduced':requestedProfile==='balanced'||!pointerPreference.matches?'balanced':'high';
 document.documentElement.dataset.motionProfile=motionProfile;
 document.documentElement.classList.toggle('quiet-motion',motionProfile!=='high'||document.hidden||!document.querySelector('main').classList.contains('welcome-mode'));
 $('motionToggle').setAttribute('aria-pressed',String(motionProfile==='reduced'));
}
$('motionToggle').onclick=()=>{requestedProfile=requestedProfile==='reduced'?'auto':'reduced';try{localStorage.setItem('ssMotionProfile',JSON.stringify(requestedProfile))}catch{}syncAmbient()};
motionPreference.addEventListener('change',syncAmbient);pointerPreference.addEventListener('change',syncAmbient);navigator.connection?.addEventListener?.('change',syncAmbient);document.addEventListener('visibilitychange',syncAmbient);syncAmbient();
function enter(node){if(node&&animate&&motionProfile!=='reduced'&&!document.hidden)animate(node,{opacity:[0,1],transform:['translateY(5px)','translateY(0)']},{duration:motionProfile==='high'?.2:.14,ease:'easeOut'})}
enter(document.querySelector('.welcome-art'));
/* Page changes cross-fade instead of blinking where supported; the
   update itself always runs exactly once, motion or not. */
function transitionView(update){
 if(shouldViewTransition({supported:typeof document.startViewTransition==='function',reduced:motionProfile==='reduced'||motionPreference.matches,hidden:document.hidden}))document.startViewTransition(update);
 else update();
}
/* Numbers move smoothly to their exact value (tabular-nums in CSS);
   reduced motion and unchanged values settle instantly. */
function animateCount(node,to){
 const from=Number(node.dataset.value??node.textContent)||0;
 node.dataset.value=String(to);
 cancelAnimationFrame(node._countFrame||0);
 if(from===to||motionProfile==='reduced'||motionPreference.matches){node.textContent=String(to);return}
 const start=performance.now();
 const step=now=>{const p=(now-start)/300;node.textContent=String(easedCount(from,to,p));if(p<1)node._countFrame=requestAnimationFrame(step)};
 node._countFrame=requestAnimationFrame(step);
}
let toastTimer,toastQueue=[];
function feedback(text,action,iconName){const texts=enqueueToast(toastQueue.map(x=>x.text),text);toastQueue=texts.map(t=>t===text?{text:t,action,icon:iconName}:toastQueue.find(x=>x.text===t)||{text:t});showToast()}
function showToast(){
 const toast=$('toast');clearTimeout(toastTimer);
 if(!toastQueue.length){toast.hidden=true;return}
 const current=toastQueue[0];
 const label=el('span','toast-text',current.text);
 const dismiss=btn('',()=>{toastQueue.shift();showToast()},'toast-dismiss');dismiss.append(icon('x'));dismiss.setAttribute('aria-label','Dismiss notification');
 const nodes=current.icon?[icon(current.icon),label]:[label];
 if(current.action){const undo=btn(current.action.label||'Undo',()=>{toastQueue.shift();current.action.fn();showToast()},'toast-undo');nodes.push(undo)}
 nodes.push(dismiss);
 toast.replaceChildren(...nodes);toast.hidden=false;
 const arm=()=>{clearTimeout(toastTimer);toastTimer=setTimeout(()=>{toastQueue.shift();showToast()},current.action?7000:3600)};
 toast.onmouseenter=()=>clearTimeout(toastTimer);toast.onmouseleave=arm;
 toast.onfocusin=()=>clearTimeout(toastTimer);toast.onfocusout=arm;arm();
}
async function withButtonProgress(button,task,{busyLabel='Working…',doneLabel='Done'}={}){
 if(!button)return task();
 const original=[...button.childNodes];
 button.disabled=true;button.setAttribute('aria-busy','true');button.classList.add('is-progress');
 button.replaceChildren(el('span','button-spinner'),document.createTextNode(busyLabel));
 try{
  const result=await task();
  button.classList.remove('is-progress');button.classList.add('is-done');
  button.replaceChildren(icon('check'),document.createTextNode(doneLabel));
  await new Promise(r=>setTimeout(r,motionProfile==='reduced'||motionPreference.matches?0:520));
  return result;
 }finally{
  button.classList.remove('is-progress','is-done');button.disabled=false;button.removeAttribute('aria-busy');
  button.replaceChildren(...original);
 }
}
/* Hold-to-confirm for destructive actions, with a plain-button
   keyboard/switch alternative beside it (never hold-only). */
function makeHoldButton(label,onComplete,cls=''){
 const button=el('button','hold-button '+cls);button.type='button';
 const fill=el('span','hold-fill'),text=el('span','hold-label',label);
 button.append(fill,text);
 let frame=0,start=0,holding=false;
 const reset=()=>{holding=false;cancelAnimationFrame(frame);button.style.setProperty('--hold-progress','0');button.classList.remove('is-holding')};
 const tick=now=>{if(!holding)return;const p=Math.min(1,(now-start)/700);button.style.setProperty('--hold-progress',String(p));if(p>=1){reset();onComplete()}else frame=requestAnimationFrame(tick)};
 const begin=e=>{if(holding||button.disabled)return;e.preventDefault();holding=true;start=performance.now();button.classList.add('is-holding');frame=requestAnimationFrame(tick)};
 button.addEventListener('pointerdown',begin);
 for(const ev of ['pointerup','pointerleave','pointercancel'])button.addEventListener(ev,reset);
 button.addEventListener('keydown',e=>{if((e.key==='Enter'||e.key===' ')&&!e.repeat)begin(e)});
 button.addEventListener('keyup',e=>{if(e.key==='Enter'||e.key===' ')reset()});
 button.addEventListener('click',e=>e.preventDefault());
 return button;
}
const workspaceData=()=>({sessions:sessions.slice(0,30).map(s=>({...s,messages:s.messages.slice(-40)})),saved:saved.slice(0,100),recent:recentlyViewed.slice(0,100),profile,watches:sanitizeWatches(watches)});
let storeWaiters=[];
const store=()=>{
 if(!user){
  try{localStorage.setItem('ssSessions',JSON.stringify(sessions.slice(0,30)));localStorage.setItem('ssSaved',JSON.stringify(saved));localStorage.setItem('ssProfile',JSON.stringify(profile));localStorage.setItem('ssRecent',JSON.stringify(recentlyViewed));localStorage.setItem('ssWatches',JSON.stringify(watches));return Promise.resolve()}
  catch(e){const p=Promise.reject(e);p.catch(()=>{});return p}
 }
 clearTimeout(syncTimer);const generation=syncGeneration;
 $('syncStatus').textContent='Saving to cloud…';
 const promise=new Promise((resolve,reject)=>storeWaiters.push({resolve,reject}));
 promise.catch(()=>{}); // fire-and-forget callers stay quiet; awaiters still see failure
 syncTimer=setTimeout(()=>{const payload=workspaceData(),waiters=storeWaiters;storeWaiters=[];syncQueue=syncQueue.catch(()=>{}).then(async()=>{
   if(generation!==syncGeneration||!user){waiters.forEach(w=>w.resolve());return}
   await api('/api/workspace',payload,'PUT');
   if(generation===syncGeneration)$('syncStatus').textContent='Cloud memory synced';
   waiters.forEach(w=>w.resolve());
 }).catch(e=>{if(generation===syncGeneration)$('syncStatus').textContent=e.message||'Cloud sync failed — reload before retrying';waiters.forEach(w=>w.reject(e))})},200);
 return promise;
};
async function api(path,body,method,signal){
 const headers={};if(body!==undefined)headers['Content-Type']='application/json';
 if(user&&authClient&&(['/api/chat','/api/workspace','/api/workspace/erase','/api/compare'].includes(path)||path.startsWith('/api/v3/')||path.startsWith('/api/chat/'))){
  const {data,error}=await authClient.token();if(error||!data?.token)throw Error('Sign in again to refresh your session');headers.Authorization='Bearer '+data.token;if(workspaceEpoch)headers['X-ShopSmart-Workspace-Epoch']=workspaceEpoch;
 }else if(!user&&guestPath(path))headers['X-ShopSmart-Guest']=guestCapability;
 const r=await fetch(API_BASE+path,{method:method||(body===undefined?'GET':'POST'),headers,body:body===undefined?undefined:JSON.stringify(body),signal});
 const data=await r.json().catch(()=>({}));
 if(!r.ok){const e=Error(typeof data.detail==='string'?data.detail:'Request failed ('+r.status+')');e.status=r.status;throw e}return data;
}
let streamSteps=[],streamStartedAt=0,skeletonVisible=false,skeletonTimer=null,progressTimer=null;
function progressMetaText(){const elapsed=streamStartedAt?Math.max(0,Math.round((Date.now()-streamStartedAt)/1000)):0;return elapsed+'s elapsed · status updates come from the server, text arrives when ready'}
function startProgress(){
 skeletonVisible=false;clearTimeout(skeletonTimer);clearInterval(progressTimer);
 skeletonTimer=setTimeout(()=>{skeletonVisible=true;const loading=document.querySelector('.shopping-loading');if(loading&&busy&&!loading.querySelector('.skeleton')){const skeleton=el('div','skeleton');skeleton.setAttribute('aria-hidden','true');skeleton.append(el('span'),el('span'),el('span'));loading.append(skeleton)}},450);
 progressTimer=setInterval(()=>{const meta=document.querySelector('.status-meta');if(meta)meta.textContent=progressMetaText()},1000);
}
function stopProgress(){clearTimeout(skeletonTimer);clearInterval(progressTimer);skeletonVisible=false}
async function streamChat(body,signal){streamSteps=[];streamStartedAt=Date.now();
 const headers={'Content-Type':'application/json'};
 if(user&&authClient){const {data,error}=await authClient.token();if(error||!data?.token)throw Error('Sign in again to refresh your session');headers.Authorization='Bearer '+data.token;if(workspaceEpoch)headers['X-ShopSmart-Workspace-Epoch']=workspaceEpoch}else headers['X-ShopSmart-Guest']=guestCapability;
 const r=await fetch(API_BASE+'/api/chat/stream',{method:'POST',headers,body:JSON.stringify(body),signal});
 if(!r.ok){const d=await r.json().catch(()=>({}));const e=Error(typeof d.detail==='string'?d.detail:'Chat request failed ('+r.status+')');e.status=r.status;throw e}
 const reader=r.body.getReader(),decoder=new TextDecoder();let buffer='',final;
 try{while(true){const {done,value}=await reader.read();if(done)break;buffer+=decoder.decode(value,{stream:true});let boundary;while((boundary=buffer.indexOf('\n'))>=0){const line=buffer.slice(0,boundary);buffer=buffer.slice(boundary+1);if(!line.trim())continue;const event=JSON.parse(line);if(event.type==='status'){streamSteps=nextStatusSteps(streamSteps,event.message);const l=document.querySelector('.loading-label');if(l)l.textContent=event.message;const list=document.querySelector('.status-steps');if(list)list.replaceChildren(...streamSteps.map(step=>el('li','',step)))}if(event.type==='error'){const e=Error(event.message||'Chat request failed');e.status=event.status;throw e}if(event.type==='final')final=event.data}}}finally{reader.releaseLock()}
 if(!final)throw Error('Response interrupted. Try again.');return final;
}
async function loadAccount(){
 if(!authClient)return false;
 const {data}=await authClient.getSession();
 if(!data?.user?.emailVerified)return false;
 user=data.user;try{localStorage.setItem('ssWasSignedIn','true')}catch{}workspaceEpoch=null;syncGeneration++;
 try{
  const remote=await api('/api/workspace');const d=remote.data;workspaceEpoch=remote.epoch;if(!/^[0-9a-f]{32}$/.test(workspaceEpoch||''))throw Error('Cloud workspace protocol unavailable.');
  sessions=Array.isArray(d.sessions)?d.sessions:[];saved=Array.isArray(d.saved)?d.saved:[];profile=d.profile||{};recentlyViewed=Array.isArray(d.recent)?d.recent:[];watches=sanitizeWatches(d.watches||[]);
  $('accountName').textContent=user.name||user.email;$('syncStatus').textContent='Cloud memory synced';active=null;selected=[];newChat();return true;
 }catch(e){user=null;workspaceEpoch=null;syncGeneration++;throw e}
}
async function signOut(){
 clearTimeout(syncTimer);syncGeneration++;await syncQueue.catch(()=>{});
 const result=await authClient.signOut();if(result?.error)throw Error('Sign out not confirmed. Please try again.');try{localStorage.removeItem('ssWasSignedIn')}catch{}user=null;workspaceEpoch=null;sessions=read('ssSessions',[]);saved=read('ssSaved',[]);profile=read('ssProfile',{});recentlyViewed=read('ssRecent',[]);watches=sanitizeWatches(read('ssWatches',[]));active=null;selected=[];
 $('accountName').textContent='Guest workspace';$('syncStatus').textContent='Saved on this device';$('modal').close();newChat();
}
function confirmErase(){
 if(busy||!user)return;
 const note=el('p','subtle','Permanently delete your cloud shopping conversations, saved products, recent history and preferences? Your sign-in account and abuse-prevention counters will remain. This cannot be undone.');
 const status=el('p','subtle');status.setAttribute('role','status');
 const hold=makeHoldButton('Hold to delete cloud data',()=>performErase(hold),'danger');
 const alt=btn('Delete now (keyboard alternative)',()=>performErase(alt),'text-button');
 const cancel=btn('Keep my data',()=>account(),'choice');
 modal('Delete cloud shopping data',[note,hold,alt,cancel,status]);
}
async function performErase(button){
 if(busy||!user)return;
 const owner=user.id;busy=true;clearTimeout(syncTimer);syncGeneration++;render(false);
 try{
  await withButtonProgress(button,async()=>{
   await syncQueue.catch(()=>{});
   const result=await api('/api/workspace/erase',{confirmation:'ERASE_SHOPPING_DATA'});
   if(!result.deleted||user?.id!==owner||!/^[0-9a-f]{32}$/.test(result.epoch||''))throw Error('Deletion not confirmed');
   workspaceEpoch=result.epoch;
  },{busyLabel:'Deleting…',doneLabel:'Deleted'});
  sessions=[];saved=[];profile={};recentlyViewed=[];watches=[];selected=[];active=null;
  $('modal').close();$('syncStatus').textContent='Cloud shopping data deleted';
 }catch(e){$('syncStatus').textContent='Deletion not confirmed: '+e.message;feedback('Deletion not confirmed: '+e.message)}
 finally{busy=false;if(!active)newChat();else render(false)}
}
function account(mode='signin',email='',notice=''){
 if(busy)return;
 if(user){const content=[el('p','',user.email),el('p','subtle','Your conversations, preferences and saved products are stored in your private cloud workspace.')];if(notice){const warning=el('p','subtle',notice);warning.setAttribute('role','alert');content.push(warning)}content.push(btn('Save to cloud now',()=>store(),'action'),btn('Delete cloud shopping data',confirmErase,'choice'),btn('Sign out',()=>signOut().catch(()=>account('signin','','Sign out not confirmed. Please try again.')),'action'));modal('Your account',content);return}
 if(!authClient){modal('Account',[el('p','subtle','Connecting to the account service… Guest catalog chat remains available meanwhile.')]);initAuth(true).then(()=>{if(authClient)account()});return}
 const form=el('form','auth-form'),msg=el('p','subtle',notice);
 const field=(name,label,type,value='')=>{const l=el('label','',label),i=el('input');i.name=name;i.type=type;i.required=true;i.value=value;if(type==='password'){i.minLength=10;i.autocomplete=mode==='signin'?'current-password':'new-password'}if(name==='otp'){i.inputMode='numeric';i.autocomplete='one-time-code';i.maxLength=8}l.append(i);form.append(l);return i};
 if(mode==='signup')field('name','Name','text');
 field('email','Email','email',email);
 if(mode==='verify')field('otp','Email verification code','text');
 else if(mode==='reset')field('otp','Password reset code','text');
 if(mode!=='verify'&&mode!=='forgot')field('password',mode==='reset'?'New password':'Password','password');
 const submit=el('button','action',mode==='signup'?'Create account':mode==='verify'?'Verify email':mode==='forgot'?'Send reset code':mode==='reset'?'Reset password':'Sign in');submit.type='submit';form.append(submit,msg);
 form.onsubmit=async e=>{e.preventDefault();submit.disabled=true;submit.setAttribute('aria-busy','true');msg.textContent='Please wait…';const v=Object.fromEntries(new FormData(form));
 try{
  if(mode==='signup'){const r=await authClient.signUp.email({name:v.name,email:v.email,password:v.password});if(r.error)throw Error(r.error.message);account('verify',v.email,'Check your inbox for the verification code.');return}
  if(mode==='verify'){const r=await authClient.emailOtp.verifyEmail({email:v.email,otp:v.otp});if(r.error)throw Error(r.error.message);if(await loadAccount()){$('modal').close();return}account('signin',v.email,'Email verified. Sign in to your workspace.');return}
  if(mode==='forgot'){const r=await authClient.emailOtp.requestPasswordReset({email:v.email});if(r.error)throw Error(r.error.message);account('reset',v.email,'Check your inbox for the reset code.');return}
  if(mode==='reset'){const r=await authClient.emailOtp.resetPassword({email:v.email,otp:v.otp,password:v.password});if(r.error)throw Error(r.error.message);account('signin',v.email,'Password reset. Sign in.');return}
  const r=await authClient.signIn.email({email:v.email,password:v.password});
  if(r.error){if(r.error.code==='EMAIL_NOT_VERIFIED'||/verif/i.test(r.error.message||'')){account('verify',v.email,'Verify your email before signing in.');return}throw Error(r.error.message||'Sign-in failed')}
  if(await loadAccount()){$('modal').close();return}account('verify',v.email,'Please verify your email.');
 }catch(err){msg.textContent=err.message||'Account request failed'}finally{submit.disabled=false;submit.removeAttribute('aria-busy')}};
 const links=el('div','chips');
 if(mode==='verify')links.append(btn('Resend code',async()=>{try{const v=form.elements.email.value;const r=await authClient.emailOtp.sendVerificationOtp({email:v,type:'email-verification'});msg.textContent=r.error?.message||'Code sent. Check your email.'}catch(e){msg.textContent=e.message}},'choice'));
 if(mode==='signin')links.append(btn('Create an account',()=>account('signup'),'choice'),btn('Forgot password',()=>account('forgot'),'choice'));
 else links.append(btn('Back to sign in',()=>account('signin',email),'choice'));
 modal(mode==='signup'?'Create a ShopSmart account':mode==='verify'?'Verify your email':mode==='forgot'||mode==='reset'?'Reset your password':'Sign in to ShopSmart AI',[el('p','subtle','Verified accounts get Groq-powered preference extraction and private cloud memory. Guest chats stay on this device.'),form,links])
}
$('account').onclick=()=>account();
$('lang').value=read('ssLanguage','auto');$('lang').onchange=()=>localStorage.setItem('ssLanguage',JSON.stringify($('lang').value));
let authInitStarted=false;
async function initAuth(force=false){
 // Guests who never signed in skip the ~160KB Neon Auth chunk
 // entirely; returning signed-in users (flag set at sign-in) and
 // an explicit sign-in click load it.
 if(authInitStarted)return;if(!force&&!read('ssWasSignedIn',false))return;
 authInitStarted=true;
 try{const c=await api('/api/config');if(!c.auth_url)return;const {createAuthClient}=await import('@neon/auth');authClient=createAuthClient(c.auth_url);await loadAccount()}catch(e){$('syncStatus').textContent='Guest mode • account not connected'}}
function memoryPrefs(){const m=memoryForChat(profile);if(!Object.keys(m).length)return{};return{budget:m.budget||null,budget_answered:!!m.budget,brand:m.brand||'',size:m.size||'',use_case:m.useCase||'',priorities:m.priorities||[],excluded_brands:m.excludedBrands||[],memory:sanitizeMemory(profile)}}
function newChat(focus=true){if(busy)return;active={id:crypto.randomUUID(),title:'New chat',messages:[],preferences:memoryPrefs()};selected=[];$('input').value='';$('inputStatus').textContent='Type, speak, or search by image';render();closeDrawers();if(focus&&matchMedia('(pointer:fine)').matches)$('input').focus({preventScroll:true})}
function addSession(){if(!sessions.some(s=>s.id===active.id))sessions.unshift(active);store()}
const pendingDeletes=new Map();
async function deleteChatWithUndo(s){
 if(pendingDeletes.has(s.id))return;
 const index=sessions.findIndex(x=>x.id===s.id),wasActive=active===s,ownerId=user?.id||'guest',selectedBefore=selected;
 $('modal').close();
 const row=document.querySelector('[data-session-id="'+String(s.id).replace(/["\\]/g,'')+'"]');
 if(row&&motionProfile!=='reduced'&&!motionPreference.matches){row.classList.add('row-leaving');await new Promise(r=>setTimeout(r,200))}
 sessions=sessions.filter(x=>x.id!==s.id);
 if(wasActive){active=sessions[0]||null;selected=[]}
 store();
 if(!active)newChat();else render(false);
 announce('Conversation deleted. Undo is available for a few seconds.');
 const restore=()=>{
  if(!sessions.some(x=>x.id===s.id))sessions.splice(Math.min(index,sessions.length),0,s);
  if(wasActive){active=s;selected=selectedBefore}
  store();render(false);
 };
 const timer=setTimeout(async()=>{
  pendingDeletes.delete(s.id);
  if(!s.serverSession)return;
  if((user?.id||'guest')!==ownerId)return; // workspace changed; never delete under another account
  try{
   await api('/api/chat/sessions/'+s.serverSession,undefined,'DELETE');
   feedback('Conversation permanently deleted',null,'check');
  }catch(e){
   restore();
   feedback('Server delete failed — conversation restored. '+e.message);
  }
 },7000);
 pendingDeletes.set(s.id,timer);
 feedback('Conversation deleted',{label:'Undo',fn:()=>{clearTimeout(timer);pendingDeletes.delete(s.id);restore();announce('Conversation restored')}});
}
function manageChat(s,opts={}){
 const name=el('input');name.value=s.title;name.maxLength=70;name.setAttribute('aria-label','Chat name');
 const note=el('p','subtle');note.setAttribute('role','status');
 const rename=btn('Rename chat',async()=>{
  const title=name.value.trim();if(!title){note.textContent='Enter a chat name.';return}
  s.title=title;
  try{await withButtonProgress(rename,()=>store(),{busyLabel:'Saving…',doneLabel:'Renamed'});$('modal').close();render(false)}
  catch(e){note.textContent='Could not save the new name. '+e.message}
 },'action');
 const deleteZone=el('section','delete-zone');
 const hold=makeHoldButton('Hold to delete conversation',()=>deleteChatWithUndo(s),'danger');
 const alt=btn('Delete now (keyboard alternative)',()=>deleteChatWithUndo(s),'text-button');
 deleteZone.append(
  el('h3','','Delete this conversation'),
  el('p','subtle',s.serverSession?'It disappears now and is permanently deleted from the server after a short undo window.':'It disappears now; you can undo for a few seconds.'),
  hold,alt);
 modal('Manage chat',[name,rename,deleteZone,note]);
 if(opts.focusDelete)hold.focus();
}
document.addEventListener('keydown',e=>{
 const typing=/INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName||'')||document.activeElement?.isContentEditable;
 if(e.altKey&&e.key==='Delete'&&active&&!busy&&!typing&&!$('modal').open){e.preventDefault();manageChat(active,{focusDelete:true})}
});
function history(){const q=$('historySearch').value.toLowerCase();const visible=sessions.filter(s=>s.title.toLowerCase().includes(q));if(!visible.length){$('history').replaceChildren(el('p','subtle history-empty',sessions.length?'No chats match your search.':'No conversations yet. Start one above.'));return}$('history').replaceChildren(...visible.map(s=>{const row=el('div','history-row');row.dataset.sessionId=s.id;const open=btn(s.title,()=>{if(busy)return;active=s;selected=[];transitionView(()=>render());closeDrawers()},'history-item '+(active===s?'active':''));if(active===s)open.setAttribute('aria-current','true');const menu=btn('',()=>{if(!busy)manageChat(s)},'history-menu');menu.append(icon('ellipsis'));menu.setAttribute('aria-label','Manage chat '+s.title);row.append(open,menu);return row}))}

const shoppingUI=createShoppingUI({el,btn,api,money,send,modal,icon,onView:p=>{recentlyViewed=pushRecent(recentlyViewed,p);store()},advancedTools,apiBase:API_BASE});
const saveSeq=new Map(), pendingSaves=new Set();
function syncCardStates(productId){
 const selector=productId===undefined?'[data-card-action]':'[data-card-action][data-product-id="'+String(productId).replace(/["\\]/g,'')+'"]';
 document.querySelectorAll(selector).forEach(button=>{
  const id=button.dataset.productId,name=button.dataset.productName||'product';
  if(button.dataset.cardAction==='save'){
   const isSaved=saved.some(x=>String(x.id)===id);
   button.classList.toggle('is-saved',isSaved);button.setAttribute('aria-pressed',String(isSaved));button.disabled=pendingSaves.has(id);button.setAttribute('aria-busy',String(pendingSaves.has(id)));
   button.setAttribute('aria-label',(isSaved?'Remove ':'Save ')+name+(isSaved?' from':' to')+' your shortlist');button.title=isSaved?'Saved — tap to remove':'Save to shortlist';
   const label=button.querySelector('.sr-only');if(label)label.textContent=isSaved?'Saved':'Save';
  }else if(button.dataset.cardAction==='compare'){
   const isSelected=selected.some(x=>String(x.id)===id);
   button.classList.toggle('is-selected',isSelected);button.classList.toggle('selected',isSelected);
   button.setAttribute('aria-pressed',String(isSelected));button.disabled=!isSelected&&selected.length>=MAX_COMPARE;
   button.setAttribute('aria-label',(isSelected?'Remove ':'Add ')+name+(isSelected?' from':' to')+' comparison');button.title=isSelected?'In comparison — tap to remove':'Add to comparison';
   const label=button.querySelector('.sr-only');if(label)label.textContent=isSelected?'Selected for comparison':'Compare';
  }
 });
}
function popButton(button,cls){if(!button||motionProfile==='reduced'||motionPreference.matches)return;button.classList.remove(cls);void button.offsetWidth;button.classList.add(cls);button.addEventListener('animationend',()=>button.classList.remove(cls),{once:true})}
async function toggleSave(p,button){
 const id=String(p.id);if(pendingSaves.has(id))return;
 const generation=syncGeneration,previous=saved,wasSaved=saved.some(x=>String(x.id)===id),seq=(saveSeq.get(id)||0)+1;
 const signedIn=Boolean(user);
 saveSeq.set(id,seq);pendingSaves.add(id);
 saved=toggleSaved(saved,p);syncCardStates(p.id);
 if(!wasSaved)popButton(button,'heart-pop');
 try{
  // A guest shortlist is one browser-storage entry; unrelated chat/profile
  // writes must never turn a successful bookmark into a reported failure.
  if(signedIn)await store();else localStorage.setItem('ssSaved',JSON.stringify(saved));
  if(generation!==syncGeneration)return;
  announce(wasSaved?'Removed '+productDisplay(p).title+' from your shortlist':'Saved '+productDisplay(p).title+' to your shortlist');
  if(wasSaved&&modalMode==='saved')showSaved();
 }catch(e){
  if(generation!==syncGeneration||saveSeq.get(id)!==seq)return;
  saved=signedIn?rollbackSavedMembership(saved,previous,id):previous;
  if(modalMode==='saved')showSaved();
  feedback('Could not '+(wasSaved?'remove':'save')+' that product — change reverted. '+(signedIn?'Try again when connected.':'Check browser storage and try again.'));
 }finally{
  if(saveSeq.get(id)===seq){pendingSaves.delete(id);syncCardStates(p.id);}
 }
}
function toggleCompare(p,button){
 const wasSelected=selected.some(x=>x.id===p.id);
 if(wasSelected)selected=selected.filter(x=>x.id!==p.id);
 else if(canAddCompare(selected,p))selected.push(p);
 else{feedback('Compare holds up to '+MAX_COMPARE+' products. Remove one first.');return}
 syncCardStates();syncCompareUI();announce(wasSelected?'Removed '+productDisplay(p).title+' from comparison':'Added '+productDisplay(p).title+' to comparison');
 if(!wasSelected)popButton(button,'compare-pop');
}
function syncCompareUI(){
 const prevShortIds=syncCompareUI.prevShortIds||new Set();
 $('shortlist').replaceChildren(...(selected.length?selected.map(p=>{const r=el('div','short',productDisplay(p).title);if(!prevShortIds.has(p.id))r.classList.add('list-enter');const remove=btn('',()=>{selected=selected.filter(x=>x.id!==p.id);syncCardStates();syncCompareUI();feedback('Removed from comparison',{label:'Undo',fn:()=>{selected=restoreList(selected,[p],MAX_COMPARE);syncCardStates();syncCompareUI()}})});remove.append(icon('x'));remove.setAttribute('aria-label','Remove '+productDisplay(p).title+' from comparison');r.append(remove);return r}):[el('span','subtle','Select products to compare.'),btn('Browse the catalog',()=>browseCatalog(),'choice')]));
 syncCompareUI.prevShortIds=new Set(selected.map(p=>p.id));
 animateCount($('count'),selected.length);
 $('compare').disabled=busy||selected.length<2;$('compare').setAttribute('aria-busy',String(Boolean(busy&&compareBusy)));$('compare').textContent=busy&&compareBusy?'Comparing…':'Compare selected';
 if(typeof syncCompareTray==='function')syncCompareTray();
}

let retailerRowsCache=null;
function renderExperiencePanels(){
 const mem=$('memoryList');if(!mem)return;
 const memory=sanitizeMemory(profile),rows=memorySummary(memory);
 mem.replaceChildren(...(rows.length?rows.map(r=>{const line=el('div','pref-line memory-row');line.append(el('span','',r.label),el('strong','',r.value));const del=btn('Delete',()=>{profile={...deleteMemoryField(memory,r.field),budget_answered:profile.budget_answered};store();render(false);feedback(r.label+' removed from memory')},'text-button memory-delete');del.setAttribute('aria-label','Delete remembered '+r.label);line.append(del);return line}):[el('p','subtle',memory.consent?'Nothing remembered yet. Add budget, brand, size or use-case in My preferences.':'Memory is off. Opt in under My preferences to reuse budget, brand, size and use-case across chats.')]));
 const flags=el('p','subtle experience-flags','Sort by my saved choices: '+(memory.consent&&memory.personalRanking?'on':'off')+' · Price alerts: '+(memory.consent&&memory.alertsConsent?'on (live prices not connected yet)':'off')+' · '+(user?'Signed in: saved in your account.':'Guest: saved on this device only.'));
 mem.append(flags);
 const watchBox=$('watchList');
 if(watchBox){const evaluation=evaluateWatches(watches,[],{consent:memory.consent&&memory.alertsConsent});
  watchBox.replaceChildren(...(watches.length?watches.map(w=>{const line=el('div','pref-line watch-row');line.append(el('span','',w.title||w.productId),el('strong','',w.targetPrice?'Alert at '+money(w.targetPrice):'Back in stock'));const del=btn('Remove',()=>{watches=removeWatch(watches,w.id).watches;store();render(false)},'text-button');del.setAttribute('aria-label','Remove watch for '+(w.title||w.productId));line.append(del);return line}):[el('p','subtle','No watches yet. Use the bell on a product card after opting in to alerts.')]),
  el('p','subtle',evaluation.alerts.length?'':(memory.alertsConsent?'Watching locally. No authorized live retailer feed is connected, so no price-drop or stock alerts can fire yet — nothing invented will be sent.':'Alerts need your opt-in under My preferences.')));}
 const retailerBox=$('retailerList');
 if(retailerBox&&retailerRowsCache){retailerBox.replaceChildren(...retailerRowsCache.map(r=>{const line=el('div','pref-line retailer-row');line.append(el('span','',r.label),el('strong','',r.statusLabel));return line}),el('p','subtle','Catalog prices are historical snapshots, not live retailer prices or stock.'))}
}
async function loadRetailerStatus(){
 try{const cached=read('ssRetailerStatus',null);
  if(cached&&isCacheFresh(cached,Date.now(),300000)){retailerRowsCache=retailerStatusRows(cached.data);renderExperiencePanels();return}
  const d=await api('/api/experience/retailers');retailerRowsCache=retailerStatusRows(d);
  try{localStorage.setItem('ssRetailerStatus',JSON.stringify({cachedAt:Date.now(),data:d}))}catch{}
 }catch{retailerRowsCache=retailerStatusRows({retailers:['Amazon','Flipkart','Myntra','AJIO','Croma','Reliance Digital','Meesho','Tata CLiQ'].map(name=>({name,status:'blocked_by_authorization',enabled:false,is_retailer:true,reason:'Status check unavailable; treated as not connected.'}))})}
 renderExperiencePanels();
}
function applyCardFeedback(product,vote,whyNot){
 const message=[...(active?.messages||[])].reverse().find(m=>m.role==='assistant'&&m.products?.some(x=>String(x.id)===String(product.id)));
 const products=message?.products||[product];
 const result=applyFeedback(products,{vote,productId:product.id,whyNot},sanitizeMemory(profile));
 if(message)message.products=result.products;
 if(result.appliedToMemory&&result.memory)profile={...result.memory,budget_answered:profile.budget_answered};
 store();render(false);feedback(result.explanation);announce(result.explanation);
}
function titleSpecsNode(disp,cap=6){
 if(!disp.specs.length&&!disp.modelCode)return null;
 const wrap=el('div','title-specs');
 disp.specs.slice(0,cap).forEach(spec=>wrap.append(el('span','spec-chip',spec)));
 if(disp.specs.length>cap)wrap.append(el('span','spec-chip spec-more','+'+(disp.specs.length-cap)+' more'));
 if(disp.modelCode)wrap.append(el('span','model-code','Model: '+disp.modelCode));
 return wrap;
}
function cardFeedback(product){
 const wrap=el('div','feedback-actions');wrap.setAttribute('role','group');wrap.setAttribute('aria-label','Feedback for '+productDisplay(product).title);
 const up=btn('',()=>applyCardFeedback(product,'up'),'icon-toggle feedback-toggle');up.append(icon('thumbsUp'),el('span','sr-only','More like this'));up.setAttribute('aria-label','More like this: '+productDisplay(product).title);up.title='More like this';
 const down=btn('',()=>{const chips=el('div','chips why-not');for(const reason of WHY_NOT_REASONS)chips.append(btn(reason.label,()=>{$('modal').close();applyCardFeedback(product,'down',reason.id)},'choice'));modal('Why not this one?',[el('p','subtle','Tell me why. I will update the list right away.'+(sanitizeMemory(profile).consent?' Saved for next time, as you allowed.':' This chat only. Saving is off.')),chips])},'icon-toggle feedback-toggle');
 down.append(icon('thumbsDown'),el('span','sr-only','Not for me'));down.setAttribute('aria-label','Not for me: '+productDisplay(product).title);down.title='Not for me — why?';
 const watch=btn('',()=>{const memory=sanitizeMemory(profile);if(!memory.consent||!memory.alertsConsent){feedback('Opt in to alerts first under My preferences');edit();return}
  const added=addWatch(watches,product,{consent:true,kind:'price_drop',targetPrice:product.price?Math.round(product.price*0.9):null});watches=added.watches;store();render(false);
  feedback('Watching '+(productDisplay(product).title||'this product')+'. Live prices are not connected yet, so no alert can be sent yet.')},'icon-toggle feedback-toggle');
 watch.append(icon('bell'),el('span','sr-only','Watch for price drop'));watch.setAttribute('aria-label','Watch for a price drop: '+productDisplay(product).title);watch.title='Watch for price drop (alerts opt-in)';
 wrap.append(up,down,watch);return wrap;
}
function card(p,enterIndex){
 const a=el('article','product min-w-0');a.dataset.productId=p.id;
 if(enterIndex!==undefined&&enterIndex!==null){a.classList.add('card-enter');a.style.setProperty('--enter-delay',Math.min(enterIndex,4)*30+'ms')}
 const disp=productDisplay(p);
 const cardTitle=el('h3','card-name',disp.title);if(disp.rawTitle&&disp.rawTitle!==disp.title)cardTitle.title=disp.rawTitle;
 a.append(shoppingUI.productImage(p),el('small','subtle card-category',[p.category,p.product_type&&p.product_type!==p.category?p.product_type:null].filter(Boolean).join(' / ')),cardTitle);
 const specsNode=titleSpecsNode(disp);if(specsNode)a.append(specsNode);
 const brandLine=[displayBrand(p.brand),p.model&&p.model!==disp.modelCode&&!disp.title.includes(p.model)?p.model:null].filter(Boolean).join(' · ');
 if(brandLine)a.append(el('div','subtle card-brand',brandLine));
 if(p.labels?.length){const labels=el('div','recommendation-labels');p.labels.slice(0,2).forEach(x=>labels.append(el('span','rec-label',x)));a.append(labels)}
 const price=el('div','price-row');price.append(el('strong','price',money(p.price,p.currency)));if(p.original_price!=null&&p.original_price>p.price)price.append(el('s','subtle',money(p.original_price,p.currency)));if(p.discount!=null)price.append(el('span','rec-label',p.discount+'% off'));a.append(price,el('div','subtle card-snapshot',priceKindLabel(p)+(p.snapshot?' • '+p.snapshot:'')));
 const rating=el('div','rating-line');const star=icon('star');star.classList.add('rating-star');rating.append(star,document.createTextNode(p.rating!=null?p.rating+'/5 · '+(p.review_count!=null?p.review_count+' reviews':'review count missing'):'No rating saved'));a.append(rating);
 if(p.reason)a.append(el('p','reason',plainText(p.reason)));
 if(p.personal_rank_reasons?.length)a.append(el('p','subtle personal-reason','For you: '+p.personal_rank_reasons.slice(0,3).join(' • ')));
 if(p.feedback_rank_reason)a.append(el('p','subtle personal-reason',p.feedback_rank_reason));
 if(p.visual_confidence)a.append(el('p','subtle confidence-label',p.visual_confidence.label+' — similar look only'));
 else if(p.visual_similarity!=null)a.append(el('p','subtle confidence-label',imageConfidence(p.visual_similarity).label+' — similar look only'));
 /* Evidence collapses behind one disclosure so the card scans as
    photo → name → price → one reason → rating. Nothing is dropped. */
 const evidence=[];
 const specs=readableSpecs(p.specs,4);
 if(specs.length)evidence.push(el('div','spec',specs.join(' • ')));
 const pros=[...(p.pros||[]),...(p.advantages||[])].filter(Boolean).slice(0,3),cons=[...(p.cons||[]),...(p.limitations||[])].filter(Boolean).slice(0,3);
 if(pros.length||cons.length){const pc=el('div','pros-cons');if(pros.length){const ul=el('ul','pros');pros.forEach(x=>ul.append(el('li','',typeof x==='string'?x:x.fact||String(x))));pc.append(el('strong','','Good points'),ul)}if(cons.length){const ul=el('ul','cons');cons.forEach(x=>ul.append(el('li','',typeof x==='string'?x:x.fact||String(x))));pc.append(el('strong','','Watch out'),ul)}evidence.push(pc)}
 /* No unexplained score on the card: the reason line says why. */
 if(p.variant_colours?.length>1)evidence.push(el('div','subtle','Colour variants: '+p.variant_colours.join(', ')));
 if(p.condition_label)evidence.push(el('div','subtle',p.condition_label));
 if(p.matched?.length)evidence.push(el('div','matched','Matches: '+p.matched.slice(0,4).join(', ')));
 if(p.unknown?.length)evidence.push(el('div','unknown','Not given: '+p.unknown.slice(0,4).join(', ')));
 try{const u=new URL(p.source);if(u.protocol==='https:'&&!u.username&&!u.password&&u.hostname==='www.kaggle.com'){const link=el('a','source','See where this came from');link.href=u.href;link.target='_blank';link.rel='noopener noreferrer';evidence.push(link)}}catch{}
 if(evidence.length){const details=el('details','card-evidence');details.append(el('summary','','Why this one?'),...evidence);a.append(details)}
 const actions=el('div','product-actions');
 const saveButton=btn('',()=>toggleSave(p,saveButton),'icon-toggle heart-toggle');
 const compareButton=btn('',()=>toggleCompare(p,compareButton),'icon-toggle compare-toggle');
 saveButton.dataset.cardAction='save';compareButton.dataset.cardAction='compare';
 saveButton.dataset.productId=p.id;compareButton.dataset.productId=p.id;
 saveButton.dataset.productName=disp.title;compareButton.dataset.productName=disp.title;
 saveButton.append(icon('heart'),el('span','sr-only','Save'));
 compareButton.append(icon('compare'),el('span','sr-only','Compare'));
 const detailsButton=btn('View details',null,'text-button card-details');detailsButton.onclick=()=>shoppingUI.openDetails(p,a.querySelector('.product-photo img'),detailsButton);
 const selectButton=btn('Select to buy',()=>{if($('modal').open)$('modal').close();send('Select '+productDisplay(p).title,{type:'purchase_select',product_id:p.id})},'action card-primary');
 actions.append(selectButton,detailsButton,el('span','actions-spacer'),saveButton,compareButton);
 a.append(cardFeedback(p));
 a.append(actions);
 /* State sync after insertion so this card matches every other copy. */
 queueMicrotask(()=>syncCardStates(p.id));
 return a
}
function reviewInsights(d){
 const box=el('details','review-insights');box.append(el('summary','','Reviews'),el('p','subtle',plainText(d.message||'')));
 const gate=d.evidence_gate||reviewEvidenceLabel({analyzed:d.analyzed_review_count||d.intelligence?.analyzed_reviews||0,sourceCount:d.intelligence?.source_count||0});
 if(d.display_status==='insufficient_evidence'||gate.level==='insufficient'||gate.status==='insufficient_evidence'){box.append(el('p','unknown','Not enough reviews to summarise.'),el('p','subtle',plainText(gate.message||gate.detail||'')));return box}
 const i=d.intelligence;if(!i)return box;
 box.append(el('p','','Based on '+i.analyzed_reviews+' reviews.'));
 for(const [key,value] of Object.entries(i.credibility_counts||{}))box.append(el('p','subtle',specLabel(key)+': '+value));
 for(const a of (i.aspects||[]).slice(0,4))box.append(el('p','subtle',specLabel(a.aspect)+': '+Object.entries(a).filter(([k])=>k!=='aspect').map(([k,v])=>specLabel(k)+' '+v).join(', ')));
 for(const [key,value] of Object.entries(i.suspicious_patterns||{}))if(value)box.append(el('p','subtle',specLabel(key)+': '+value));
 box.append(el('p','subtle',plainText(i.limitations||'')));return box;
}
function purchasePanel(info,isLatest){
 const disp=productDisplay(info);
 const panel=el('section','purchase-panel');panel.append(el('h3','','Your pick'),el('strong','',disp.title));
 const specsNode=titleSpecsNode(disp,8);if(specsNode)panel.append(specsNode);
 panel.append(el('p','price',money(info.price,info.currency)),el('p','subtle','Old saved (historical) price'+(info.snapshot?' • '+info.snapshot:'')+(info.retailer?' • '+info.retailer:'')),el('p','subtle',plainText(info.note||'')));
 panel.prepend(shoppingUI.productImage({image:info.image,name:info.name,display_title:disp.title,images:info.image?[info.image]:[],category:info.category},true))
 const actions=el('div','chips');
 if(info.status==='selected'&&isLatest){const confirm=btn('Confirm selection',()=>send('Confirm selection',{type:'purchase_confirm'}),'action'),cancel=btn('Cancel',()=>send('Cancel selection',{type:'purchase_cancel'}),'choice');confirm.disabled=cancel.disabled=busy;actions.append(confirm,cancel)}
 if(info.status==='confirmed'&&info.url){try{const u=new URL(info.url);if(u.protocol==='https:'&&!u.username&&!u.password&&['flipkart.com','www.flipkart.com','amazon.in','www.amazon.in'].includes(u.hostname)){const a=el('a','action',info.retailer==='Flipkart'?'View on Flipkart':'Open product page');a.href=u.href;a.target='_blank';a.rel='noopener noreferrer';actions.append(a)}}catch{}}
 panel.append(actions);return panel;
}
function showTable(data){
 const section=el('section','comparison-section');section.append(el('h3','','Compare your shortlist'));
 const tools=el('div','comparison-toolbar'),wrap=el('div','comparison');wrap.tabIndex=0;wrap.setAttribute('aria-label','Scroll to compare product details');
 let shown=data.products.map((_,i)=>i).slice(0,matchMedia('(max-width: 768px)').matches?2:4),highlight=true,diffOnly=false;
 const toggle=btn('Highlight differences',()=>{highlight=!highlight;toggle.setAttribute('aria-pressed',String(highlight));draw()},'choice');toggle.setAttribute('aria-pressed','true');
 const add=btn('Add product',()=>{const next=data.products.findIndex((_,i)=>!shown.includes(i));if(next>=0){shown.push(next);draw();add.disabled=!data.products.some((_,i)=>!shown.includes(i));add.textContent=add.disabled?'All products shown':'Add product'}},'choice');add.disabled=shown.length>=data.products.length;if(add.disabled)add.textContent='All products shown';
 const diffToggle=btn('Differences only',()=>{diffOnly=!diffOnly;diffToggle.setAttribute('aria-pressed',String(diffOnly));draw()},'choice');diffToggle.setAttribute('aria-pressed','false');
 const copyTable=btn('Copy comparison',async()=>{try{await navigator.clipboard.writeText(comparisonMarkdown(data,shown,diffOnly));feedback('Comparison copied')}catch{feedback('Copy unavailable in this browser')}},'choice');
 tools.append(toggle,diffToggle,copyTable,add);section.append(tools,wrap,el('p','subtle',plainText(data.note||'')));if(data.best_match?.name||data.best_match?.display_title||data.best_match_reasons?.length){const bm=el('section','recommendation-conclusion');bm.append(el('h3','','Best match for you'+((data.best_match?.name||data.best_match?.display_title)?': '+productDisplay(data.best_match).title:'')));(data.best_match_reasons||data.best_match?.reasons||[]).slice(0,4).forEach(r=>bm.append(el('p','',plainText(r))));section.append(bm)}const verdictText=data.verdict||data.conclusion;if(verdictText){const v=el('section','recommendation-conclusion');v.append(el('h3','','My suggestion'));verdictText.split('\n\n').forEach(part=>v.append(el('p','reply-text',plainText(part))));section.append(v)}
 function draw(){const table=el('table');table.style.setProperty('--comparison-columns',shown.length);table.classList.toggle('extra-products',shown.length>2);const thead=el('thead'),head=el('tr');head.append(el('th','','Detail'));head.firstChild.scope='col';
 for(const i of shown){const p=data.products[i],th=el('th');th.scope='col';const disp=productDisplay(p);th.append(shoppingUI.productImage(p,true),el('span','comparison-name',disp.title));const specsNode=titleSpecsNode(disp,4);if(specsNode)th.append(specsNode);th.append(el('strong','comparison-price',money(p.price,p.currency)));
 th.append(...(shown.length>2?[(()=>{const remove=btn('Remove',()=>{shown=shown.filter(x=>x!==i);draw()},'choice');remove.setAttribute('aria-label','Remove '+productDisplay(p).title+' from comparison');return remove})()]:[]),btn('Select to buy',()=>send('Select '+productDisplay(p).title,{type:'purchase_select',product_id:p.id}),'choice'));head.append(th)}
 thead.append(head);table.append(thead);const body=el('tbody');
 const differs=differingRows(data.rows,shown);let hiddenRows=0;data.rows.forEach((row,ri)=>{if(diffOnly&&!differs[ri]){hiddenRows++;return}const tr=el('tr'),label=el('th','',row.label);label.scope='row';tr.append(label,...shown.map(i=>{const v=row.values[i];return el('td',highlight&&differs[ri]&&v!=='Not recorded'?'different':'',v)}));body.append(tr)});
 const insight=el('tr'),label=el('th','','Reviews');label.scope='row';insight.append(label);for(const i of shown){const p=data.products[i],td=el('td'),b=btn('See reviews',async()=>{b.disabled=true;try{td.replaceChildren(reviewInsights(await api('/api/v3/products/'+encodeURIComponent(p.id)+'/reviews')));td.querySelector('details').open=true}catch(e){b.disabled=false;td.append(el('p','subtle',e.message))}},'choice');td.append(b);insight.append(td)}body.append(insight);table.append(body);wrap.replaceChildren(table);if(diffOnly)wrap.append(el('p','subtle diff-note',hiddenRows?hiddenRows+' same row'+(hiddenRows===1?'':'s')+' hidden. Turn off Differences only to see all.':'Every row is different.'));
 }draw();return section;
}
let lastRenderedMessageKey='',stickToBottom=true,forceScroll=false,visibleMessages=MESSAGE_WINDOW,windowSessionId='';
$('content').addEventListener('scroll',()=>{stickToBottom=isNearBottom($('content'));$('jumpLatest').hidden=stickToBottom||!active?.messages.length},{passive:true});
$('jumpLatest').onclick=()=>{stickToBottom=true;$('jumpLatest').hidden=true;$('content').scrollTo({top:$('content').scrollHeight,behavior:motionProfile==='reduced'?'instant':'smooth'})};
function announce(text){const a=$('announcer');a.textContent='';requestAnimationFrame(()=>{a.textContent=String(text||'').slice(0,300)})}
function inlineNodes(tokens){return tokens.map(t=>{if(t.kind==='strong')return el('strong','',t.text);if(t.kind==='em')return el('em','',t.text);if(t.kind==='code')return el('code','',t.text);if(t.kind==='link'){const a=el('a','source-inline',t.text);a.href=t.href;a.target='_blank';a.rel='noopener noreferrer';return a}return document.createTextNode(t.text)})}
function markdownNode(text){const box=el('div','reply-text markdown');for(const b of parseMarkdown(text)){if(b.kind==='heading'){const h=el('h'+Math.min(4,b.level+1),'md-heading');h.append(...inlineNodes(b.tokens));box.append(h)}else if(b.kind==='list'){const list=el(b.ordered?'ol':'ul','md-list');for(const item of b.items){const li=el('li');li.append(...inlineNodes(item));list.append(li)}box.append(list)}else if(b.kind==='quote'){const q=el('blockquote','md-quote');for(const item of b.items){const p=el('p');p.append(...inlineNodes(item));q.append(p)}box.append(q)}else if(b.kind==='table'){const wrap=el('div','md-table-wrap');wrap.tabIndex=0;wrap.setAttribute('aria-label','Table from response');const table=el('table','md-table'),thead=el('thead'),hrow=el('tr');for(const cell of b.head){const th=el('th');th.scope='col';th.append(...inlineNodes(cell));hrow.append(th)}thead.append(hrow);const tbody=el('tbody');for(const row of b.rows){const tr=el('tr');for(const cell of row){const td=el('td');td.append(...inlineNodes(cell));tr.append(td)}tbody.append(tr)}table.append(thead,tbody);wrap.append(table);box.append(wrap)}else{const p=el('p');p.append(...inlineNodes(b.tokens));box.append(p)}}return box}
function chipGroup(options,label){const g=el('div','chips');g.setAttribute('role','group');if(label)g.setAttribute('aria-label',label);for(const o of options){const b=btn(o.label,()=>send(o.value),'choice');b.disabled=busy;g.append(b)}return g}
function specTable(comp){const wrap=el('div','spec-table-wrap');wrap.tabIndex=0;wrap.setAttribute('aria-label',comp.title);const table=el('table','spec-table'),body=el('tbody');for(const row of comp.rows){const tr=el('tr'),th=el('th','',row.label);th.scope='row';tr.append(th,el('td','',row.value));body.append(tr)}table.append(body);wrap.append(el('h3','',comp.title),table);return wrap}
function statePanel(kind,content,m,index,isLatest){const panel=el('section','state-panel '+kind);panel.setAttribute('role',kind==='error_state'?'alert':'status');panel.append(el('p','',content));if(kind==='error_state'&&isLatest&&active.messages[index-1]?.before&&!busy)panel.append(btn('Retry',()=>replay(index-1,active.messages[index-1].text),'action'));return panel}

/* ---- Generative UI renderers (validated components only) ----
   Charts draw real numbers from the component; every chart also has
   a plain-text list for screen readers and copy/share fallback. */
function chartNode(comp){
 const section=el('section','gen-chart');section.append(el('h3','',comp.title));
 const points=comp.series.flatMap(s=>s.points);
 const max=Math.max(...points.map(p=>p.value),1);
 if(comp.chart_kind==='radar'){
  const axes=comp.series[0].points.map(p=>p.label),size=220,c=size/2,r=78;
  const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
  svg.setAttribute('viewBox',`0 0 ${size} ${size}`);svg.setAttribute('class','radar-svg');
  svg.setAttribute('role','img');svg.setAttribute('aria-label',comp.title);
  comp.series.forEach((series,si)=>{
   const pts=axes.map((axis,i)=>{
    const point=series.points.find(p=>p.label===axis),value=point?point.value:0;
    const angle=(Math.PI*2*i/axes.length)-Math.PI/2;
    return (c+r*value/100*Math.cos(angle)).toFixed(1)+','+(c+r*value/100*Math.sin(angle)).toFixed(1);
   }).join(' ');
   const poly=document.createElementNS('http://www.w3.org/2000/svg','polygon');
   poly.setAttribute('points',pts);poly.setAttribute('class','radar-series radar-'+si);
   svg.append(poly);
  });
  axes.forEach((axis,i)=>{
   const angle=(Math.PI*2*i/axes.length)-Math.PI/2;
   const label=document.createElementNS('http://www.w3.org/2000/svg','text');
   label.setAttribute('x',(c+(r+16)*Math.cos(angle)).toFixed(1));
   label.setAttribute('y',(c+(r+16)*Math.sin(angle)).toFixed(1));
   label.setAttribute('text-anchor','middle');label.textContent=axis;svg.append(label);
  });
  section.append(svg);
 }else if(comp.chart_kind==='line'){
  const series=comp.series[0],w=320,h=140,pad=24;
  const values=series.points.map(p=>p.value),lo=Math.min(...values),hi=Math.max(...values);
  const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
  svg.setAttribute('viewBox',`0 0 ${w} ${h}`);svg.setAttribute('class','line-svg');
  svg.setAttribute('role','img');svg.setAttribute('aria-label',comp.title);
  const pts=series.points.map((p,i)=>{
   const x=pad+i*(w-2*pad)/Math.max(1,series.points.length-1);
   const y=hi===lo?h/2:h-pad-(p.value-lo)/(hi-lo)*(h-2*pad);
   return x.toFixed(1)+','+y.toFixed(1);
  }).join(' ');
  const line=document.createElementNS('http://www.w3.org/2000/svg','polyline');
  line.setAttribute('points',pts);line.setAttribute('class','line-series');svg.append(line);
  section.append(svg);
 }else{
  for(const series of comp.series){
   if(comp.series.length>1)section.append(el('h4','',series.label));
   for(const point of series.points){
    const row=el('div','chart-row');
    row.append(el('span','chart-label',point.label));
    const track=el('div','chart-track'),bar=el('div','chart-bar');
    bar.style.width=Math.max(2,Math.round(100*point.value/max))+'%';
    track.append(bar);row.append(track,
     el('span','chart-value',(comp.unit==='₹'?'₹':'')+point.value.toLocaleString('en-IN')+(comp.unit&&comp.unit!=='₹'?' '+comp.unit:'')));
    section.append(row);
   }
  }
 }
 const legend=comp.series.map(s=>s.label).join(' · ');
 if(comp.chart_kind==='radar'&&legend)section.append(el('p','subtle',legend));
 if(comp.note)section.append(el('p','subtle',comp.note));
 if(comp.source)section.append(el('p','subtle','Source: '+comp.source+(comp.freshness==='historical'?' (old saved prices)':'')));
 const details=el('details','chart-text');details.append(el('summary','','Chart as text'),
  el('pre','',plainTextFallback([comp],{})));section.append(details);
 return section;
}
function dataTableNode(comp){
 const section=el('section','gen-table-section');
 if(comp.title)section.append(el('h3','',comp.title));
 let rows=comp.rows.map(r=>({...r})),sortKey=null,sortDir=1,filter='';
 const tools=el('div','comparison-toolbar');
 const draw=()=>{
  let shown=rows.filter(r=>!filter||Object.values(r.cells).join(' ').toLowerCase().includes(filter));
  if(sortKey)shown=[...shown].sort((a,b)=>{
   const av=a.cells[sortKey]??'',bv=b.cells[sortKey]??'';
   const an=Number(String(av).replace(/[^0-9.-]/g,'')),bn=Number(String(bv).replace(/[^0-9.-]/g,''));
   const cmp=Number.isFinite(an)&&Number.isFinite(bn)&&String(av).match(/\d/)&&String(bv).match(/\d/)?an-bn:String(av).localeCompare(String(bv));
   return cmp*sortDir;
  });
  const wrap=el('div','comparison gen-table-wrap');wrap.tabIndex=0;
  wrap.setAttribute('aria-label','Scroll to see the full table');
  const table=el('table');if(comp.sticky_first_column)table.classList.add('sticky-first');
  const thead=el('thead'),head=el('tr');
  comp.columns.forEach(col=>{
   const th=el('th');th.scope='col';
   if(comp.sortable&&col.sortable!==false){
    const b=btn(col.label+(sortKey===col.key?(sortDir>0?' ↑':' ↓'):''),()=>{
     if(sortKey===col.key)sortDir*=-1;else{sortKey=col.key;sortDir=1}draw();
    },'choice table-sort');b.setAttribute('aria-label','Sort by '+col.label);th.append(b);
   }else th.textContent=col.label;
   head.append(th);
  });
  thead.append(head);table.append(thead);
  const body=el('tbody');
  shown.forEach(row=>{
   const tr=el('tr'),values=comp.columns.slice(1).map(c=>row.cells[c.key]);
   const differs=comp.highlight_differences&&new Set(values.filter(v=>v&&v!=='Not recorded')).size>1;
   comp.columns.forEach((col,i)=>{
    const cell=el(i===0?'th':'td',differs&&i>0?'different':'',row.cells[col.key]??'Not recorded');
    if(i===0)cell.scope='row';tr.append(cell);
   });
   body.append(tr);
  });
  table.append(body);wrap.append(table);
  section.querySelector('.gen-table-wrap')?.replaceWith(wrap);
  if(!section.contains(wrap))section.append(wrap);
  const note=section.querySelector('.gen-table-note');
  if(note)note.textContent=shown.length+' of '+rows.length+' rows shown.';
 };
 if(comp.filterable){
  const input=el('input','gen-table-filter');input.type='search';
  input.placeholder='Filter rows…';input.setAttribute('aria-label','Filter table rows');
  input.oninput=()=>{filter=input.value.trim().toLowerCase();draw()};
  tools.append(input);
 }
 section.append(tools,el('p','subtle gen-table-note',''));
 draw();return section;
}
function galleryNode(comp){
 const section=el('section','gen-gallery');
 if(comp.title)section.append(el('h3','',comp.title));
 const main=el('img','gallery-main');main.src=comp.images[0].url;
 main.alt=comp.images[0].alt||comp.title||'Product photo';main.loading='lazy';
 section.append(main);
 if(comp.images.length>1){
  const thumbs=el('div','gallery-thumbs');
  comp.images.forEach((image,i)=>{
   const b=btn('',()=>{main.src=image.url;main.alt=image.alt||'Product photo'},'gallery-thumb');
   const img=el('img');img.src=image.url;img.alt='';img.loading='lazy';b.append(img);
   b.setAttribute('aria-label','Show photo '+(i+1));thumbs.append(b);
  });
  section.append(thumbs);
 }
 return section;
}
function variantNode(comp){
 const section=el('section','gen-variants');section.append(el('h3','',comp.title||'Choose a variant'));
 const chosen={};
 comp.groups.forEach(group=>{
  section.append(el('h4','',group.name));
  const chips=el('div','chips');chips.setAttribute('role','group');chips.setAttribute('aria-label',group.name);
  group.options.forEach(option=>{
   const b=btn(option,()=>{
    chosen[group.name]=option;
    chips.querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));
   },'choice');b.setAttribute('aria-pressed','false');chips.append(b);
  });
  section.append(chips);
 });
 const apply=btn('Show this variant',()=>{
  const parts=Object.entries(chosen).map(([k,v])=>k+': '+v);
  send('Show '+productDisplay(comp.product).title+(parts.length?' ('+parts.join(', ')+')':''));
 },'action');section.append(apply);return section;
}
function filterFormNode(comp){
 const form=el('form','gen-filter-form');
 if(comp.title)form.append(el('h3','',comp.title));
 const controls={};
 comp.fields.forEach(field=>{
  const label=el('label','gen-field',field.label);let control;
  if(field.kind==='select'){
   control=el('select');control.append(new Option('Any',''));
   field.options.forEach(o=>control.append(new Option(o,o)));
   if(field.value)control.value=String(field.value);
  }else if(field.kind==='range'){
   control=el('input');control.type='number';control.inputMode='numeric';
   if(field.min!=null)control.min=field.min;if(field.max!=null)control.max=field.max;
   if(field.value!=null)control.value=field.value;control.placeholder='No limit';
  }else if(field.kind==='radio'||field.kind==='checkbox'){
   control=el('div','chips');
   field.options.forEach(option=>{
    const wrap=el('label','gen-check'),input=el('input');
    input.type=field.kind;input.name=field.name;input.value=option;
    wrap.append(input,document.createTextNode(option));control.append(wrap);
   });
  }else{control=el('input');control.type='text';if(field.value)control.value=String(field.value)}
  control.name=field.name;controls[field.name]={field,control};
  label.append(control);form.append(label);
 });
 const submit=el('button','action',comp.submit_label||'Show products');submit.type='submit';
 form.append(submit);
 form.onsubmit=e=>{
  e.preventDefault();const parts=[];
  for(const{field,control}of Object.values(controls)){
   if(field.kind==='radio'||field.kind==='checkbox'){
    const picked=[...control.querySelectorAll('input:checked')].map(i=>i.value);
    if(picked.length)parts.push(field.label+': '+picked.join(', '));
   }else if(control.value)parts.push(field.kind==='range'&&field.name==='budget_max'
    ?'under ₹'+Number(control.value).toLocaleString('en-IN')
    :field.label+': '+control.value);
  }
  send(parts.length?'Show products — '+parts.join(', '):'Show products');
 };
 return form;
}
function prosConsNode(comp){
 const section=el('section','gen-pros-cons');
 if(comp.title)section.append(el('h3','',comp.title));
 if(comp.pros.length){section.append(el('h4','','Good points'));
  const ul=el('ul','pros');comp.pros.forEach(x=>ul.append(el('li','',x)));section.append(ul)}
 if(comp.cons.length){section.append(el('h4','','Watch out'));
  const ul=el('ul','cons');comp.cons.forEach(x=>ul.append(el('li','',x)));section.append(ul)}
 return section;
}
function sourceFreshnessNode(comp){
 const section=el('section','gen-sources');
 section.append(el('h4','',comp.title||'Where this came from'));
 comp.sources.forEach(source=>{
  const label={historical:'old saved prices',live:'live',observed:'seen earlier',unknown:'date not known'}[source.freshness];
  const line=el('p','subtle',source.label+' · '+label+(source.note?' — '+source.note:''));
  if(source.url){const a=el('a','source','Open source');a.href=source.url;a.target='_blank';a.rel='noopener noreferrer';line.append(' ',a)}
  section.append(line);
 });
 return section;
}
function shareNode(comp,m){
 const section=el('section','gen-share');section.append(el('h4','',comp.title||'Share this chat'));
 const chips=el('div','chips');
 const text=()=>plainTextFallback(validateUiPlan(m.ui_plan,m,true)||[],m)||m.text||'';
 const copy=async(value,label)=>{
  try{await navigator.clipboard.writeText(value);feedback(label)}
  catch{feedback('Copy is not available in this browser')}
 };
 comp.actions.forEach(action=>{
  if(action==='copy_text')chips.append(btn('Copy answer',()=>copy(text(),'Answer copied'),'choice'));
  else if(action==='copy_link'&&comp.share_url)chips.append(btn('Copy link',()=>copy(comp.share_url,'Link copied'),'choice'));
  else if(action==='native_share')chips.append(btn('Share…',async()=>{
   if(navigator.share){try{await navigator.share({title:'ShopSmart AI',text:text(),url:comp.share_url||undefined})}catch{}}
   else copy(text(),'Answer copied');
  },'choice'));
  else if(action==='download_text')chips.append(btn('Download text',()=>{
   const blob=new Blob([text()],{type:'text/plain'});
   const a=el('a');a.href=URL.createObjectURL(blob);a.download='shopsmart-chat.txt';
   document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
  },'choice'));
 });
 section.append(chips);return section;
}
function productListNode(comp,isLatest){
 const wrap=el('section','gen-product-list');
 if(comp.title)wrap.append(el('h3','',comp.title));
 const list=el('div',comp.type==='product_carousel'?'product-carousel':'results product-grid');
 comp.products.forEach((p,i)=>list.append(card(p,isLatest?i:null)));
 wrap.append(list);return wrap;
}
function renderComponent(comp,m,index,isLatest){
 switch(comp.type){
  case 'text':return el('p','reply-text',comp.content);
  case 'markdown':return markdownNode(comp.content);
  case 'product_cards':{const g=el('div','results');comp.products.forEach((p,i)=>g.append(card(p,isLatest?i:null)));return g}
  case 'budget_slider':return shoppingUI.budgetSlider(comp.data,busy);
  case 'category_selector':return chipGroup(comp.options,'Choose a category');
  case 'filter_chips':return comp.refinements?shoppingUI.refinements(comp.refinements,busy):chipGroup(comp.options,'Filter results');
  case 'quick_replies':return chipGroup(comp.options,'Suggested replies');
  case 'comparison_table':return showTable(comp.data);
  case 'spec_table':return specTable(comp);
  case 'review_summary':return comp.data?reviewInsights(comp.data):el('p','subtle',comp.text);
  case 'clarification':{const box=el('div','clarification');if(comp.question&&comp.question!==m.text)box.append(el('p','subtle',comp.question));if(comp.options.length)box.append(chipGroup(comp.options,'Answer options'));return box}
  case 'empty_state':case 'error_state':return statePanel(comp.type,comp.content,m,index,isLatest);
  case 'chart':return chartNode(comp);
  case 'data_table':return dataTableNode(comp);
  case 'product_carousel':case 'product_grid':return productListNode(comp,isLatest);
  case 'image_gallery':return galleryNode(comp);
  case 'variant_selector':return variantNode(comp);
  case 'filter_form':return filterFormNode(comp);
  case 'pros_cons':return prosConsNode(comp);
  case 'source_freshness':return sourceFreshnessNode(comp);
  case 'share_conversation':return shareNode(comp,m);
  case 'purchase_links':{if(comp.purchase)return purchasePanel(comp.purchase,isLatest);const g=el('div','chips');for(const l of comp.links){const a=el('a','action',l.retailer?l.label+' · '+l.retailer:l.label);a.href=l.url;a.target='_blank';a.rel='noopener noreferrer';g.append(a)}return g}
  default:return null;
 }
}
function messageActions(m,index,isLatest){
 const actions=el('div','message-actions');
 if(m.text)actions.append(btn('Copy',async()=>{try{await navigator.clipboard.writeText(plainTextFallback(validateUiPlan(m.ui_plan,m,true)||[],m)||m.text);feedback('Response copied')}catch{const ta=el('textarea');ta.value=m.text;document.body.append(ta);ta.select();const ok=document.execCommand?.('copy');ta.remove();feedback(ok?'Response copied':'Copy unavailable in this browser')}announce('Response copied')},'choice'));
 if(isLatest&&active.messages[index-1]?.before&&!busy)actions.append(btn(m.error||m.stopped?'Retry':'Regenerate',()=>replay(index-1,active.messages[index-1].text),'choice'));
 return actions.children.length?actions:null;
}
function sourcesNode(m){
 if(!m.sources?.length)return null;
 const group=el('section','web-sources');group.append(el('h4','','Web sources'));
 m.sources.forEach((source,i)=>{try{const u=new URL(source.url);if(u.protocol!=='https:'||u.username||u.password)return;const item=el('div','web-source');const a=el('a','source','['+(i+1)+'] '+source.title);a.href=u.href;a.target='_blank';a.rel='noopener noreferrer';item.append(a,el('small','subtle',source.domain||u.hostname),el('p','subtle',source.snippet));group.append(item)}catch{}});
 return group.children.length>1?group:null;
}
function renderAssistant(m,index){
 const isLatest=index===active.messages.length-1;
 const outer=el('div','message assistant'),avatar=el('img','botmark');avatar.src='./shopsmart.svg';avatar.alt='';avatar.width=34;avatar.height=34;outer.append(avatar);
 const r=el('div','response');
 if(m.authRequired){r.append(el('p','reply-text',m.text));const cta=el('div','chips');cta.append(btn('Sign in to continue',()=>account('signin'),'action'),btn('Browse the catalog instead',()=>browseCatalog(),'choice'));r.append(cta)}
 else{
  const plan=validateUiPlan(m.ui_plan,m,isLatest);
  if(plan){
   // Plan controls layout for every covered component type. Only evidence/
   // extras with no component type (sources, bundles, trade-offs) append.
   for(const comp of plan){const node=renderComponent(comp,m,index,isLatest);if(node)r.append(node)}
   if(m.bundles?.length)r.append(bundleList(m.bundles));
   if(m.tradeoffs?.length)r.append(tradeoffList(m.tradeoffs));
   const src=sourcesNode(m);if(src)r.append(src);
   if(isLatest&&!plan.some(c=>['quick_replies','clarification'].includes(c.type))){const follow=suggestedFollowups(m);if(follow.length&&!busy)r.append(chipGroup(follow,'Suggested follow-ups'))}
  }else{
   // Legacy fallback (no ui_plan): same data gates, no stale interactive UI.
   const greeting=Array.isArray(m.intents)&&m.intents.some(i=>['greeting','chitchat','help'].includes(String(i).toLowerCase()));
   if(m.text)r.append(el('p','reply-text',m.text));
   const clarOptions=isLatest?normalizeOptions((typeof m.clarification==='object'?m.clarification?.options??m.clarification?.choices:null),6):[];
   const clarQuestion=typeof m.clarification==='string'?m.clarification:m.clarification?.question;
   if(clarQuestion&&clarQuestion!==m.text)r.append(el('p','subtle',clarQuestion));
   if(clarOptions.length)r.append(chipGroup(clarOptions,'Answer options'));
   const src=sourcesNode(m);if(src)r.append(src);
   const choiceOptions=isLatest&&!clarOptions.length?normalizeOptions(m.choices,6):[];
   if(choiceOptions.length)r.append(chipGroup(choiceOptions,'Suggested replies'));
   if(!greeting&&m.budget_slider&&isLatest)r.append(shoppingUI.budgetSlider(m.budget_slider,busy));
   if(!greeting&&m.products?.length){const g=el('div','results');m.products.forEach((p,i)=>g.append(card(p,isLatest?i:null)));r.append(g)}
   if(m.bundles?.length)r.append(bundleList(m.bundles));
   if(!greeting&&m.comparison?.products?.length>=2)r.append(showTable(m.comparison));
   if(m.purchase)r.append(purchasePanel(m.purchase,isLatest));
   if(m.review_insights)r.append(reviewInsights(m.review_insights));
   if(m.tradeoffs?.length)r.append(tradeoffList(m.tradeoffs));
   if(m.conclusion&&m.conclusion!==m.comparison?.verdict&&m.conclusion!==m.comparison?.conclusion){const verdict=el('section','recommendation-conclusion');verdict.append(el('h3','','My suggestion'));m.conclusion.split('\n\n').forEach(part=>verdict.append(el('p','reply-text',plainText(part))));r.append(verdict)}
   if(isLatest&&m.refinements&&!greeting)r.append(shoppingUI.refinements(m.refinements,busy));if(isLatest&&!greeting&&!clarOptions.length&&!choiceOptions.length&&!busy){const follow=suggestedFollowups(m);if(follow.length)r.append(chipGroup(follow,'Suggested follow-ups'))}
  }
 }
 if(isLatest&&m.experience&&!m.authRequired&&!m.error){
  const exp=m.experience;
  if(exp.next_clarification&&m.products?.length&&!busy){const box=el('div','clarification experience-clarification');box.append(el('p','subtle',exp.next_clarification.question));const opts=(exp.next_clarification.options||[]).map(o=>({label:o,value:o}));if(opts.length)box.append(chipGroup(opts,'Answer options'));r.append(box)}
  if(exp.personal_ranking?.enabled)r.append(el('p','subtle experience-note',plainText(exp.personal_ranking.explanation)));
  if(m.products?.length&&exp.retailers?.blocked?.length)r.append(el('p','subtle experience-note','Live shop prices are not connected yet.'));
 }
 if(m.provider&&m.mode==='research')r.append(el('p','subtle provider-line','From online sources. Check the links above.'))
 const actions=messageActions(m,index,isLatest);if(actions)r.append(actions);
 outer.append(r);return outer;
}
function render(scroll=true){
 history();const list=$('messages');
 const focused=document.activeElement;const focusIndex=focused?.dataset?.cardAction&&list.contains(focused)?Array.from(list.querySelectorAll('[data-card-action]')).indexOf(focused):-1;
 list.replaceChildren();
 const empty=!active?.messages.length;
 const bottom=$('bottom'), composerHome=$('welcomeComposerSlot'), main=$('shopping');
 const destination=empty?composerHome:main;
 if(bottom.parentElement!==destination){
  const restoreFocus=bottom.contains(document.activeElement)?document.activeElement:null;
  destination.append(bottom); // keep the same input, voice and image controls in both views
  if(restoreFocus)restoreFocus.focus({preventScroll:true});
 }
 $('input').placeholder=empty?'e.g. Samsung phone with AMOLED under ₹25,000':'What else matters to you?';
 $('welcome').hidden=!empty;if(empty)renderHomeRecent();main.classList.toggle('welcome-mode',empty);syncAmbient();
 const allMessages=active?.messages||[];
 if(windowSessionId!==(active?.id||'')){windowSessionId=active?.id||'';visibleMessages=MESSAGE_WINDOW}
 const win=messageWindow(allMessages.length,visibleMessages);
 if(win.hidden){const earlier=btn('Show earlier messages ('+win.hidden+' hidden)',()=>{visibleMessages+=MESSAGE_WINDOW;render(false);document.querySelector('.earlier-messages')?.focus()},'choice earlier-messages');earlier.setAttribute('aria-label','Show '+Math.min(MESSAGE_WINDOW,win.hidden)+' earlier messages, '+win.hidden+' currently hidden');list.append(earlier)}
 allMessages.forEach((m,index)=>{
  if(index<win.start)return;
  if(m.role==='user'){const outer=el('div','message user');outer.append(el('span','user-text',cleanSelectMessage(m.text)));if(m.before&&!busy)outer.append(btn('Edit',()=>editMessage(index),'choice'));list.append(outer)}
  else list.append(renderAssistant(m,index));
 });
 const messageKey=(active?.id||'')+':'+(active?.messages.length||0);
 if(lastRenderedMessageKey!==messageKey){enter(list.lastElementChild);lastRenderedMessageKey=messageKey}
 if(focusIndex>=0)list.querySelectorAll('[data-card-action]')[focusIndex]?.focus({preventScroll:true});
 if(busy){const loading=el('div','shopping-loading');loading.setAttribute('role','status');const label=el('span','loading-label',streamSteps[streamSteps.length-1]||(compareBusy?'Comparing your shortlist…':'ShopSmart is thinking…'));loading.append(label);if(streamSteps.length>1){const steps=el('ol','status-steps');steps.setAttribute('aria-label','Progress so far');steps.replaceChildren(...streamSteps.map(step=>el('li','',step)));loading.append(steps)}loading.append(el('span','subtle status-meta',progressMetaText()));if(skeletonVisible){const skeleton=el('div','skeleton');skeleton.setAttribute('aria-hidden','true');skeleton.append(el('span'),el('span'),el('span'));loading.append(skeleton)}list.append(loading)}
 const p=active?.preferences||profile;
 const lines=Object.entries({Category:p.category,Budget:p.budget?money(p.budget):p.budget_answered?'No limit':null,Use:p.use_case||p.useCase,Size:p.size||p.criteria?.attributes?.size,Priorities:p.priorities?.join(', '),Brand:p.criteria?.brands?.length?p.criteria.brands.join(', '):p.brand,Product:p.product_type,Recipient:p.recipient,Occasion:p.occasion}).filter(([,v])=>v);
 $('prefList').replaceChildren(...(lines.length?lines.map(([k,v])=>{const l=el('div','pref-line');l.append(el('span','',k),el('strong','',v));return l}):[el('p','subtle','Your requirements will appear as we talk.')]));
 renderExperiencePanels();syncCompareUI();
 const canStop=busy&&Boolean(activeRequest),sendButton=$('send'),sendState=canStop?'stop':busy?'busy':'send';
 sendButton.disabled=busy&&!canStop;sendButton.setAttribute('aria-busy',String(busy));
 sendButton.classList.toggle('is-busy',busy);sendButton.classList.toggle('is-stop',canStop);
 sendButton.setAttribute('aria-label',canStop?'Stop generating':busy?'Working':'Send message');
 if(sendButton.dataset.state!==sendState){sendButton.dataset.state=sendState;sendButton.querySelector('.send-label').textContent=canStop?'Stop':busy?'Working':'Send';sendButton.querySelector('.send-icon').replaceChildren(icon(canStop?'stop':'arrow'));popButton(sendButton,'send-morph')}
 $('messages').setAttribute('aria-busy',String(busy));$('content').setAttribute('aria-busy',String(busy));
 // Composer stays editable while generating (ChatGPT-style); only Send waits.
 if(scroll&&(forceScroll||stickToBottom||empty))requestAnimationFrame(()=>{const c=$('content');c.scrollTop=empty?0:c.scrollHeight;stickToBottom=true;$('jumpLatest').hidden=true});
 else $('jumpLatest').hidden=stickToBottom||empty;
 forceScroll=false;
}
function replay(index,text){
 if(busy)return;const m=active.messages[index];if(!m?.before)return;
 active.preferences=structuredClone(m.before);active.serverSession=undefined;active.messages=active.messages.slice(0,index);
 if(!index)active.title=text.slice(0,70);send(text,m.text===text?m.action:undefined)
}
function editMessage(index){
 const input=el('textarea');input.value=active.messages[index].text;input.maxLength=2000;input.setAttribute('aria-label','Edit message');
 modal('Edit message',[input,btn('Send edited message',()=>{const text=input.value.trim();if(!text)return;$('modal').close();replay(index,text)},'action')])
}
async function send(t,action){if(busy||!t.trim())return;if(!active)newChat();t=t.trim();const history=active.messages.slice(-10).map(m=>({role:m.role,text:String(m.text||'').slice(0,900)}));const recent=active.messages.slice().reverse().find(m=>m.role==='assistant'&&m.products?.length)?.products?.map(p=>p.id)||[];if(!active.messages.length)active.title=t.slice(0,70);active.messages.push({role:'user',text:t,before:structuredClone(active.preferences||{}),action:action||null});$('input').value='';autogrow();busy=true;forceScroll=true;stickToBottom=true;activeRequest=new AbortController();addSession();$('inputStatus').textContent='';streamSteps=['Understanding your request…'];streamStartedAt=Date.now();startProgress();render();const wakeTimer=setTimeout(()=>{if(busy){const l=document.querySelector('.loading-label');if(l)l.textContent='Waking up… first answer can take a while.'}},6000);try{const d=await streamChat({message:t,preferences:{...active.preferences,memory:profile.consent===true?sanitizeMemory(profile):undefined},language:$('lang').value,shopping_mode:$('shopMode').value,history,recent_product_ids:recent.slice(0,12),session_id:active.serverSession||undefined,action:action||undefined},activeRequest.signal);active.serverSession=d.session_id||active.serverSession;active.preferences=d.preferences;active.messages.push({role:'assistant',...d});announce(d.text||'Response ready');}catch(err){active.messages.push(err.status===401?{role:'assistant',authRequired:true,text:'Sign in to chat with ShopSmart AI. Your message is saved in this conversation — sign in, then send it again. You can also browse the catalog without an account.'}:{role:'assistant',stopped:err.name==='AbortError',error:err.name!=='AbortError',text:err.name==='AbortError'?'Response stopped.':'Could not complete your request. Check your backend connection and try again. '+err.message});}finally{clearTimeout(wakeTimer);stopProgress();activeRequest=null;busy=false;forceScroll=stickToBottom;$('inputStatus').textContent='Type, speak, or search by image';store();render();if(matchMedia('(pointer:fine)').matches)$('input').focus()}}
let modalMode='',compareBusy=false,modalReturn=null;
function modal(title,children,mode='',opts={}){
 modalMode=mode;closeDrawers();
 if(opts.returnFocus||opts.scrollTop!==undefined)modalReturn={focus:opts.returnFocus,scrollTop:opts.scrollTop};
 $('modal').dataset.sharedPhoto=opts.sharedPhoto?'true':'false';
 const heading=el('h2','',title);heading.id='modalHeading';$('modalContent').replaceChildren(heading,...children);
 if(!$('modal').open)$('modal').showModal();
}
function showSaved(){const g=el('div','results');saved.forEach((p,i)=>g.append(card(p,i)));const actions=el('div','chips');if(saved.length)actions.append(btn('Clear shortlist',()=>{const cleared=saved;saved=[];store();showSaved();render(false);feedback('Shortlist cleared',{label:'Undo',fn:()=>{saved=restoreList(saved,cleared);store();render(false);if(modalMode==='saved')showSaved()}})},'choice'),btn('Compare selected',()=>{if(selected.length>=2){$('modal').close();$('compare').click()}else feedback('Select at least two products using Compare.')},'choice'));modal('Saved products',[actions,saved.length?g:el('p','subtle','Nothing saved yet. Save recommended products to revisit them here.'),...(saved.length?[]:[btn('Browse the catalog',()=>browseCatalog(),'action')])],'saved')}
function showRecent(){const g=el('div','results');recentlyViewed.forEach((p,i)=>g.append(card(p,i)));modal('Recently viewed',[recentlyViewed.length?btn('Clear history',()=>{const cleared=recentlyViewed;recentlyViewed=[];store();showRecent();feedback('Recently viewed cleared',{label:'Undo',fn:()=>{recentlyViewed=restoreList(recentlyViewed,cleared);homeRecentSignature='';store();render(false);if(modalMode==='recent')showRecent()}})},'choice'):el('p','subtle','Nothing here yet. Open product details to add items here.'),...(recentlyViewed.length?[g]:[btn('Browse the catalog',()=>browseCatalog(),'action')])],'recent')}
$('settingsRecent').onclick=showRecent;$('homeSaved').onclick=showSaved;
function tradeoffList(rows){const section=el('section','advanced-panel');section.append(el('h3','','What you get for paying more'));for(const r of rows){const row=el('article','tradeoff');row.append(el('strong','',productDisplay({name:r.other}).title),el('p','subtle',money(r.price_difference,r.currency)+' more than '+productDisplay({name:r.cheaper}).title));for(const d of r.differences.slice(0,6))row.append(el('p','',specLabel(d.attribute)+': '+d.cheaper+' → '+d.other));row.append(el('small','subtle',plainText(r.note||'')));section.append(row)}return section}
function bundleList(bundles){const section=el('section','advanced-panel');section.append(el('h3','','Combined budget options'));for(const b of bundles){const box=el('article','bundle-option');box.append(el('strong','price',money(b.total,b.currency)+' total'),el('p','subtle',money(b.remaining,b.currency)+' remaining · '+b.compatibility));for(const p of b.products){const row=el('div','bundle-row');row.append(el('span','',p.category+' · '+productDisplay(p).title),el('strong','',money(p.price,p.currency)),btn('Details',()=>shoppingUI.openDetails(p),'choice'));box.append(row)}section.append(box)}return section}
function bundleDialog(p=null){const form=el('form','bundle-form'),group=el('fieldset','filter-chips');group.append(el('legend','','Select two to five product categories'));const defaults=p?({Smartphones:['Smartphones','Smartwatches','Headphones'],Laptops:['Laptops','Computer Accessories'],Clothing:['Clothing','Footwear','Fashion Accessories']}[p.category]||[p.category]):[];for(const c of categories){const label=el('label','bundle-category'),check=el('input');check.type='checkbox';check.value=c.name;check.checked=defaults.includes(c.name);if(p&&c.name===p.category)check.disabled=true;label.append(check,document.createTextNode(c.name));group.append(label)}const label=el('label','','Combined maximum budget (₹)'),budget=el('input');budget.type='number';budget.required=true;budget.min=1;budget.max=1e7;budget.value=active?.preferences?.budget||'';label.append(budget);const status=el('p','subtle','Actual catalog combinations; technical compatibility is not guaranteed.');status.setAttribute('role','status');const results=el('div');const go=el('button','action','Find bundles');go.type='submit';form.append(group,label,go,status,results);form.onsubmit=async e=>{e.preventDefault();const cats=[...group.querySelectorAll('input:checked')].map(x=>x.value);if(cats.length<2||cats.length>5){status.textContent='Choose two to five categories.';return}status.textContent='Finding matching combinations…';results.replaceChildren();
 try{await withButtonProgress(go,async()=>{const d=await api('/api/v3/bundles',{categories:cats,budget:Number(budget.value),product_id:p?.id,session_id:active?.serverSession});status.textContent=d.bundles.length?d.message:'No complete bundle fits that budget.';if(d.bundles.length)results.append(bundleList(d.bundles))},{busyLabel:'Finding bundles…',doneLabel:'Bundles ready'})}
 catch(err){status.textContent=err.message}};modal('Build a bundle',[form])}
function advancedTools(p){const section=el('section','advanced-panel');section.append(el('h3','','Shopping tools'));const tools=el('div','chips'),result=el('div','tool-result');result.setAttribute('aria-live','polite');const call=(label,fn,render)=>tools.append(btn(label,async()=>{result.replaceChildren(el('p','subtle','Checking catalog evidence…'));try{const d=await fn();result.replaceChildren(...render(d))}catch(e){result.replaceChildren(el('p','unknown',e.message))}},'choice'));
 const related=(label,kind)=>call(label,()=>api('/api/v3/related',{product_id:p.id,criteria:active?.preferences?.criteria||{},kind}),d=>{const g=el('div','results');d.products.forEach(a=>g.append(card(a)));return [d.products.length?g:el('p','subtle','No documented alternatives meet these requirements.')]});
 related('Similar products','similar');related('Cheaper alternatives','cheaper');related('Higher-rated alternatives','higher_rated');
 call('Good points and watch-outs',()=>api('/api/v3/products/'+encodeURIComponent(p.id)+'/pros-cons'),d=>[el('h4','','Good points'),...d.advantages.slice(0,4).map(x=>el('p','',plainText(x.fact))),el('h4','','Watch out'),...d.limitations.slice(0,4).map(x=>el('p','subtle',plainText(x.fact))),el('p','subtle',plainText(d.note||''))]);
 const source=url=>{try{const u=new URL(url);if(u.protocol==='https:'&&!u.username&&!u.password){const a=el('a','source','Source evidence');a.href=u.href;a.target='_blank';a.rel='noopener noreferrer';return a}}catch{}return el('span','subtle','Source link unavailable')};
 const excerpts=(items=[])=>items.map(x=>{const row=el('div','evidence-excerpt');row.append(el('p','',x.excerpt),source(x.source_url));return row});
 call('Review summary',()=>api('/api/v3/products/'+encodeURIComponent(p.id)+'/reviews'),d=>[el('p','subtle',d.message),el('p','',d.rating!=null?'Saved rating: '+d.rating+'/5':'No rating saved'),el('p','subtle',d.review_count!=null?'Reviews saved: '+d.review_count:'Review count missing'),...(d.display_status==='insufficient_evidence'?[el('p','unknown','Not enough reviews to summarise.'),el('p','subtle',d.evidence_gate?.message||'')]:d.status==='available'?[el('p','','Based on '+d.analyzed_review_count+' reviews.'),...(d.summary||[]).map(t=>{const section=el('section','evidence-theme');section.append(el('h4','',specLabel(t.theme)+' · mentioned '+t.mentions+' times'),...excerpts(t.examples));return section}),...(d.statements?.praise_cues?.mentions?[el('h4','','Good things buyers said'),...excerpts(d.statements.praise_cues.examples)]:[]),...(d.statements?.complaint_cues?.mentions?[el('h4','','Complaints buyers made'),...excerpts(d.statements.complaint_cues.examples)]:[]),...(d.aggregate_review_evidence?[el('h4','','More review points'),el('p','subtle',d.aggregate_review_evidence.note),...d.aggregate_review_evidence.themes.map(t=>{const s=el('section','evidence-theme');s.append(el('h4','',specLabel(t.theme)),...excerpts(t.examples));return s})]:[]),el('h4','','What buyers wrote'),...excerpts(d.sample)]:[])]);
 call('Size assistance',()=>api('/api/v3/products/'+encodeURIComponent(p.id)+'/size'),d=>{const nodes=[el('p','subtle',d.message),el('p','',d.recorded_size?'Recorded size: '+d.recorded_size:'Size not recorded')];if(d.chart){nodes.push(el('p','subtle','Guide: '+d.chart.size_system+' · '+(d.scope==='brand_guidance'?'Brand reference, not product-specific fit':'Product-specific reference')));const form=el('form','evidence-size-form'),status=el('p','subtle');status.setAttribute('role','status');for(const k of d.required_measurements){const label=el('label','',(k==='chest'?'Chest / bust':k.replaceAll('_',' '))+' (cm)'),input=el('input');input.name=k;input.type='number';input.min='.1';input.max='300';input.step='.01';input.required=true;label.append(input);form.append(label)}const check=el('button','action','Match chart sizes');check.type='submit';form.append(check,status);form.onsubmit=async e=>{e.preventDefault();check.disabled=true;try{const r=await api('/api/v3/products/'+encodeURIComponent(p.id)+'/size',{measurements:Object.fromEntries([...new FormData(form)].map(([k,v])=>[k,Number(v)]))});status.textContent=r.message}catch(err){status.textContent=err.message}finally{check.disabled=false}};nodes.push(source(d.source_url),form)}return nodes});
 call('Check compatibility',async()=>{const other=selected.find(x=>x.id!==p.id);if(!other)throw Error('Select another product for comparison first.');return api('/api/v3/compatibility',{ids:[p.id,other.id]})},d=>[el('p','',d.status.replaceAll('_',' ').toUpperCase()),el('p','subtle',d.message),...(d.evidence?[el('p','',d.evidence)]:[]),...(d.source_url?[source(d.source_url)]:[])]);
 tools.append(btn('Bundle with this item',()=>bundleDialog(p),'choice'));section.append(tools,result);return section;
}
$('bundle').onclick=()=>bundleDialog();$('gift').onclick=()=>send('Help me find a gift');
$('shopMode').value=read('ssShoppingMode','auto');$('shopMode').onchange=()=>localStorage.setItem('ssShoppingMode',JSON.stringify($('shopMode').value));
function openImageSearch(presetFile=null){
 const input=el('input');input.type='file';input.accept=IMAGE_UPLOAD.types.join(',');input.setAttribute('aria-label','Product image file');
 const status=el('p','subtle','Drop, paste or choose a PNG, JPEG or WebP up to 2 MB. The image is sent only to the ShopSmart backend for matching and is not stored. Documents and PDFs cannot be uploaded — image search is the only upload.');
 status.setAttribute('role','status');
 const drop=el('div','dropzone');drop.tabIndex=0;drop.setAttribute('role','button');
 drop.setAttribute('aria-label','Drop a product image here, or press Enter to choose a file');
 drop.append(el('strong','','Drop a product photo here'),el('span','subtle','or press Enter / click to choose · paste works too'));
 const preview=el('div','upload-preview');const results=el('div','results');
 let chosen=null,previewUrl='';
 const clearPreview=()=>{if(previewUrl)URL.revokeObjectURL(previewUrl);previewUrl='';preview.replaceChildren()};
 const choose=file=>{
  const check=validateUpload(file);
  if(!check.ok){chosen=null;run.disabled=true;clearPreview();status.textContent=check.error;return}
  chosen=file;run.disabled=false;clearPreview();previewUrl=URL.createObjectURL(file);
  const img=el('img','upload-thumb');img.src=previewUrl;img.alt='Preview of '+file.name;
  const meta=el('span','subtle',file.name+' · '+(file.size/1000).toFixed(0)+' KB');
  const remove=btn('Remove image',()=>{chosen=null;input.value='';run.disabled=true;clearPreview();status.textContent='Image removed. Choose another to search.'},'choice');
  preview.append(img,meta,remove);status.textContent='Ready. Press Check image to find similar catalog products.';
 };
 const run=btn('Check image',async()=>{
  const check=validateUpload(chosen);if(!check.ok){status.textContent=check.error;return}
  run.disabled=true;results.replaceChildren();status.textContent='Matching your image against the catalog…';
  try{
   const data=await new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(String(r.result).split(',')[1]);r.onerror=reject;r.readAsDataURL(chosen)});
   const d=await api('/api/v3/image-search',{mime:chosen.type,image_base64:data,criteria:active?.preferences?.criteria||{}});
   status.textContent=plainText(d.message)+(d.confidence?' '+d.confidence.label+'. Similar look only.':'');for(const p of d.products||[])results.append(card(p));
   if(!d.products?.length)results.append(el('p','subtle','No similar catalog products were found for this image.'));
  }catch(e){status.textContent=e.message||'Image could not be read'}finally{run.disabled=!chosen}
 },'action');run.disabled=true;
 input.onchange=()=>choose(input.files?.[0]);
 drop.onclick=()=>input.click();
 drop.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();input.click()}};
 for(const ev of ['dragenter','dragover'])drop.addEventListener(ev,e=>{e.preventDefault();drop.classList.add('dragging')});
 for(const ev of ['dragleave','drop'])drop.addEventListener(ev,e=>{e.preventDefault();drop.classList.remove('dragging')});
 drop.addEventListener('drop',e=>choose(e.dataTransfer?.files?.[0]));
 const onPaste=e=>{const file=[...(e.clipboardData?.files||[])][0];if(file){e.preventDefault();choose(file)}};
 document.addEventListener('paste',onPaste);
 $('modal').addEventListener('close',()=>{document.removeEventListener('paste',onPaste);clearPreview()},{once:true});
 modal('Search by image',[status,drop,input,preview,run,results]);
 if(presetFile)choose(presetFile);
}
$('imageSearch').onclick=()=>openImageSearch();
// Paste / drop an image straight onto the composer (assistant-ui pattern).
$('composer').addEventListener('paste',e=>{const file=[...(e.clipboardData?.files||[])][0];if(file&&validateUpload(file).ok){e.preventDefault();openImageSearch(file)}});
for(const ev of ['dragenter','dragover'])$('composer').addEventListener(ev,e=>{if([...(e.dataTransfer?.types||[])].includes('Files')){e.preventDefault();$('composer').classList.add('dragging')}});
for(const ev of ['dragleave','drop'])$('composer').addEventListener(ev,()=>$('composer').classList.remove('dragging'));
$('composer').addEventListener('drop',e=>{const file=e.dataTransfer?.files?.[0];if(file){e.preventDefault();openImageSearch(file)}});
let browserVoiceFailed=false;
function voiceFileDialog(){
 const input=el('input');input.type='file';input.accept='audio/wav,audio/mpeg,audio/webm,audio/mp4';input.setAttribute('aria-label','Audio file');
 const msg=el('p','subtle','Record up to 20 seconds or choose audio up to 2 MB. Audio is sent to the optional transcription provider only when you select Transcribe. Review the text before sending.');msg.setAttribute('role','status');
 let recording=null,recorder=null,stream=null,timer=null,closed=false;
 const cleanup=()=>{clearTimeout(timer);timer=null;if(stream){stream.getTracks().forEach(t=>t.stop());stream=null}};
 const stop=btn('Stop recording',()=>{if(recorder?.state==='recording')recorder.stop()},'choice');stop.disabled=true;
 const record=btn('Record audio',async()=>{
  if(!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder){msg.textContent='Microphone recording is unavailable here. Select an audio file.';return}
  record.disabled=true;go.disabled=true;recording=null;input.value='';msg.textContent='Requesting microphone permission…';
  try{
   const acquired=await navigator.mediaDevices.getUserMedia({audio:true});
   if(closed){acquired.getTracks().forEach(t=>t.stop());return}
   stream=acquired;const type=['audio/webm;codecs=opus','audio/webm','audio/mp4'].find(t=>MediaRecorder.isTypeSupported(t));
   if(!type)throw Error('No supported recording format on this device.');
   recorder=new MediaRecorder(stream,{mimeType:type});const chunks=[];
   recorder.ondataavailable=e=>{if(e.data.size)chunks.push(e.data)};
   recorder.onerror=()=>{cleanup();record.disabled=false;stop.disabled=true;go.disabled=false;if(!closed)msg.textContent='Recording failed. Choose a file or retry.'};
   recorder.onstop=()=>{cleanup();record.disabled=false;stop.disabled=true;go.disabled=false;if(closed)return;const blob=new Blob(chunks,{type:type.split(';')[0]});if(!blob.size||blob.size>2000000){msg.textContent='Recording is empty or exceeds 2 MB. Try a shorter recording.';return}recording=blob;msg.textContent='Recording ready. Select Transcribe to review recognized text.'};
   recorder.start(250);stop.disabled=false;msg.textContent='Recording… Stop when finished (20 seconds maximum).';timer=setTimeout(()=>{if(recorder?.state==='recording')recorder.stop()},20000);
  }catch(e){cleanup();record.disabled=false;go.disabled=false;stop.disabled=true;if(!closed)msg.textContent='Microphone recording unavailable or permission denied. Choose an audio file.'}
 },'action');
 const go=btn('Transcribe audio',async()=>{
  const file=input.files?.[0]||recording;const mime=file?.type?.split(';')[0];if(!file||!file.size||file.size>2000000||!['audio/wav','audio/mpeg','audio/webm','audio/mp4'].includes(mime)){msg.textContent='Choose a supported audio file up to 2 MB.';return}
  go.disabled=true;record.disabled=true;msg.textContent='Transcribing…';
  try{const data=await new Promise((res,rej)=>{const r=new FileReader();r.onload=()=>res(String(r.result).split(',')[1]);r.onerror=rej;r.readAsDataURL(file)});if(closed)return;const d=await api('/api/v3/voice',{mime,audio_base64:data,language:({hi:'hi',hinglish:'hi',te:'te'})[$('lang').value]||'en'});if(closed)return;$('input').value=d.transcript;const heard=d.confidence||voiceConfidence({transcript:d.transcript});$('inputStatus').textContent=(heard.label||'Review the recognized text')+'. '+((heard.warnings||[]).join(' ')||'Review the recognized text, then press Send.');$('modal').close();$('input').focus()}catch(e){if(!closed)msg.textContent=e.message}finally{go.disabled=false;record.disabled=false}
 },'action');
 input.onchange=()=>{recording=null};
 modal('Voice query',[msg,input,record,stop,go],'voice');
 $('modal').addEventListener('close',()=>{closed=true;try{if(recorder?.state==='recording')recorder.stop()}finally{cleanup();recording=null}},{once:true});
}
$('voice').onclick=()=>{const Speech=window.SpeechRecognition||window.webkitSpeechRecognition;const status=$('inputStatus');if(!Speech||browserVoiceFailed){voiceFileDialog();return}const lang={en:'en-IN',hi:'hi-IN',te:'te-IN',hinglish:'hi-IN',auto:'en-IN'}[$('lang').value];const speech=new Speech();speech.lang=lang;speech.interimResults=false;speech.maxAlternatives=3;$('voice').disabled=true;status.textContent='Listening… Your browser’s speech service may process audio.';speech.onresult=e=>{const alts=[...e.results[0]].map(a=>a.transcript);const heard=voiceConfidence({transcript:alts[0],confidence:e.results[0][0].confidence,alternatives:alts.slice(1)});$('input').value=heard.transcript;if($('lang').value==='auto'&&['hi','te','hinglish'].includes(heard.suggestedLanguage))$('lang').value=heard.suggestedLanguage;status.textContent=heard.label+'. '+(heard.warnings?.join(' ')||'Review the recognized text, then press Send.');$('input').focus()};speech.onerror=()=>{browserVoiceFailed=true;status.textContent='Voice recognition failed or permission was denied. Select the microphone again for recording or file upload.'};speech.onend=()=>{$('voice').disabled=false};try{speech.start()}catch{browserVoiceFailed=true;status.textContent='Voice recognition unavailable. Select the microphone again for recording or file upload.';$('voice').disabled=false}};

function edit(){const p=active?.preferences||profile;const form=el('form');const fields=[['budget','Maximum budget (₹)',p.budget||''],['brand','Preferred brand',p.brand||''],['size','Size (clothing/footwear)',p.size||profile.size||''],['use_case','Main use',p.use_case||p.useCase||''],['priorities','Priorities (comma separated)',(p.priorities||[]).join(', ')]];for(const [key,label,value] of fields){const l=el('label','subtle',label),i=el('input');i.name=key;i.value=value;if(key==='budget'){i.type='number';i.min='1';i.max='9999999'}l.append(i);form.append(l)}const consentLabel=el('label','consent-line'),consent=el('input');consent.type='checkbox';consent.name='consent';consent.checked=profile.consent===true;consentLabel.append(consent,document.createTextNode('Remember budget, brand, size and use-case in new chats (guest: this device; signed-in: private cloud workspace)'));form.append(consentLabel);
 const memoryNow=sanitizeMemory(profile);
 for(const [name,label,checked] of [['personalRanking','Personal ranking (opt-in; cards show why they moved)',memoryNow.personalRanking],['alertsConsent','Price-drop / back-in-stock alerts (opt-in watchlist; no live feed yet, no invented notifications)',memoryNow.alertsConsent]]){const l=el('label','consent-line'),c=el('input');c.type='checkbox';c.name=name;c.checked=checked===true;l.append(c,document.createTextNode(label));form.append(l)}const save=el('button','action','Save preferences');save.type='submit';form.append(save);form.onsubmit=e=>{e.preventDefault();if(!form.reportValidity())return;const v=Object.fromEntries(new FormData(form));if(v.budget&&(!Number.isFinite(Number(v.budget))||Number(v.budget)<1||Number(v.budget)>9999999))return;const n={...p,budget:v.budget?Number(v.budget):null,budget_answered:!!v.budget,brand:v.brand,size:v.size,use_case:v.use_case,priorities:v.priorities.split(',').map(x=>x.trim()).filter(Boolean)};profile={...sanitizeMemory({consent:v.consent==='on',personalRanking:v.personalRanking==='on',alertsConsent:v.alertsConsent==='on',budget:n.budget,brand:n.brand,size:n.size,useCase:n.use_case,priorities:n.priorities,excludedBrands:profile.excludedBrands||profile.excluded_brands||[],feedback:profile.feedback}),budget_answered:n.budget_answered}; if(active){active.preferences={...active.preferences,...n,criteria:{...(active.preferences.criteria||{}),max_price:n.budget,brand:n.brand||null},budget_confirmed:n.budget_answered};active.serverSession=undefined;}store();$('modal').close();render()};const savedLines=Object.entries({Category:p.category,Product:p.product_type,Recipient:p.recipient,Occasion:p.occasion}).filter(([,v])=>v).map(([k,v])=>el('p','subtle',k+': '+v+' (from this conversation; Clear removes it)'));const memoryRows=memorySummary(profile).map(r=>{const line=el('div','pref-line memory-row');line.append(el('span','',r.label),el('strong','',r.value));line.append(btn('Delete',()=>{profile={...deleteMemoryField(sanitizeMemory(profile),r.field),budget_answered:profile.budget_answered};store();$('modal').close();render(false);feedback(r.label+' removed from memory')},'text-button'));return line});
modal('My preferences',[...savedLines,...(memoryRows.length?[el('h3','','Remembered across chats'),...memoryRows]:[el('p','subtle','Nothing is remembered across chats yet.')]),form,btn('Clear preferences',()=>{const prevProfile=profile,prevPrefs=active?structuredClone(active.preferences||{}):null;profile={};if(active){active.preferences={};active.serverSession=undefined}store();$('modal').close();render(false);feedback('Preferences cleared',{label:'Undo',fn:()=>{profile=prevProfile;if(active&&prevPrefs)active.preferences=prevPrefs;store();render(false)}})},'choice')])}
$('new').onclick=()=>transitionView(newChat);$('historySearch').oninput=history;$('edit').onclick=edit;$('editMemory').onclick=edit;$('closeModal').onclick=()=>$('modal').close();$('about').onclick=async()=>{modal('Catalog & data sources',[el('p','subtle','Loading source audit…')],'sources');try{const d=await api('/api/datasets/statistics');if(modalMode!=='sources'||!$('modal').open)return;const rows=el('div','dataset-list');for(const x of d.datasets){const row=el('article','dataset-item');const a=el('span','source',x.dataset);try{const u=new URL(x.source_url);if(u.protocol==='https:'&&!u.username&&!u.password){const link=el('a','source',x.dataset);link.href=u.href;link.target='_blank';link.rel='noopener noreferrer';a.replaceChildren(link)}}catch{}row.append(a,el('p','',x.total_products.toLocaleString('en-IN')+' records · '+x.unique_brands+' documented brands'),el('p','subtle','License: '+(x.license||'Not recorded')+' · '+(x.snapshot||'Date unknown')),el('p','subtle',x.quality_status));rows.append(row)}modal('Catalog & data sources',[el('p','',d.total_products.toLocaleString('en-IN')+' records · '+d.unique_brands+' brands · '+d.category_count+' categories'),el('p','subtle','How it works: describe the product and budget, answer one clarifying question at a time, then compare documented evidence with source and snapshot date on every card.'),el('p','subtle','Historical Kaggle snapshots, not verified live prices or stock. Missing images, reviews and features remain unknown — never filled in. Guest chats stay on this device; signed-in workspaces sync privately and can be deleted from your account.'),rows],'sources')}catch(e){if(modalMode==='sources'&&$('modal').open)modal('Catalog & data sources',[el('p','subtle',e.message)],'sources')}};

function autogrow(){const i=$('input');i.style.height='auto';i.style.height=Math.min(i.scrollHeight,145)+'px';const n=i.value.length;$('charCount').textContent=n>1600?n+' / 2000':''}
$('input').addEventListener('input',autogrow);
$('composer').onsubmit=e=>{e.preventDefault();if(busy&&activeRequest){activeRequest.abort();return}send($('input').value)};
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&busy&&activeRequest&&!$('modal').open)activeRequest.abort()});$('input').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();send($('input').value)}};document.querySelectorAll('.promptgrid button').forEach(b=>b.onclick=()=>send(b.dataset.prompt||b.textContent));/* Layout: first load is a quiet icon rail with the shopping brief hidden.
   Only an explicit user toggle is persisted (ssRailExpanded/ssBriefOpen);
   mobile/tablet drawers always start closed regardless of that preference. */
const appEl=document.querySelector('.app');
const briefDrawer=()=>matchMedia('(max-width:1150px)').matches;
function briefVisible(){return briefDrawer()?$('context').classList.contains('open'):!appEl.classList.contains('context-hidden')}
function setSettingsOpen(open){$('settingsMenu').hidden=!open;$('settingsToggle').setAttribute('aria-expanded',String(open))}
function setRailExpanded(expanded,persist=true){
 appEl.classList.toggle('rail-collapsed',!expanded);
 $('toggleRailDesktop').setAttribute('aria-expanded',String(expanded));
 $('toggleRailDesktop').setAttribute('aria-label',expanded?'Collapse navigation':'Expand navigation');
 if(!expanded)setSettingsOpen(false);
 if(persist)try{localStorage.setItem('ssRailExpanded',JSON.stringify(expanded))}catch{}
}
function setBriefOpen(open,persist=true){
 if(briefDrawer()){$('context').classList.toggle('open',open)}
 else appEl.classList.toggle('context-hidden',!open);
 if(persist)try{localStorage.setItem('ssBriefOpen',JSON.stringify(open))}catch{}
 updateDrawers();
}
function updateDrawers(){
 const rail=$('rail').classList.contains('open'),context=$('context').classList.contains('open');
 $('shopping').inert=rail||context||sheetExpanded; $('rail').inert=context; $('context').inert=rail;
 $('scrim').hidden=!rail&&!context;$('openRail').setAttribute('aria-expanded',String(rail));
 const visible=briefVisible();
 $('contextToggle').setAttribute('aria-expanded',String(visible));
 $('contextToggle').setAttribute('aria-label',visible?'Hide shopping brief':'Show shopping brief');
}
function closeDrawers(){ $('rail').classList.remove('open');$('context').classList.remove('open');setSettingsOpen(false);updateDrawers() }
setRailExpanded(read('ssRailExpanded',false)===true,false);
if(!briefDrawer()&&read('ssBriefOpen',false)===true)appEl.classList.remove('context-hidden');
$('toggleRailDesktop').onclick=()=>setRailExpanded(appEl.classList.contains('rail-collapsed'));
$('conversationsIcon').onclick=()=>{setRailExpanded(true);$('historySearch').focus()};
$('settingsToggle').onclick=()=>{if(appEl.classList.contains('rail-collapsed')&&!matchMedia('(max-width:720px)').matches){setRailExpanded(true);setSettingsOpen(true)}else setSettingsOpen($('settingsMenu').hidden)};
document.addEventListener('click',e=>{if(!$('settingsMenu').hidden&&!e.target.closest('.foot'))setSettingsOpen(false)});
$('openRail').onclick=()=>{drawerOpener=$('openRail');closeDrawers();$('rail').classList.add('open');updateDrawers();$('closeRail').focus()};
$('closeRail').onclick=()=>{closeDrawers();$('openRail').focus()};
$('contextToggle').onclick=()=>{drawerOpener=$('contextToggle');const open=!briefVisible();if(briefDrawer())closeDrawers();setBriefOpen(open);if(open&&briefDrawer())$('closeContext').focus()};
$('closeContext').onclick=()=>{setBriefOpen(false);$('contextToggle').focus()};
let drawerOpener=null;
$('scrim').onclick=()=>{closeDrawers();drawerOpener?.focus()};
document.addEventListener('keydown',e=>{
 if(e.key!=='Escape'||$('modal').open)return;
 if(!$('settingsMenu').hidden){const inside=$('settingsMenu').contains(document.activeElement);setSettingsOpen(false);if(inside)$('settingsToggle').focus();return}
 const wasOpen=$('rail').classList.contains('open')||$('context').classList.contains('open');
 closeDrawers();if(wasOpen)drawerOpener?.focus();
});
matchMedia('(max-width:1150px)').addEventListener('change',closeDrawers);matchMedia('(max-width:720px)').addEventListener('change',closeDrawers);
$('modal').addEventListener('close',()=>{
 modalMode='';$('modal').dataset.sharedPhoto='false';
 /* Fallback continuity when no View Transition ran: put scroll and
    focus back exactly where the photo was opened from. */
 if(modalReturn){const{focus,scrollTop}=modalReturn;modalReturn=null;const content=$('content');if(scrollTop!==undefined&&Math.abs(content.scrollTop-scrollTop)>1)content.scrollTop=scrollTop;if(focus?.isConnected)focus.focus({preventScroll:true})}
});
/* Menus/dialogs close on outside click as well as Esc and the close
   button; clicks inside the dialog box never close it. */
$('modal').addEventListener('click',e=>{if(e.target===$('modal')&&isBackdropClick($('modal').getBoundingClientRect(),e.clientX,e.clientY))$('modal').close()});
function browseCatalog(initialCategory='',preset=null){
 closeDrawers();const form=el('form','catalog-form'),grid=el('div','catalog-results'),status=el('p','subtle','Search real catalog product names. Prices are historical, not store offers.');status.setAttribute('role','status');
 const query=el('input');query.type='search';query.name='q';if(preset?.cq)query.value=preset.cq;query.placeholder='Product name, e.g. iPhone 13';query.maxLength=150;query.autocomplete='off';
 const category=el('select');category.name='category';category.append(new Option('All categories',''),...categories.map(c=>new Option(c.name,c.name)));category.value=initialCategory||preset?.category||'';
 const budget=el('input');budget.type='number';budget.name='budget';budget.min=1;budget.max=9999999;budget.placeholder='No limit';if(preset?.budget)budget.value=preset.budget;
 const brand=el('input');brand.type='text';brand.name='brand';brand.maxLength=100;brand.placeholder='Any brand';brand.autocomplete='off';if(preset?.brand)brand.value=preset.brand;
 const rating=el('select');rating.name='min_rating';rating.append(new Option('Any rating',''),new Option('3 stars and above','3'),new Option('4 stars and above','4'),new Option('4.5 stars and above','4.5'));if(preset?.min_rating)rating.value=preset.min_rating;
 const sort=el('select');sort.name='sort';sort.append(new Option('Recommended','recommended'),new Option('Price: low to high','price_asc'),new Option('Price: high to low','price_desc'),new Option('Highest rated','rating'),new Option('Most reviewed','reviews'));if(preset?.sort)sort.value=preset.sort;
 for(const [name,field] of [['Product name',query],['Category',category],['Maximum price (₹)',budget],['Brand',brand],['Minimum rating',rating],['Sort by',sort]]){const label=el('label','',name);field.setAttribute('aria-label',name);label.append(field);form.append(label)}
 const method=el('select');method.setAttribute('aria-label','Search method');method.append(new Option('Exact product name','exact'));if(semanticConfigured)method.append(new Option('Meaning-based description','semantic'));if(archiveConfigured)method.append(new Option('Historical Flipkart archive','archive'));
 if(semanticConfigured||archiveConfigured){const label=el('label','','Search method');label.append(method);form.prepend(label);method.onchange=()=>{const semantic=method.value==='semantic',archive=method.value==='archive';category.required=semantic||archive;query.required=semantic;query.placeholder=semantic?'e.g. lightweight laptop for travel':'Product name, e.g. iPhone 13';const prior=category.value;category.replaceChildren(new Option(archive?'Choose phones or laptops':'All categories',''),...categories.filter(c=>!archive||['Smartphones','Laptops'].includes(c.name)).map(c=>new Option(c.name,c.name)));category.value=Array.from(category.options).some(o=>o.value===prior)?prior:'';compareNow.hidden=archive;brand.disabled=rating.disabled=sort.disabled=semantic||archive;sequence++;submit.disabled=false;grid.replaceChildren();status.textContent=archive?'Historical Flipkart-source facts only. Prices and product pages are not verified live.':semantic?'Choose phones or laptops and describe a use case, such as gaming, coding, or battery life. Budget is enforced.':'Search actual catalog product names.'}}
 const submit=el('button','action','Search catalog');submit.type='submit';form.append(submit);
 let sequence=0,searchAbort=null,debounceTimer=null;
 const syncFilterUrl=()=>{try{const qs=catalogParamsQuery({cq:query.value,category:category.value,brand:brand.value,budget:budget.value,min_rating:rating.value,sort:sort.value});history.replaceState(null,'',location.pathname+(qs?'?'+qs:''))}catch{}};
 async function search(){syncFilterUrl();if(budget.value.trim()&&(!Number.isFinite(Number(budget.value))||Number(budget.value)<1||Number(budget.value)>9999999)){status.textContent='Enter a maximum price between ₹1 and ₹99,99,999, or leave it blank.';budget.focus();return}const id=++sequence;searchAbort?.abort();searchAbort=new AbortController();submit.disabled=true;submit.setAttribute('aria-busy','true');submit.replaceChildren(el('span','button-spinner'),document.createTextNode('Searching…'));status.textContent='Searching catalog…';grid.setAttribute('aria-busy','true');grid.replaceChildren();const skeletonTimer=setTimeout(()=>{if(id!==sequence||modalMode!=='catalog')return;const wrap=el('div','results skeleton-results');wrap.setAttribute('aria-hidden','true');for(let i=0;i<4;i++){const t=el('div','product skeleton-card');t.append(el('span','skeleton-photo'),el('span','skeleton-line'),el('span','skeleton-line short-line'));wrap.append(t)}grid.replaceChildren(wrap)},350);const params=new URLSearchParams();for(const [k,v] of new FormData(form))if(v.trim())params.set(k,v.trim());
  try{if(params.has('budget')){params.set('max_price',params.get('budget'));params.delete('budget')}const byMeaning=method.value==='semantic',byArchive=method.value==='archive';const criteria={category:category.value,currency:'INR'};if(params.has('max_price'))criteria.max_price=Number(params.get('max_price'));const found=byArchive?await api('/api/v3/archive-search?'+params,undefined,undefined,searchAbort.signal):byMeaning?await api('/api/v3/semantic-search',{query:query.value.trim(),criteria,limit:20},undefined,searchAbort.signal):await api('/api/products/search?'+params,undefined,undefined,searchAbort.signal);const rows=found.items;if(id!==sequence||modalMode!=='catalog')return;status.textContent=byArchive?found.total+' old saved items • showing '+rows.length+' • not live offers':byMeaning?plainText(found.message||'Search by description')+' • '+rows.length+' results':rows.length?found.total+' matching products • showing '+rows.length+' • old saved prices':'No matches. Try another name, group or budget.';const results=el('div','results');for(const p of rows){if(!byArchive){results.append(card(p));continue}const row=el('article','dataset-item');const disp=productDisplay(p);row.append(el('h3','',disp.title));const specsNode=titleSpecsNode(disp,6);if(specsNode)row.append(specsNode);if(disp.rawTitle&&disp.rawTitle!==disp.title)row.append(el('p','subtle raw-title-line','Source title: '+disp.rawTitle));row.append(el('p','',p.historical_price==null?'Old price not given':money(p.historical_price,p.currency)+' • old saved (historical) price'));const specs=[p.colour,p.ram&&'RAM: '+p.ram,p.storage&&'Storage: '+p.storage].filter(Boolean);if(specs.length)row.append(el('p','subtle',specs.join(' · ')));row.append(el('p','subtle','Saved on '+p.published_on+' • Today\'s price and stock not known'));for(const [label,link,host] of [['Where this came from',p.source,'www.kaggle.com'],['Saved shop page (check it)',p.recorded_product_url,'www.flipkart.com']]){if(!link)continue;try{const u=new URL(link);if(u.protocol==='https:'&&!u.username&&!u.password&&(u.hostname===host||u.hostname===host.replace('www.',''))){const a=el('a','source',label);a.href=u.href;a.target='_blank';a.rel='noopener noreferrer';row.append(a)}}catch{}}results.append(row)}grid.replaceChildren(results)}
  catch(e){if(e.name==='AbortError')return;if(id===sequence)status.textContent='Could not search the catalog. '+e.message}
  finally{clearTimeout(skeletonTimer);if(id===sequence){submit.disabled=false;submit.removeAttribute('aria-busy');submit.textContent='Search catalog';grid.removeAttribute('aria-busy')}}
 }
 const clearFilters=btn('Clear filters',()=>{query.value='';brand.value='';budget.value='';rating.value='';sort.value='recommended';if(method.value==='exact')category.value='';syncFilterUrl();grid.replaceChildren();status.textContent='Filters cleared. Search the catalog or pick a category.'},'choice');
 for(const field of [category,rating,sort])field.addEventListener('change',()=>{if(modalMode==='catalog'&&method.value==='exact'){clearTimeout(debounceTimer);debounceTimer=setTimeout(search,350)}});
 const compareNow=btn('Compare selected products',()=>{if(selected.length>=2){$('modal').close();$('compare').click()}else status.textContent='Select at least two products using Compare.'},'action');form.onsubmit=e=>{e.preventDefault();if(form.reportValidity())search()};modal('Find products',[form,status,clearFilters,compareNow,grid],'catalog');if(initialCategory||preset)search();
}
$('catalog').onclick=()=>browseCatalog();$('browseWelcome').onclick=()=>browseCatalog();
async function runCompare(sourceButton){
 if(busy||selected.length<2)return;
 if(!active)newChat();
 busy=true;compareBusy=true;streamSteps=[];streamStartedAt=Date.now();startProgress();render();closeDrawers();
 try{
  const d=await api('/api/compare',{ids:selected.map(p=>p.id),session_id:active.serverSession||undefined});
  active.messages.push({role:'assistant',text:'Here is a side-by-side comparison. My suggestion is below the table.',comparison:d,ui_plan:{response_type:'comparison',components:[{type:'text'},{type:'comparison_table'}]}});
  addSession();
  /* Check only after the server confirms, then reveal the table. */
  if(sourceButton?.isConnected){sourceButton.replaceChildren(icon('check'),document.createTextNode('Compared'));sourceButton.classList.add('is-done');await new Promise(r=>setTimeout(r,motionProfile==='reduced'||motionPreference.matches?0:520));sourceButton.classList.remove('is-done')}
  collapseCompareSheet();stickToBottom=true;forceScroll=true;
 }catch(e){
  active.messages.push(e.status===401?{role:'assistant',authRequired:true,text:'Sign in to compare products. Your shortlist is kept — sign in, then compare again.'}:{role:'assistant',text:'Comparison failed. '+e.message});
 }finally{stopProgress();busy=false;compareBusy=false;store();render()}
}
$('compare').onclick=()=>runCompare($('compare'));
/* Bottom compare tray/sheet: selection is visible on every width, not
   only in the (often hidden) brief. Expanding recedes the app stack;
   drag is velocity-aware and Back/Esc collapse the sheet. */
let suppressPop=false;
function syncCompareTray(){
 const tray=$('compareTray');if(!tray)return;
 const wasHidden=tray.hidden;
 tray.hidden=!selected.length;
 if(!selected.length){if(sheetExpanded)collapseCompareSheet();return}
 if(wasHidden&&motionProfile!=='reduced'&&!motionPreference.matches){tray.classList.remove('tray-in');void tray.offsetWidth;tray.classList.add('tray-in')}
 const thumbs=$('compareThumbs');
 thumbs.replaceChildren(...selected.map(p=>{
  const thumb=btn('',()=>toggleCompare(p,thumb),'compare-thumb');
  thumb.setAttribute('aria-label','Remove '+productDisplay(p).title+' from comparison');thumb.title='Remove '+productDisplay(p).title;
  const badge=el('span','thumb-remove');badge.append(icon('x'));thumb.append(shoppingUI.productImage(p,true),badge);
  return thumb;
 }));
 animateCount($('compareTrayCount'),selected.length);
 $('compareTrayHint').textContent=selected.length<2?'Add one more to compare':selected.length>=MAX_COMPARE?'Shortlist full':'Ready when you are';
 const cta=$('compareTrayCta');
 cta.disabled=busy||selected.length<2;cta.setAttribute('aria-busy',String(Boolean(busy&&compareBusy)));
 if(!cta.classList.contains('is-done'))cta.textContent=busy&&compareBusy?'Comparing…':'Compare';
 $('compareSheetList').replaceChildren(...selected.map(p=>{
  const row=el('div','compare-sheet-row');
  const remove=btn('',()=>toggleCompare(p,remove),'icon-button');remove.append(icon('x'));remove.setAttribute('aria-label','Remove '+productDisplay(p).title+' from comparison');
  row.append(shoppingUI.productImage(p,true),el('span','compare-sheet-name',productDisplay(p).title),el('strong','price',money(p.price,p.currency)),remove);
  return row;
 }));
}
function expandCompareSheet(){
 if(sheetExpanded||!selected.length)return;
 sheetExpanded=true;
 $('compareTray').classList.add('expanded');$('compareSheetBody').hidden=false;
 $('compareSheetHandle').setAttribute('aria-expanded','true');$('compareSheetHandle').setAttribute('aria-label','Collapse comparison shortlist');
 document.body.classList.add('sheet-open');updateDrawers();
 try{history.pushState({compareSheet:true},'')}catch{}
}
function collapseCompareSheet(viaBack=false){
 if(!sheetExpanded)return;
 sheetExpanded=false;
 $('compareTray').classList.remove('expanded');$('compareSheetBody').hidden=true;
 $('compareSheetHandle').setAttribute('aria-expanded','false');$('compareSheetHandle').setAttribute('aria-label','Expand comparison shortlist');
 document.body.classList.remove('sheet-open');updateDrawers();
 if(!viaBack&&history.state?.compareSheet){suppressPop=true;try{history.back()}catch{suppressPop=false}}
}
window.addEventListener('popstate',()=>{if(suppressPop){suppressPop=false;return}if(sheetExpanded)collapseCompareSheet(true)});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&sheetExpanded&&!$('modal').open)collapseCompareSheet()});
$('compareTrayCta').onclick=()=>runCompare($('compareTrayCta'));
$('compareClear').onclick=()=>{const cleared=selected;selected=[];syncCardStates();syncCompareUI();feedback('Comparison cleared',{label:'Undo',fn:()=>{selected=restoreList(selected,cleared,MAX_COMPARE);syncCardStates();syncCompareUI()}})};
{
 const handle=$('compareSheetHandle'),sheet=$('compareSheet');
 let drag=null,suppressClick=false;
 handle.onclick=()=>{if(suppressClick){suppressClick=false;return}sheetExpanded?collapseCompareSheet():expandCompareSheet()};
 handle.onpointerdown=e=>{
  drag={startY:e.clientY,lastY:e.clientY,lastT:performance.now(),velocity:0,offset:0};
  handle.setPointerCapture?.(e.pointerId);sheet.classList.add('dragging');
 };
 handle.onpointermove=e=>{
  if(!drag)return;
  const now=performance.now(),dt=Math.max(1,now-drag.lastT);
  drag.velocity=drag.velocity*.7+((e.clientY-drag.lastY)/dt)*.3;
  drag.lastY=e.clientY;drag.lastT=now;drag.offset=e.clientY-drag.startY;
  const visual=sheetExpanded?Math.max(0,drag.offset):Math.min(0,Math.max(-72,drag.offset));
  sheet.style.transform='translateY('+visual+'px)';
 };
 const endDrag=()=>{
  if(!drag)return;
  const decision=sheetDragDecision({offset:drag.offset,velocity:drag.velocity,expanded:sheetExpanded});
  suppressClick=Math.abs(drag.offset)>6;drag=null;
  sheet.classList.remove('dragging');sheet.style.transform='';
  if(decision==='collapse')collapseCompareSheet();else if(decision==='expand')expandCompareSheet();
  /* 'stay' springs back through the sheet transform transition. */
 };
 handle.onpointerup=endDrag;handle.onpointercancel=endDrag;
 const bottom=$('bottom');
 const setBottomHeight=()=>document.documentElement.style.setProperty('--bottom-h',bottom.offsetHeight+'px');
 if(window.ResizeObserver)new ResizeObserver(setBottomHeight).observe(bottom);
 setBottomHeight();
}

/* ---- Homepage (welcome) wiring: real API data only ---- */
let homeRecentSignature='';
function renderHomeRecent(){
 const section=$('homeRecentSection');if(!section)return;
 const items=recentlyViewed.slice(0,4);
 const signature=items.map(p=>p.id).join(',')+'|'+selected.map(p=>p.id).join(',')+'|'+saved.map(p=>p.id).join(',');
 section.hidden=!items.length;
 if(!items.length||signature===homeRecentSignature)return;
 homeRecentSignature=signature;
 $('homeRecent').replaceChildren(...items.map(p=>card(p)));
}
function renderHomeCategories(){
 const grid=$('homeCats');if(!grid)return;grid.removeAttribute('aria-busy');
 if(!categories.length){grid.replaceChildren(el('p','subtle','No catalog categories are available yet.'));return}
 grid.replaceChildren(...categories.map(c=>{
  const b=btn('',()=>browseCatalog(c.name),'category-tile');
  const img=el('img','category-tile-img');img.alt=c.name+' category image';img.width=112;img.height=112;img.loading='lazy';img.decoding='async';img.onerror=()=>img.remove();img.src=categoryImage(c.name);
  b.append(img,el('strong','',c.name),el('span','subtle',Number(c.count).toLocaleString('en-IN')+(Number(c.count)===1?' product':' products')));
  b.setAttribute('aria-label','Browse '+c.name+', '+Number(c.count).toLocaleString('en-IN')+' products');
  return b;
 }));
 $('homeCatsNote').textContent=categories.length+' groups to choose from.';
}
$('heroSignIn').onclick=()=>account();
$('settingsPreferences').onclick=edit;
$('homeRecentClear').onclick=()=>{const cleared=recentlyViewed;recentlyViewed=[];homeRecentSignature='';store();renderHomeRecent();feedback('Recently viewed cleared',{label:'Undo',fn:()=>{recentlyViewed=restoreList(recentlyViewed,cleared);homeRecentSignature='';store();render(false)}})};
$('settingsPrivacy').onclick=()=>modal('Privacy',[el('p','subtle','Guest conversations, saved products and preferences stay in this browser’s local storage. If you sign in, your workspace syncs to a private cloud copy you can delete from your account dialog at any time.'),el('p','subtle','Image search sends the photo you choose to the ShopSmart backend for matching; it is not stored. Voice input uses your browser’s speech service, or — only when you press Transcribe — the configured transcription provider. Review recognized text before sending.'),el('p','subtle','Catalog records come from documented public datasets. Prices are historical snapshots, not live offers, and missing details are shown as unknown rather than guessed.')]);
$('settingsSupport').onclick=()=>modal('Support',[el('p','subtle','Something look wrong? Try a new chat, check the catalog status in the header, or browse the catalog directly — it works without an account.'),el('p','subtle','For data questions, open “Catalog & data sources” to see each dataset, its licence and snapshot date. Product details always link back to their source record.'),btn('Browse the catalog',()=>browseCatalog(),'action'),btn('Catalog & data sources',()=>$('about').click(),'choice')]);

newChat(false);updateDrawers();
// Cold-start waterfall (2026-12-31): on a spun-down free backend the
// first requests queue behind wake-up + prewarm on one worker.
// Health+categories (loadCatalogMeta below) are the critical path --
// they wake the server and fill the homepage. Auth config (which
// then lazy-loads the ~150KB Neon Auth chunk) and retailer status
// (hidden brief panel) are deferred to idle / after catalog meta,
// so they no longer compete with first paint data. Both are
// idempotent and still run on every load.
let deferredStarted=false;
function startDeferred(){if(deferredStarted)return;deferredStarted=true;initAuth();loadRetailerStatus()}
if('requestIdleCallback' in window)requestIdleCallback(startDeferred,{timeout:3000});else setTimeout(startDeferred,1500);const deepLink=new URLSearchParams(location.search);if(deepLink.get('q'))$('input').value=deepLink.get('q').slice(0,2000);let catalogMetaAttempt=null, catalogMetaGeneration=0;
let cachedCatalogAt=null, openedCatalogDeepLink=false;
const catalogSummary=()=>catalogCountText(categories);
const setCatalogNote=(message,canRetry=false)=>{
 $('heroCatalogNote').textContent=message;
 $('catalogRetry').hidden=!canRetry;
};
function displayCatalog(c,{cached=false}={}){
 categories=c;
 $('catalogInfo').textContent=catalogSummary()+(cached?' (cached)':'');
 $('cats').replaceChildren(...c.map(x=>btn(x.name,()=>browseCatalog(x.name),'chip')));
 renderHomeCategories();
 $('homeCatsNote').textContent=cached?'Last loaded categories — refreshing may be needed.':c.length?c.length+' groups to choose from.':'No categories are available yet.';
}
// Cached categories are a convenience only — never presented as current.
try{
 const cached=read('ssCatalogMeta',null);
 if(cached&&isCacheFresh(cached,Date.now(),86400000)){
  const c=normalizeCatalogCategories(cached.categories);
  if(c.length){cachedCatalogAt=cached.cachedAt;displayCatalog(c,{cached:true});}
 }
}catch{}
async function loadCatalogMeta(){
 const generation=++catalogMetaGeneration;
 catalogMetaAttempt?.abort();
 const controller=new AbortController();catalogMetaAttempt=controller;
 const current=()=>generation===catalogMetaGeneration;
 let health='pending',catalog='pending';
 const grid=$('homeCats'), status=$('status');
 status.classList.remove('offline');status.textContent='Connecting…';
 const hasCache=cachedCatalogAt!=null&&categories.length>0;
 if(hasCache){setCatalogNote('Showing last saved catalog counts. Checking for updates…');$('homeCatsNote').textContent='Refreshing last loaded categories…';}
 else{setCatalogNote('Connecting to the catalog…');$('homeCatsNote').textContent='Checking catalog availability…';grid.setAttribute('aria-busy','true');grid.replaceChildren();}
 const updateStatus=()=>{
  if(!current())return;
  if(catalog==='ready'){
   status.textContent=health==='failed'?'Catalog ready · assistant connection unconfirmed':'Catalog ready';
   status.classList.remove('offline');
  }else if(catalog==='failed'){
   status.textContent=health==='ready'?'Assistant ready · catalog unavailable':'Catalog unavailable';
   status.classList.add('offline');
  }else if(health==='ready')status.textContent='Loading catalog…';
 };
 const skeleton=setTimeout(()=>{if(current()&&!hasCache&&catalog==='pending')grid.replaceChildren(...Array.from({length:8},()=>{const d=el('div','category-tile skeleton-tile');d.setAttribute('aria-hidden','true');return d}))},350);
 const slow=setTimeout(()=>{if(current()&&catalog==='pending'){
  if(health!=='ready')status.textContent='Taking longer than expected…';
  setCatalogNote(hasCache?'Showing last saved counts. The catalog is taking longer than expected.':'The catalog is taking longer than expected. You can keep typing or retry.',true);
  $('homeCatsNote').textContent=hasCache?'Last loaded categories':'Still connecting to the catalog…';
 }},CATALOG_SLOW_MS);
 const deadline=setTimeout(()=>controller.abort(),CATALOG_TIMEOUT_MS);
 const healthRequest=api('/health',undefined,undefined,controller.signal).then(h=>{
  if(!current())return;
  if(!h||typeof h!=='object'||!Number.isFinite(Number(h.catalog_count)))throw Error('Invalid health response');
  semanticConfigured=h.semantic_index_configured===true;archiveConfigured=h.historical_archive_search_configured===true;
  semanticConfigured=semanticConfigured||h.semantic_concept_search_configured===true;
  health='ready';updateStatus();
 }).catch(()=>{if(current()){health='failed';updateStatus();}});
 const categoriesRequest=api('/api/categories',undefined,undefined,controller.signal).then(data=>{
  if(!current())return;
  const c=normalizeCatalogCategories(data);catalog='ready';cachedCatalogAt=null;displayCatalog(c);
  setCatalogNote(c.length?catalogSummary()+'.':'No catalog categories are available yet. Retry later.',!c.length);
  try{localStorage.setItem('ssCatalogMeta',JSON.stringify({cachedAt:Date.now(),categories:c,catalogInfo:catalogSummary()}));if(c.length)cachedCatalogAt=Date.now();}catch{}
  if(!openedCatalogDeepLink){openedCatalogDeepLink=true;const preset=parseCatalogParams(location.search);if(preset.category&&!c.some(x=>x.name===preset.category))delete preset.category;if(Object.keys(preset).length)browseCatalog('',preset);}
  updateStatus();
 }).catch(()=>{
  if(!current())return;
  catalog='failed';grid.removeAttribute('aria-busy');
  if(hasCache){displayCatalog(categories,{cached:true});setCatalogNote('Could not refresh the catalog. Showing last saved counts, not current availability.',true);}
  else{$('homeCatsNote').textContent='Could not load categories.';grid.replaceChildren(el('p','subtle','The catalog could not be reached. Try again using Retry connection above.'));setCatalogNote('Could not connect to the catalog. Try again; your shopping question stays here.',true);}
  updateStatus();
 }).finally(()=>{clearTimeout(skeleton);clearTimeout(slow);if(current())startDeferred();});
 await Promise.allSettled([healthRequest,categoriesRequest]);clearTimeout(deadline);
 if(current())catalogMetaAttempt=null;
}
$('catalogRetry').onclick=()=>loadCatalogMeta();
loadCatalogMeta();
