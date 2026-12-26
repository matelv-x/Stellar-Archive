'use strict';
// Read-only local archive. SG1 address-book and local-address APIs are polled only for live gate status.
const archive=window.STELLAR_ARCHIVE_DATA;
const worlds=archive.worlds;
const loadedCatalogueRevision=archive.catalogueRevision||'packaged';
const integrationMode=new URLSearchParams(window.location.search).get('mode');
let integrationNav=window.STELLAR_ARCHIVE_NAV||{mode:'standalone',items:[]};
function configuredHostHomeHref(){
 const host=(window.location.hostname||'').toLowerCase();
 const hostHome=integrationNav.homeByHost&&integrationNav.homeByHost[host];
 return typeof hostHome==='string'&&hostHome.startsWith('/')?hostHome:null;
}
function integrationHomeHref(){
 return configuredHostHomeHref()||(integrationMode==='retro'?'/retro/dial.html':'/index.htm');
}
let selected=worlds[0],visible=[];
let localDefaultResolved=false,userSelectedDestination=false;
let liveGateStatuses=new Map(),liveLanAddresses=new Set(),liveStatusState='checking',liveStatusSignature='';
let pendingDestinations=[];
const motionEpoch=performance.now();
let motionNodes=[],motionFrame=0,lastMotionUpdate=0;
const reduceMotion=window.matchMedia('(prefers-reduced-motion: reduce)');
const $=selector=>document.querySelector(selector);
function reloadArchiveWithFreshAssets(reason){
 const url=new URL(window.location.href);
 url.searchParams.set('_stellar_refresh',`${reason}-${Date.now()}`);
 window.location.replace(url.toString());
}
function renderCategoryCounts(){
 const counts={
  all:worlds.length,
  online:worlds.filter(world=>world.category==='fan'&&liveGateStatuses.get(addressKey(world.storedAddress))===true).length,
  offline:worlds.filter(world=>world.category==='fan'&&liveGateStatuses.get(addressKey(world.storedAddress))===false).length,
  standard:worlds.filter(world=>world.category==='standard').length,
  lan:worlds.filter(world=>liveLanAddresses.has(addressKey(world.storedAddress))).length
 };
 const fanPending=['checking','error','stale'].includes(liveStatusState);
 const lanPending=['checking','error'].includes(liveStatusState);
 const labels={all:`ALL ${counts.all} RECORDS`,online:`ONLINE · ${fanPending?'—':counts.online}`,offline:`OFFLINE · ${fanPending?'—':counts.offline}`,standard:`STANDARD · ${counts.standard}`,lan:`LAN · ${lanPending?'—':counts.lan}`};
 $('#category').querySelectorAll('option').forEach(option=>{if(labels[option.value])option.textContent=labels[option.value]});
}
const escapeHtml=value=>String(value).replace(/[&<>'"]/g,char=>({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[char]));
const glyphPath=n=>`assets/glyphs/milkyway/${String(n).padStart(3,'0')}.svg`;
const fandomSearch=name=>`https://stargate.fandom.com/wiki/Special:Search?query=${encodeURIComponent(name)}`;
const gateWorldProfiles={
 'ABYDOS':'https://www.gateworld.net/wiki/Abydos',
 'DESTROYERS':'https://www.gateworld.net/wiki/Stargate_destroyer',
 'DESTINY':'https://www.gateworld.net/wiki/Destiny',
 'Seed Ship#1':'https://www.gateworld.net/wiki/Ancient_seed_ship'
};
function filtered(){
 const q=$('#search').value.toLowerCase().trim();
 const category=$('#category').value;
 const matches=worlds.filter(world=>{
  const address=addressKey(world.storedAddress);
  const categoryMatch=category==='all'||
   (category==='online'&&liveStatusState==='ready'&&world.category==='fan'&&liveGateStatuses.get(address)===true)||
   (category==='offline'&&liveStatusState==='ready'&&world.category==='fan'&&liveGateStatuses.get(address)===false)||
   (category==='standard'&&world.category==='standard')||
   (category==='lan'&&liveLanAddresses.has(address));
  return categoryMatch&&`${world.name} ${world.description} ${world.classification} ${world.fullAddress.join('-')}`.toLowerCase().includes(q);
 });
 if($('#sort-order').value==='alphabetical')return [...matches].sort((a,b)=>a.name.localeCompare(b.name,undefined,{sensitivity:'base',numeric:true}));
 return matches;
}
const visualClass=world=>`visual-${world.id}`;
const addressKey=address=>address.join('-');
function gateOnline(entry,localAddress,directoryFresh){
 const address=addressKey(entry.gate_address);
 if(address===localAddress)return true;
 if(entry.type==='lan')return String(entry.is_gate_online)==='1';
 if(entry.type==='standard')return directoryFresh?true:null;
 if(entry.type==='fan')return directoryFresh?String(entry.is_gate_online)==='1':null;
 return false;
}
function gateStatus(world){
 const online=liveGateStatuses.get(addressKey(world.storedAddress));
 if(typeof online==='boolean')return {label:online?'ONLINE':'OFFLINE',className:online?'online':'offline'};
 return {label:liveStatusState==='checking'?'CHECKING…':'STATUS UNKNOWN',className:'unknown'};
}
const gateGlowClasses=['status-online','status-offline','status-standard','status-lan','status-unknown'];
function gateGlowClass(world,live=gateStatus(world)){
 if(world.category==='standard')return 'status-standard';
 if(world.category==='lan')return 'status-lan';
 if(world.category==='fan')return `status-${live.className}`;
 return 'status-unknown';
}
const normalizedDestinationName=value=>String(value||'').normalize('NFKD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^a-z0-9]+/g,' ').trim();
function pendingDestinationCandidates(entries){
 const candidates=[];
 const seen=new Set();
 for(const entry of entries){
  const name=String(entry.name||entry.gate_name||entry.gateName||'').trim();
  if(!name||!Array.isArray(entry.gate_address)||!entry.gate_address.length)continue;
  const storedAddress=entry.gate_address.map(Number);
  if(storedAddress.some(glyph=>!Number.isInteger(glyph)||glyph<1||glyph>39))continue;
  const nameKey=normalizedDestinationName(name);
  const address=addressKey(storedAddress);
  const exact=worlds.find(world=>normalizedDestinationName(world.name)===nameKey&&addressKey(world.storedAddress)===address);
  if(exact)continue;
  const sameAddress=worlds.filter(world=>addressKey(world.storedAddress)===address);
  const sameName=worlds.filter(world=>normalizedDestinationName(world.name)===nameKey);
  const reason=sameAddress.length?'alias-or-renamed':sameName.length?'address-changed':'new-address';
  const identity=`${nameKey}|${address}`;
  if(seen.has(identity))continue;
  seen.add(identity);
  candidates.push({
   name,
   category:['standard','fan','lan'].includes(entry.type)?entry.type:'fan',
   storedAddress,
   reason,
   existingMatches:[...new Set([...sameAddress,...sameName].map(world=>world.name))]
  });
 }
 return candidates;
}
function renderPendingDestinations(entries){
 pendingDestinations=pendingDestinationCandidates(entries);
 const notice=$('#pending-destinations-notice');
 notice.hidden=!pendingDestinations.length;
 syncPendingNoticePosition();
 if(!pendingDestinations.length)return;
 const count=pendingDestinations.length;
 $('#pending-destinations-title').textContent=`${count} ${count===1?'DESTINATION':'DESTINATIONS'} AWAITING REVIEW`;
 $('#pending-destinations-copy').textContent='Detected in the live address book; Archive data and artwork remain unchanged.';
 $('#pending-destinations-list').innerHTML=pendingDestinations.map(candidate=>`<article class="pending-destination"><strong>${escapeHtml(candidate.name)}</strong><span>${escapeHtml(candidate.category.toUpperCase())} · ${candidate.storedAddress.join(' · ')} · ${escapeHtml(candidate.reason.replaceAll('-',' ').toUpperCase())}</span>${candidate.existingMatches.length?`<span>RELATED ARCHIVE RECORDS: ${escapeHtml(candidate.existingMatches.join(' · '))}</span>`:''}</article>`).join('');
}
function syncPendingNoticePosition(){
 const pending=$('#pending-destinations-notice');
 if(pending)pending.classList.toggle('update-stacked',!$('#update-notice').hidden);
}
function pendingDestinationsExport(){
 return {
  schemaVersion:1,
  generatedAt:new Date().toISOString(),
  source:'Stellar Archive read-only live address-book comparison',
  archiveRecordCount:worlds.length,
  destinations:pendingDestinations.map(candidate=>({...candidate}))
 };
}
function renderGateSummary(counts){
 $('#online-count').textContent=counts?.online??'—';
 $('#offline-count').textContent=counts?.offline??'—';
 $('#standard-count').textContent=counts?.standard??'—';
 $('#lan-count').textContent=counts?.lan??'—';
}
function worldButton(w){
 const live=gateStatus(w);
 const status=live?`<span class="owner-status ${live.className}">${live.label}</span>`:'';
 const objectClass=w.visualMode==='object'?' object-visual':'';
 const spriteIndex=worlds.indexOf(w);
 const thumbnail=w.visualAsset?`<span class="mini-planet-image thumbnail-${spriteIndex}"></span>`:'';
 return `<button class="world ${w.id===selected.id?'active':''}" data-id="${escapeHtml(w.id)}" aria-pressed="${w.id===selected.id}" aria-label="Explore ${escapeHtml(w.name)}"><span class="mini-planet ${visualClass(w)}${objectClass} ${gateGlowClass(w,live)}" aria-hidden="true">${thumbnail}</span><span class="world-text"><span class="world-name">${escapeHtml(w.name)}</span><span class="world-symbols">${w.category.toUpperCase()} · ${w.addressLength} SYMBOLS</span>${status}</span><span class="world-arrow">›</span></button>`;
}
function glyphBox(n,i,total){
 const origin=i===total-1;
 return `<div class="glyph-box ${origin?'origin':''}" aria-label="${origin?'Earth point of origin':`Address symbol ${i+1}`}: glyph ${n}"><img src="${glyphPath(n)}" alt=""><span class="glyph-number">${n}</span></div>`;
}
function renderSelection(){
 if(!visible.length){$('#nodes').innerHTML='';$('#connections').innerHTML='';return;}
 document.querySelectorAll('#worlds .world').forEach(button=>{
  const active=button.dataset.id===selected.id;
  button.classList.toggle('active',active);
  button.setAttribute('aria-pressed',String(active));
 });
 $('#map-galaxy').textContent=selected.galaxy.toUpperCase();
 $('#network-count').textContent=`${selected.addressLength} ADDRESS POINTS`;
 renderAddressPath(selected);
 $('#planet-name').textContent=selected.name;
 $('#console-destination-name').textContent=selected.name.toUpperCase();
 $('#planet-galaxy').textContent=`${selected.galaxy.toUpperCase()} · ${selected.category.toUpperCase()}`;
 $('#planet').className=`planet ${visualClass(selected)}${selected.blackHole&&!selected.visualAsset?' black-hole':''}${selected.visualMode==='object'?' object-visual':''}`;
 $('#designation').textContent=selected.designation;
 $('#environment').textContent=selected.environment;
 $('#archive-class').textContent=selected.classification;
 $('#visual-status').textContent=selected.visualStatus;
 $('#planet-description').textContent=selected.description;
 $('#source-refs').textContent=`Sources: ${selected.sourceRefs.join(' · ')}`;
 $('#planet-research').href=fandomSearch(selected.name);
 const gateWorldUrl=gateWorldProfiles[selected.name];
 $('#gateworld-research').hidden=!gateWorldUrl;
 if(gateWorldUrl)$('#gateworld-research').href=gateWorldUrl;
 $('#record-id').textContent=String(worlds.indexOf(selected)+1).padStart(3,'0');
 $('#evidence-label').textContent=selected.evidenceLevel.replaceAll('-',' ').toUpperCase();
 const live=gateStatus(selected);
 $('#record-state').innerHTML=`<i></i> ${live.label}`;
 $('#glyphs').className=`glyphs glyph-count-${selected.addressLength}`;
 $('#glyphs').innerHTML=selected.fullAddress.map((n,i)=>glyphBox(n,i,selected.fullAddress.length)).join('');
 const correction=selected.addressStatus==='episode-frame-corrected-local'?' · LOCAL FRAME CORRECTION APPLIED':selected.addressStatus==='disputed-source-preserved'?' · DISPUTED SOURCE VALUE PRESERVED':'';
 $('#numeric-address').textContent=`SOURCE STORED: ${selected.storedAddress.join(' · ')}  |  ARCHIVE COMPLETE: ${selected.fullAddress.join(' · ')}  |  ${selected.addressLength} SYMBOLS${correction}`;
 $('#select-address').href=dialHref(selected);
}
function updateRenderedGateStatuses(){
 document.querySelectorAll('#worlds .world').forEach(button=>{
  const world=worlds.find(entry=>entry.id===button.dataset.id);
  if(!world)return;
  const live=gateStatus(world);
  let status=button.querySelector('.owner-status');
  if(!status){status=document.createElement('span');button.querySelector('.world-text')?.append(status)}
  status.className=`owner-status ${live.className}`;
  status.textContent=live.label;
  const thumbnail=button.querySelector('.mini-planet');
  if(thumbnail){
   thumbnail.classList.remove(...gateGlowClasses);
   thumbnail.classList.add(gateGlowClass(world,live));
  }
 });
 const live=gateStatus(selected);
 $('#record-state').innerHTML=`<i></i> ${live.label}`;
}
function render(){
 visible=filtered();
 if(visible.length&&!visible.some(w=>w.id===selected.id))selected=visible[0];
 $('#world-count').textContent=String(visible.length).padStart(3,'0');
 $('#empty').hidden=visible.length>0;
 $('#worlds').innerHTML=visible.map(worldButton).join('');
 renderSelection();
}
function renderAddressPath(world){
 const full=world.fullAddress;
 const references=full.map((glyph,index)=>({glyph,index,slot:archive.glyphPositions[glyph]}));
 $('#nodes').innerHTML=`<button class="node active position-${world.id}" data-id="${escapeHtml(world.id)}" data-base-x="${world.x}" data-base-y="${world.y}" aria-label="Selected destination ${escapeHtml(world.name)}"><span class="node-dot"></span><span class="node-label">${escapeHtml(world.name)}</span></button>`+references.map(({glyph,index,slot})=>{
  const origin=index===full.length-1;
  const label=origin?`ORIGIN · ${glyph}`:`G${index+1} · ${glyph}`;
  const edge=archive.glyphPositions[glyph].x>70?' glyph-edge-right':'';
  return `<div class="node address-node glyph-position-${glyph}${origin?' origin-node':''}${edge}" data-glyph="${glyph}" data-base-x="${slot.x}" data-base-y="${slot.y}" aria-label="${origin?'Earth point of origin':`Address point ${index+1}`}, glyph ${glyph}"><span class="node-dot"></span><span class="node-label">${label}</span></div>`;
 }).join('');
 $('#connections').innerHTML=references.map(({index})=>`<line class="network-link${index===full.length-1?' origin-link':''}"/>`).join('');
 prepareDifferentialMotion();
}
function orbitDuration(radius){
 const normalized=Math.min(1,radius/48);
 return 75+Math.pow(normalized,.82)*165;
}
function prepareDifferentialMotion(){
 motionNodes=[...document.querySelectorAll('#nodes .node')].map(node=>{
  const x=Number(node.dataset.baseX),y=Number(node.dataset.baseY);
  const dx=x-50,dy=y-50;
  return {node,radius:Math.hypot(dx,dy),angle:Math.atan2(dy,dx),duration:orbitDuration(Math.hypot(dx,dy)),x,y};
 });
 updateDifferentialMotion(performance.now());
 if(!reduceMotion.matches&&!motionFrame)motionFrame=requestAnimationFrame(animateDifferentialMotion);
}
function updateDifferentialMotion(now){
 const elapsed=(now-motionEpoch)/1000;
 for(const entry of motionNodes){
  const angle=entry.angle+(Math.PI*2*elapsed/entry.duration);
  entry.x=50+Math.cos(angle)*entry.radius;
  entry.y=50+Math.sin(angle)*entry.radius;
  entry.node.style.left=`${entry.x}%`;
  entry.node.style.top=`${entry.y}%`;
  entry.node.dataset.orbitDuration=entry.duration.toFixed(2);
 }
 const active=motionNodes[0];
 const lines=[...document.querySelectorAll('#connections .network-link')];
 if(active)lines.forEach((line,index)=>{
  const target=motionNodes[index+1];
  if(!target)return;
  line.setAttribute('x1',String(active.x*10));
  line.setAttribute('y1',String(active.y*8));
  line.setAttribute('x2',String(target.x*10));
  line.setAttribute('y2',String(target.y*8));
 });
}
function animateDifferentialMotion(now){
 motionFrame=0;
 if(reduceMotion.matches||document.visibilityState==='hidden')return;
 if(now-lastMotionUpdate>=33){lastMotionUpdate=now;updateDifferentialMotion(now)}
 motionFrame=requestAnimationFrame(animateDifferentialMotion);
}
reduceMotion.addEventListener?.('change',()=>{
 if(reduceMotion.matches&&motionFrame){cancelAnimationFrame(motionFrame);motionFrame=0;updateDifferentialMotion(motionEpoch)}
 else if(!reduceMotion.matches&&!motionFrame)motionFrame=requestAnimationFrame(animateDifferentialMotion);
});
document.addEventListener('visibilitychange',()=>{
 if(document.visibilityState==='visible'&&!reduceMotion.matches&&!motionFrame)motionFrame=requestAnimationFrame(animateDifferentialMotion);
});
function choose(event){const button=event.target.closest('[data-id]');if(!button)return;userSelectedDestination=true;selected=worlds.find(w=>w.id===button.dataset.id);renderSelection()}
$('#worlds').addEventListener('click',choose);
$('#nodes').addEventListener('click',choose);
$('#search').addEventListener('input',render);
$('#category').addEventListener('change',render);
$('#sort-order').addEventListener('change',render);
function showDialog(title,copy){$('#details').classList.remove('about-dialog');$('#dialog-title').textContent=title;$('#dialog-copy').textContent=copy;$('#dialog-maintenance').hidden=true;$('#dialog-links').hidden=true;$('#dialog-links').innerHTML='';$('#details').showModal()}
function dialHref(world){
  const address=world.storedAddress.join('-');
  const hostReceiver=configuredHostHomeHref();
  if(hostReceiver){
    const separator=hostReceiver.includes('?')?'&':'?';
    return `${hostReceiver}${separator}address=${encodeURIComponent(address)}&source=stellar-archive`;
  }
  const dialTarget=integrationMode==='retro'?'retro':integrationMode==='original'?'original':integrationNav.dialTarget;
  if(dialTarget==='v3')return '#';
  if(dialTarget==='retro'){
    const page=world.storedAddress.length>6?'dial9.html':'dial.html';
    return `/retro/${page}?address=${encodeURIComponent(address)}`;
  }
  return `/index.htm?address=${encodeURIComponent(address)}`;
}
$('#select-address').addEventListener('click',async event=>{
 const dialTarget=integrationMode==='retro'?'retro':integrationMode==='original'?'original':integrationNav.dialTarget;
 if(dialTarget!=='v3')return;
 event.preventDefault();
 const button=$('#select-address');
 if(button.dataset.busy==='1')return;
 button.dataset.busy='1';
 try{
  const response=await fetch('/stellar-archive/api/dial',{
   method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({address:selected.storedAddress.join('-')})
  });
  const payload=await response.json().catch(()=>({}));
  if(!response.ok)throw new Error(payload.error||`HTTP ${response.status}`);
  window.alert(payload.message||'Dial accepted by SG1_v3');
 }catch(error){window.alert(`Dial failed: ${error.message}`)}
 finally{delete button.dataset.busy}
});
function configureIntegration(){
 $('.brand').href=integrationHomeHref();
 renderIntegrationNav();
}
function fitMastheadContents(){
 const inner=$('.masthead-inner');
 const brand=$('.brand');
 const controls=$('.masthead-controls');
 inner.style.transform='none';
 const naturalWidth=brand.scrollWidth+controls.scrollWidth+24;
 const scale=Math.min(1,inner.clientWidth/naturalWidth);
 inner.style.transform=`scale(${scale})`;
}
function fitArchiveToWindow(){
 const shell=$('#archive-shell');
 const width=window.innerWidth;
 const height=window.innerHeight;
 const mobile=window.matchMedia('(max-width:600px)').matches;
 const shortWindow=!mobile&&height<900;
 document.documentElement.classList.toggle('mobile-layout',mobile);
 document.documentElement.classList.toggle('short-window-layout',shortWindow);
 if(mobile){
  shell.style.zoom='1';
  shell.style.width='100%';
  shell.style.height='auto';
  shell.dataset.scale='1.0000';
  shell.dataset.scrollMode='window';
  $('.masthead-inner').style.transform='none';
  return;
 }
 const scale=Math.min(1,Math.max(.55,width/1400));
 shell.style.zoom=String(scale);
 shell.style.width=`${width/scale}px`;
 shell.style.height=`${height/scale}px`;
 shell.dataset.scale=scale.toFixed(4);
 shell.dataset.scrollMode=shortWindow?'catalogue-panel':'records';
 fitMastheadContents();
}
function updateInstalledGateName(value){
 const name=String(value||'').trim();
 if(name)$('#installed-gate-name').textContent=name.toUpperCase();
}
function renderIntegrationNav(){
 const nav=$('#integration-nav');
 const items=[...(integrationNav.items||[]).map(item=>String(item.label||'').toUpperCase()==='HOME'?{...item,href:integrationHomeHref()}:item),{label:'ABOUT',action:'about'}];
 nav.innerHTML=items.map(item=>{
  const label=escapeHtml(item.label||'LINK');
  if(item.children?.length)return `<details class="integration-dropdown"><summary class="integration-button">${label}</summary><div class="integration-menu">${item.children.map(child=>navItemHtml(child)).join('')}</div></details>`;
  return navItemHtml(item);
 }).join('');
 nav.onclick=event=>{
  const button=event.target.closest('[data-nav-action]');
  if(!button)return;
  const action=button.dataset.navAction;
  if(action==='about')showAboutDialog();
  if(['restart','reboot','shutdown'].includes(action))runSystemAction(action);
 };
 updateAboutUpdateIndicator();
 fitMastheadContents();
}
async function refreshIntegrationNavigation(){
 const response=await fetch(`data/integration-nav.js?maintenance=${Date.now()}`,{cache:'no-store',credentials:'same-origin'});
 if(!response.ok)throw new Error(`HTTP ${response.status}`);
 const source=await response.text();
 const match=source.match(/^\s*window\.STELLAR_ARCHIVE_NAV\s*=\s*(\{[\s\S]*\})\s*;\s*$/);
 if(!match)throw new Error('invalid navigation payload');
 const payload=JSON.parse(match[1]);
 if(!payload||!Array.isArray(payload.items))throw new Error('invalid navigation items');
 integrationNav=payload;
 renderIntegrationNav();
}
function navItemHtml(item){
  const label=escapeHtml(item.label||'LINK');
  if(item.href)return `<a class="integration-button${item.addon?' addon':''}" href="${escapeHtml(item.href)}"${item.title?` title="${escapeHtml(item.title)}"`:''}>${label}</a>`;
  return `<button class="integration-button${item.addon?' addon':''}" type="button" data-nav-action="${escapeHtml(item.action||'')}">${label}</button>`;
}
function confirmSystemAction(config,onApprove,onCancel=()=>{}){
 const dialog=$('#system-action-confirm');
 $('#system-action-title').textContent=config.title;
 $('#system-action-question').textContent=config.question;
 $('#system-action-approve').textContent=config.label;
 let settled=false;
 const finish=approved=>{
  if(settled)return;
  settled=true;
  // Start the approved operation from the user's click handler before closing
  // the modal. Safari can otherwise drop the async continuation after
  // HTMLDialogElement.close(), leaving the confirmation visibly accepted but
  // never sending the POST request.
  if(approved)onApprove();else onCancel();
  dialog.close();
 };
 $('#system-action-cancel').onclick=()=>finish(false);
 $('#system-action-approve').onclick=()=>finish(true);
 dialog.oncancel=event=>{event.preventDefault();finish(false)};
 dialog.showModal();
}
function isExpectedSystemDisconnect(error){
 return /HTTP 50[234]|Failed to fetch|Load failed|NetworkError/i.test(String(error?.message||error));
}
async function timedSystemRequest(url,options,timeout,allowEmpty=false){
 const controller=new AbortController();
 const timer=setTimeout(()=>controller.abort(),timeout);
 try{
  return await maintenanceRequest(url,{...options,signal:controller.signal},allowEmpty);
 }finally{
  clearTimeout(timer);
 }
}
async function readSystemStatus(action){
 const status=await timedSystemRequest(`/stargate/get/stellar_archive_system_status?probe=${Date.now()}`,{},4000);
 const token=/^[0-9a-f]{32}$/i;
 if(status.success!==true||!token.test(status.service_instance)
     ||(action==='reboot'&&!token.test(status.boot_instance))){
  throw new Error('Gate status verification is unavailable.');
 }
 return status;
}
function systemImage(source){
 const image=new Image();
 image.alt='';
 image.draggable=false;
 image.src=source;
 return image;
}
async function decodeSystemImages(images){
 try{
  await Promise.all(images.map(image=>image.decode()));
  return true;
 }catch{
  return false;
 }
}
async function loadSystemGateArt(gate){
 if(gate.dataset.art==='ready')return;
 const source='assets/system-monitor/';
 const names=['gate-base','gate-glyph-ring','gate-chevron-cover-off','gate-chevron-cover-on',
  'gate-chevron-v-off','gate-chevron-v-on'];
 const layers=names.map(name=>systemImage(`${source}${name}.png`));
 if(!await decodeSystemImages(layers)||gate.dataset.art==='ready')return;
 const [base,glyph,...lights]=layers;
 const ring=document.createElement('canvas');
 ring.width=ring.height=768;
 ring.className='system-gate-ring-layer';
 const context=ring.getContext('2d');
 if(!context)return;
 const center=ring.width/2;
 context.save();
 context.beginPath();
 context.arc(center,center,ring.width*.439,0,Math.PI*2);
 context.clip();
 context.drawImage(base,0,0,ring.width,ring.height);
 context.restore();
 context.drawImage(glyph,0,0,ring.width,ring.height);
 const labels=['cover-off','cover-on','v-off','v-on'];
 lights.forEach((image,index)=>{image.className=`system-gate-chevron-layer ${labels[index]}`});
 const chevrons=gate.querySelector('.system-progress-chevrons');
 gate.insertBefore(ring,chevrons);
 for(const chevron of chevrons.children)chevron.append(...lights.map(image=>image.cloneNode()));
 gate.dataset.art='ready';
}
async function loadSystemWormhole(horizon){
 if(horizon.firstElementChild||matchMedia('(prefers-reduced-motion: reduce)').matches)return;
 const image=systemImage('assets/system-monitor/wormhole.gif');
 if(await decodeSystemImages([image])&&!horizon.firstElementChild)horizon.append(image);
}
async function monitorSystemAction(action,config,request){
 const dialog=$('#system-action-progress');
 const title=$('#system-progress-title');
 const message=$('#system-progress-message');
 const close=$('#system-progress-close');
 const chevrons=dialog.querySelectorAll('.system-progress-chevrons i');
 const loadGraphics=()=>Promise.all([
  loadSystemGateArt(dialog.querySelector('.system-progress-gate')),
  loadSystemWormhole(dialog.querySelector('.system-progress-horizon'))
 ]);
 const reducedMotion=matchMedia('(prefers-reduced-motion: reduce)').matches;
 let lit=0;
 chevrons.forEach(chevron=>chevron.classList.remove('is-lit'));
 const update=async(state,count,text)=>{
  while(lit>count)chevrons[--lit].classList.remove('is-lit');
  while(lit<count){
   if(lit&&!reducedMotion)await new Promise(resolve=>setTimeout(resolve,160));
   chevrons[lit++].classList.add('is-lit');
  }
  dialog.dataset.state=state;
  if(message.textContent!==text)message.textContent=text;
 };
 title.textContent=config.title;
 close.hidden=true;
 close.onclick=()=>dialog.close();
 dialog.oncancel=event=>{if(close.hidden)event.preventDefault()};
 update('checking',1,'Reading the current Stargate status.');
 dialog.showModal();
 const graphics=loadGraphics();
 try{
  let before;
  try{
   before=await readSystemStatus(action);
  }catch{
   throw new Error('The gate status check failed. No command was sent.');
  }
  await update('sending',3,'Sending the command.');
  let acknowledged=true;
  try{
   await timedSystemRequest(config.endpoint,request,12000,action==='reboot');
  }catch(error){
   if(error.name!=='AbortError'&&!isExpectedSystemDisconnect(error))throw error;
   acknowledged=false;
  }
  const waiting=acknowledged?'Command accepted. Waiting for Stargate to return.':
   'Command response interrupted. Checking whether Stargate restarts.';
  await update('waiting',5,waiting);
  const deadline=performance.now()+(action==='reboot'?180000:90000);
  let previous=null;
  while(performance.now()<deadline){
   await new Promise(resolve=>setTimeout(resolve,1500));
   const current=await readSystemStatus(action).catch(()=>null);
   const changed=current&&(action==='reboot'?current.boot_instance!==before.boot_instance:
    current.service_instance!==before.service_instance);
   if(!changed){
    previous=null;
    await update('waiting',5,waiting);
    continue;
   }
   if(previous?.service_instance===current.service_instance&&previous.boot_instance===current.boot_instance){
    await update('complete',9,action==='reboot'?'Reboot complete. Stargate is responding.':'Restart complete. Stargate is responding.');
    void graphics.then(loadGraphics);
    return;
   }
   previous=current;
   await update('verifying',7,'Stargate is responding. Verifying the new session.');
  }
  throw new Error(action==='reboot'?'Reboot could not be confirmed before the status check timed out.':
   'Restart could not be confirmed before the status check timed out.');
 }catch(error){
  await update('failed',lit,error.message||'System action failed.');
 }finally{
  close.hidden=false;
  close.focus();
 }
}
function runSystemAction(action){
 const config={
  restart:{title:'RESTART SOFTWARE',question:'Restart Stargate software?',label:'RESTART',endpoint:'/stargate/do/stellar_archive_restart'},
  reboot:{title:'REBOOT RASPBERRY PI',question:'Reboot the Raspberry Pi?',label:'REBOOT',endpoint:'/stargate/do/reboot'},
  shutdown:{title:'SHUT DOWN RASPBERRY PI',question:'Shut down the Raspberry Pi?',label:'SHUT DOWN',endpoint:'/stargate/do/shutdown'}
 }[action];
 if(!config)return;
 confirmSystemAction(config,async()=>{
  const request={method:'POST',headers:{'Content-Type':'application/json'},body:'{}'};
  if(action!=='shutdown'){
   await monitorSystemAction(action,config,request);
   return;
  }
  try{
   await maintenanceRequest(config.endpoint,request);
  }catch(error){
   const message=String(error?.message||error);
   if(isExpectedSystemDisconnect(error)){
    showDialog('ACTION SENT','The shutdown command was sent. A temporary connection error is expected while the Raspberry Pi shuts down.');
    return;
   }
   showDialog('ACTION FAILED',`System action failed: ${message}`);
  }
 });
}
const archiveLinks=[
 ['GAIA VISUAL AND SCIENCE','ESA Gaia Milky Way map (2025)','https://www.cosmos.esa.int/web/gaia/milky-way'],
 ['GAIA VISUAL AND SCIENCE','ESA Gaia differential rotation','https://www.cosmos.esa.int/web/gaia/dr3-where-do-the-stars-go-or-come-from'],
 ['GAIA VISUAL AND SCIENCE','CC BY-SA 3.0 IGO licence','https://creativecommons.org/licenses/by-sa/3.0/igo/'],
 ['PORTALS AND ENCYCLOPEDIAS','Stargate Wiki','https://stargate.fandom.com/wiki/Stargate_Wiki'],
 ['PORTALS AND ENCYCLOPEDIAS','Stargate Fandom','https://stargate.fandom.com/'],
 ['PORTALS AND ENCYCLOPEDIAS','GateWorld','https://www.gateworld.net/'],
 ['PORTALS AND ENCYCLOPEDIAS','Richard Dean Anderson','https://www.rdanderson.com/'],
 ['PORTALS AND ENCYCLOPEDIAS','Stargate SG-1 Solutions','https://www.stargate-sg1-solutions.com/'],
 ['PORTALS AND ENCYCLOPEDIAS','GateWorld Wiki','https://www.gateworld.net/wiki/Main_Page'],
 ['PORTALS AND ENCYCLOPEDIAS','SG-1 Solutions Wiki','https://www.stargate-sg1-solutions.com/wiki/Main_Page'],
 ['PORTALS AND ENCYCLOPEDIAS','Stargate Wiki (NOIP)','https://en.stargatewiki.noip.me/'],
 ['PORTALS AND ENCYCLOPEDIAS','Neoseeker Stargate Wiki','https://stargate.neoseeker.com/wiki/Main_Page'],
 ['PORTALS AND ENCYCLOPEDIAS','Save Stargate','https://savestargate.com/'],
 ['INTERNATIONAL WEBSITES','Stargate Fusion','https://www.stargate-fusion.com/'],
 ['INTERNATIONAL WEBSITES','Stargate Initiative','https://www.stargateinitiative.com/'],
 ['INTERNATIONAL WEBSITES','Stargate Project Germany','https://www.stargate-project.de/'],
 ['INTERNATIONAL WEBSITES','Stargate Project Fansites','https://www.stargate-project.de/stargate-fansites'],
 ['INTERNATIONAL WEBSITES','Stargate Initiative Community','https://www.stargateinitiative.com/communaute'],
 ['REPLICAS, PROPS, AND FORUMS','SG-1 Props','https://www.sg1props.com/'],
 ['REPLICAS, PROPS, AND FORUMS','SG-1 Props Forum','https://www.sg1props.com/forums/viewforum.php?f=2'],
 ['REPLICAS, PROPS, AND FORUMS','GateWorld Forum','https://forum6.gateworld.net/'],
 ['ARCHIVES AND DIRECTORIES','Websites and Wikis Archive','https://stargate.fandom.com/wiki/Websites_and_wikis'],
 ['ARCHIVES AND DIRECTORIES','SG-1 Solutions Archive','https://stargate-sgc.fandom.com/wiki/Stargate_SG-1_Solutions'],
 ['ARCHIVES AND DIRECTORIES','Squidge SGA Links','https://classic.squidge.org/fictionr/sga/links.php'],
 ['ADDITIONAL PAGES','SG-1 Props Catalogue','https://www.sg1props.com/props'],
 ['ADDITIONAL PAGES','GateWorld FAQ','https://www.gateworld.net/faq'],
 ['ADDITIONAL PAGES','GateWorld Site History','https://www.gateworld.net/site-history/']
];
function showAboutDialog(){
 $('#details').classList.add('about-dialog');
 $('#dialog-title').textContent='STARGATE · LIST OF WEBSITES';
 $('#dialog-copy').textContent=`A local archive of ${archive.count} destinations. Galaxy visual adapted from ESA/Gaia/DPAC and Stefan Payne-Wardenaar, CC BY-SA 3.0 IGO. Differential motion is accelerated and illustrative; destination coordinates are not Gaia measurements. Some archived external links may no longer work.`;
 const links=$('#dialog-links');
 let section='';
 links.innerHTML=archiveLinks.map(([category,label,url])=>{const heading=category===section?'':`<h3>${escapeHtml(category)}</h3>`;section=category;return `${heading}<a href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(label)} <span>↗</span></a>`}).join('');
 links.hidden=false;
 $('#dialog-maintenance').hidden=false;
 $('#details').showModal();
 return loadInstalledAddons();
}
async function maintenanceRequest(url,options={},allowEmpty=false){
 const headers={...(options.headers||{}),'X-Stellar-Archive-Request':'same-origin'};
 const response=await fetch(url,{cache:'no-store',credentials:'same-origin',...options,headers});
 const invalidPayload={success:false,message:`HTTP ${response.status}`};
 let payload;
 if(allowEmpty){
  const raw=await response.text();
  try{payload=raw.trim()?JSON.parse(raw):{}}catch{payload=invalidPayload}
 }else payload=await response.json().catch(()=>invalidPayload);
 if(!response.ok||payload.success===false)throw new Error(payload.message||`HTTP ${response.status}`);
 return payload;
}
const automaticUpdateInterval=6*60*60*1000;
const automaticUpdateCacheKey='stellar-archive-update-check-v2';
const dismissedUpdateStorageKey='stellar-archive-dismissed-update-v1';
const installedArchiveVersion='1.5.49';
let automaticUpdateSummary=null;
let automaticAddonPayload=null;
let addonsLastCheckedAt=0;
function updateAboutUpdateIndicator(){
 const button=document.querySelector('[data-nav-action="about"]');
 if(button)button.classList.toggle('update-available',Boolean(automaticUpdateSummary?.count));
}
function updateSummarySignature(summary){
 return [summary.archiveLatest||'',...(summary.addonUpdates||[]).map(addon=>`${addon.id}:${addon.latest_revision||''}`).sort()].join('|');
}
function updateNotesMarkup(notes,url){
 const lines=Array.isArray(notes)?notes.filter(note=>typeof note==='string'&&note.trim()):[];
 const link=typeof url==='string'&&url.startsWith('https://github.com/matelv-x/')
  ? `<a href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer">View changes ↗</a>`:'';
 if(!lines.length&&!link)return '';
 const list=lines.length?`<ul>${lines.map(note=>`<li>${escapeHtml(note)}</li>`).join('')}</ul>`:'';
 return `${list}${link}`;
}
function applyAutomaticUpdateSummaryToMaintenance(summary){
 const latest=summary?.archiveLatest||'';
 const archiveRow=document.querySelector('#dialog-maintenance .archive-row');
 const archiveButton=$('#check-archive-update');
 if(archiveRow)archiveRow.classList.toggle('update-row',Boolean(latest));
 if(archiveButton)archiveButton.textContent=latest?'UPDATE':'CHECK FOR UPDATES';
 if(latest)$('#maintenance-status').textContent=`Stellar Archive ${latest} is available.`;
 const notes=$('#archive-update-notes');
 notes.innerHTML=latest?updateNotesMarkup(summary.archiveNotes,summary.archiveChangesUrl):'';
 notes.hidden=!notes.innerHTML;
}
function showAutomaticUpdateSummary(summary){
 automaticUpdateSummary=summary?.count?summary:null;
 const notice=$('#update-notice');
 applyAutomaticUpdateSummaryToMaintenance(automaticUpdateSummary);
 updateAboutUpdateIndicator();
 if(!automaticUpdateSummary){notice.hidden=true;syncPendingNoticePosition();return}
 const signature=updateSummarySignature(automaticUpdateSummary);
 let dismissed='';
 try{dismissed=sessionStorage.getItem(dismissedUpdateStorageKey)||''}catch(error){}
 if(dismissed===signature){notice.hidden=true;syncPendingNoticePosition();return}
 const archiveCount=automaticUpdateSummary.archiveLatest?1:0;
 const addonCount=automaticUpdateSummary.addonUpdates.length;
 const parts=[];
 if(archiveCount)parts.push(`Stellar Archive ${automaticUpdateSummary.archiveLatest}`);
 if(addonCount)parts.push(`${addonCount} add-on update${addonCount===1?'':'s'}`);
 $('#update-notice-title').textContent=automaticUpdateSummary.count===1?'1 UPDATE AVAILABLE':`${automaticUpdateSummary.count} UPDATES AVAILABLE`;
 $('#update-notice-copy').textContent=`${parts.join(' and ')} ${automaticUpdateSummary.count===1?'is':'are'} ready to review.`;
 notice.hidden=false;
 syncPendingNoticePosition();
}
function cachedAutomaticUpdateSummary(){
 try{
  const cached=JSON.parse(localStorage.getItem(automaticUpdateCacheKey)||'null');
  if(!cached||cached.installedVersion!==installedArchiveVersion||Date.now()-Number(cached.checkedAt)>automaticUpdateInterval)return null;
  return cached.summary||{count:0,archiveLatest:'',addonUpdates:[]};
 }catch(error){return null}
}
function cacheAutomaticUpdateSummary(summary){
 try{localStorage.setItem(automaticUpdateCacheKey,JSON.stringify({installedVersion:installedArchiveVersion,checkedAt:Date.now(),summary}))}catch(error){}
}
async function checkUpdatesAutomatically({force=false}={}){
 if(!force){
  const cached=cachedAutomaticUpdateSummary();
  if(cached){showAutomaticUpdateSummary(cached);return cached}
 }
 const [archiveResult,addonsResult]=await Promise.allSettled([
  maintenanceRequest('/stargate/get/stellar_archive_update'),
  maintenanceRequest('/stargate/get/stellar_archive_addons')
 ]);
 const archiveStatus=archiveResult.status==='fulfilled'?archiveResult.value:null;
 const addonPayload=addonsResult.status==='fulfilled'?addonsResult.value:null;
 if(addonPayload){
  automaticAddonPayload=addonPayload;
  addonsLastCheckedAt=Date.now();
  renderAddons(addonPayload.addons||[],addonPayload.available||[]);
 }
 const addonUpdates=(addonPayload?.addons||[]).filter(addon=>addon.update_available===true).map(addon=>({id:addon.id,name:addon.name,latest_revision:addon.latest_revision||''}));
 const archiveLatest=archiveStatus?.update_available===true?archiveStatus.latest_version:'';
 const summary={count:(archiveLatest?1:0)+addonUpdates.length,archiveLatest,addonUpdates,
  archiveNotes:archiveStatus?.update_notes||[],archiveChangesUrl:archiveStatus?.release_url||''};
 if(archiveStatus){
  $('#maintenance-status').textContent=archiveLatest?`Stellar Archive ${archiveLatest} is available.`:`Stellar Archive ${archiveStatus.current_version} is up to date.`;
 }
 if(archiveStatus||addonPayload)cacheAutomaticUpdateSummary(summary);
 showAutomaticUpdateSummary(summary);
 return summary;
}
$('#update-notice-open').addEventListener('click',async()=>{
 $('#update-notice').hidden=true;
 syncPendingNoticePosition();
 const installedFold=document.querySelector('#dialog-maintenance .maintenance-fold');
 if(installedFold)installedFold.open=true;
 await showAboutDialog();
 const firstUpdate=document.querySelector('#addon-list .update-row');
 if(firstUpdate)firstUpdate.scrollIntoView({block:'center'});
});
$('#update-notice-close').addEventListener('click',()=>{
 if(automaticUpdateSummary){try{sessionStorage.setItem(dismissedUpdateStorageKey,updateSummarySignature(automaticUpdateSummary))}catch(error){}}
 $('#update-notice').hidden=true;
 syncPendingNoticePosition();
});
function setMaintenanceBusy(busy,message){
 $('#check-archive-update').disabled=busy;
 $('#update-archive-local').disabled=busy;
 $('#uninstall-archive').disabled=busy;
 if(message)$('#maintenance-status').textContent=message;
}
let installedAddons=[];
let availableAddons=[];
const reviewedAddonRepositories=new Set();
const reviewedAddonStorageKey='stellar-archive-reviewed-addons-v1';
try{
 for(const id of JSON.parse(sessionStorage.getItem(reviewedAddonStorageKey)||'[]'))reviewedAddonRepositories.add(String(id));
}catch(error){}
function rememberReviewedAddon(id){
 reviewedAddonRepositories.add(id);
 try{sessionStorage.setItem(reviewedAddonStorageKey,JSON.stringify([...reviewedAddonRepositories]))}catch(error){}
}
function addonRevision(value){return value?escapeHtml(value):'UNKNOWN'}
function renderAddons(addons,available){
 installedAddons=addons||[];
 availableAddons=available||[];
 const updateCandidates=installedAddons.filter(addon=>addon.update_available===true&&addon.can_update&&!addon.check_error);
 const host=$('#addon-list');
 $('#installed-addon-count').textContent=`(${installedAddons.length+1})`;
 $('#available-addon-count').textContent=`(${availableAddons.length})`;
 const updateAll=$('#update-all-addons');
 updateAll.hidden=!updateCandidates.length;
 updateAll.disabled=installedAddons.some(addon=>addon.task?.state==='running');
 updateAll.textContent=`UPDATE ALL (${updateCandidates.length})`;
 $('#addon-manager-status').textContent=updateCandidates.length
  ?`${updateCandidates.length} updates: ${updateCandidates.map(addon=>addon.name).join(' · ')}`
  :(installedAddons.length?`${installedAddons.length} supported matelv-x add-on${installedAddons.length===1?'':'s'} detected; all known revisions are current.`:'No supported matelv-x add-ons are currently installed.');
 host.innerHTML=installedAddons.map(addon=>{
  const task=addon.task||{};
  const running=task.state==='running';
  let state=addon.check_error?`Update check unavailable: ${addon.check_error}`:(addon.update_available===true?'UPDATE AVAILABLE':(addon.update_available===false?'UP TO DATE':'INSTALLED VERSION UNKNOWN'));
  if(addon.manual_release)state='MANUALLY MANAGED';
  if(addon.installed_dependents?.length)state+=` · REQUIRED BY ${addon.installed_dependents.join(', ')}`;
  else if(!addon.can_uninstall&&!addon.manual_release)state+=` · SAFE AUTOMATIC UNINSTALL UNAVAILABLE`;
  if(task.message&&task.state!=='idle')state=task.message;
  const updateDisabled=running||!addon.can_update;
  const uninstallDisabled=running||!addon.can_uninstall;
  const notes=addon.manual_release
   ?updateNotesMarkup(addon.manual_release.notes,addon.manual_release.url)
   :(addon.update_available===true&&!addon.check_error?updateNotesMarkup(addon.update_notes,addon.changes_url):'');
  return `<article class="addon-row${addon.update_available===true?' update-row':''}" data-addon-id="${escapeHtml(addon.id)}"><div class="addon-row-head"><div><a class="addon-row-name" href="${escapeHtml(addon.repository_url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(addon.name)} ↗</a><div class="addon-row-meta${addon.check_error?' error':''}">${escapeHtml(state)} · LOCAL ${addonRevision(addon.current_revision)} · GITHUB ${addonRevision(addon.latest_revision)}</div>${notes?`<div class="update-notes">${notes}</div>`:''}</div></div>${addon.manual_release?'':`<div class="dialog-actions"><button type="button" data-addon-action="update" ${updateDisabled?'disabled':''}>${addon.update_available===true?'UPDATE':'CHECK'}</button><button type="button" class="danger" data-addon-action="uninstall" ${uninstallDisabled?'disabled':''}>UNINSTALL</button></div>`}</article>`
 }).join('');
 $('#available-addon-list').innerHTML=availableAddons.map(addon=>{
  const reviewed=reviewedAddonRepositories.has(addon.id);
  const safe=addon.can_install;
  const task=addon.task||{};
  const running=task.state==='running';
  const dependencyBlock=addon.missing_dependencies?.length
   ?`INSTALL REQUIRED ADD-ON FIRST: ${(addon.missing_dependency_names||addon.missing_dependencies).join(', ')}`
   :'';
  const state=task.message&&task.state!=='idle'?task.message:(addon.check_error?`Repository unavailable: ${addon.check_error}`:(dependencyBlock||(safe?'SAFE UNINSTALL VERIFIED':'INSTALLATION BLOCKED · SAFE UNINSTALL REQUIRED')));
  return `<article class="addon-row" data-addon-id="${escapeHtml(addon.id)}"><div class="addon-row-head"><div><span class="addon-row-name">${escapeHtml(addon.name)}</span><div class="addon-row-meta${addon.check_error||!safe?' error':''}">${escapeHtml(state)} · GITHUB ${addonRevision(addon.latest_revision)}</div></div></div><div class="dialog-actions"><button type="button" class="addon-info" data-addon-action="info" aria-label="Open ${escapeHtml(addon.name)} repository information">ⓘ INFO</button><button type="button" data-addon-action="install" ${running||!reviewed||!safe||!!addon.check_error?'disabled':''}>INSTALL</button></div></article>`;
 }).join('');
}
async function loadInstalledAddons(){
 if(automaticAddonPayload&&Date.now()-addonsLastCheckedAt<5*60*1000){
  renderAddons(automaticAddonPayload.addons||[],automaticAddonPayload.available||[]);
  return automaticAddonPayload;
 }
 $('#refresh-addons').disabled=true;
 $('#addon-manager-status').textContent='Detecting installed add-ons and checking GitHub…';
 try{
  const payload=await maintenanceRequest('/stargate/get/stellar_archive_addons');
  automaticAddonPayload=payload;
  addonsLastCheckedAt=Date.now();
  renderAddons(payload.addons||[],payload.available||[]);
  return payload;
 }catch(error){
  $('#addon-manager-status').textContent=`Add-on detection failed: ${error.message}`;
 }finally{$('#refresh-addons').disabled=false}
}
let addonProgressContext=null;
let addonConfirmResolve=null;
let pendingAddonOptions={};
const addonProgressPhases=['download','verify','install','complete'];
function renderAddonInstallOptions(addon,action){
 const container=$('#addon-install-options');
 container.replaceChildren();
 pendingAddonOptions={};
 const definitions=action==='install'&&Array.isArray(addon.install_options)?addon.install_options:[];
 container.hidden=!definitions.length;
 definitions.forEach(option=>{
  const label=document.createElement('label');
  const title=document.createElement('span');
  const select=document.createElement('select');
  title.textContent=option.label;
  select.dataset.installOption=option.id;
  select.setAttribute('aria-label',option.label);
  (option.choices||[]).forEach(choice=>{
   const item=document.createElement('option');
   item.value=choice.value;
   item.textContent=choice.label;
   select.appendChild(item);
  });
  select.value=option.default;
  pendingAddonOptions[option.id]=select.value;
  select.addEventListener('change',()=>{pendingAddonOptions[option.id]=select.value});
  label.append(title,select);
  container.appendChild(label);
 });
}
function confirmAddonAction(addon,action,message){
 addonProgressContext={id:addon.id,name:addon.name,action,restartRequired:Boolean(addon.restart_required)};
 const overlay=$('#addon-progress-overlay');
 overlay.hidden=false;
 overlay.dataset.running='false';
 overlay.dataset.state='confirm';
 overlay.dataset.action=action;
 $('#addon-progress-title').textContent=`CONFIRM ${action.toUpperCase()}`;
 $('#addon-progress-name').textContent=addon.name;
 renderAddonInstallOptions(addon,action);
 $('#addon-progress-status').textContent=message;
 $('#addon-progress-close').textContent='CANCEL';
 $('#addon-progress-close').hidden=false;
 $('#addon-progress-restart').textContent=action.toUpperCase();
 $('#addon-progress-restart').hidden=false;
 return new Promise(resolve=>{addonConfirmResolve=resolve});
}
function showAddonProgress(addon,action){
 addonProgressContext={id:addon.id,name:addon.name,action,restartRequired:Boolean(addon.restart_required)};
 const overlay=$('#addon-progress-overlay');
 overlay.hidden=false;
 overlay.dataset.running='true';
 overlay.dataset.state='running';
 overlay.dataset.action=action;
 $('#addon-progress-eyebrow').textContent=addon.id==='stellar-archive'?'STELLAR ARCHIVE SOFTWARE MAINTENANCE':'MATELV-X ADD-ON MAINTENANCE';
 $('#addon-progress-title').textContent=`${action.toUpperCase()} IN PROGRESS`;
 $('#addon-progress-name').textContent=addon.name;
 $('#addon-install-options').hidden=true;
 $('#addon-progress-status').textContent='Preparing secure operation…';
 $('#addon-progress-bar').value=5;
 $('#addon-progress-bar').textContent='5%';
 $('#addon-progress-close').hidden=true;
 $('#addon-progress-restart').textContent='RESTART SERVICE';
 $('#addon-progress-restart').hidden=true;
 const labels=action==='uninstall'?['GITHUB CHECK','VERIFY','REMOVE','COMPLETE']:(action==='update'?['DOWNLOAD','VERIFY','UPDATE','COMPLETE']:['DOWNLOAD','VERIFY','INSTALL','COMPLETE']);
 document.querySelectorAll('.addon-progress-steps li').forEach((item,index)=>{item.textContent=labels[index]});
 updateAddonProgressSteps('prepare');
}
function updateAddonProgressSteps(phase){
 const activeIndex=addonProgressPhases.indexOf(phase==='prepare'?'download':phase);
 document.querySelectorAll('.addon-progress-steps li').forEach(item=>{
  const index=addonProgressPhases.indexOf(item.dataset.phase);
  item.classList.toggle('active',index===activeIndex);
  item.classList.toggle('done',activeIndex>=0&&index<activeIndex);
 });
}
function updateAddonProgress(task){
 if(!addonProgressContext)return;
 const overlay=$('#addon-progress-overlay');
 const phase=task.phase||(task.state==='complete'?'complete':task.state==='failed'?'failed':'prepare');
 const progress=Number.isFinite(Number(task.progress))?Math.max(5,Math.min(100,Number(task.progress))):5;
 overlay.dataset.running=String(task.state==='running');
 overlay.dataset.state=task.state||'running';
 $('#addon-progress-bar').value=progress;
 $('#addon-progress-bar').textContent=`${progress}%`;
 $('#addon-progress-status').textContent=task.message||'Operation in progress…';
 updateAddonProgressSteps(phase);
 if(task.state==='complete'){
  $('#addon-progress-title').textContent=`${addonProgressContext.action.toUpperCase()} COMPLETE`;
  $('#addon-progress-close').textContent=addonProgressContext.restartRequired?'LATER':'CLOSE';
  $('#addon-progress-close').hidden=false;
  $('#addon-progress-restart').hidden=!addonProgressContext.restartRequired;
 }else if(task.state==='failed'){
  $('#addon-progress-title').textContent=`${addonProgressContext.action.toUpperCase()} FAILED`;
  $('#addon-progress-close').textContent='CLOSE';
  $('#addon-progress-close').hidden=false;
  $('#addon-progress-restart').hidden=true;
 }
}
function failAddonProgress(message){
 updateAddonProgress({state:'failed',phase:'failed',progress:100,message});
}
async function pollAddonMaintenance(addonId){
 for(let attempt=0;attempt<300;attempt++){
  await new Promise(resolve=>window.setTimeout(resolve,1000));
  try{
   const payload=await maintenanceRequest('/stargate/get/stellar_archive_addons');
   automaticAddonPayload=payload;
   addonsLastCheckedAt=Date.now();
   renderAddons(payload.addons||[],payload.available||[]);
   const addon=[...(payload.addons||[]),...(payload.available||[])].find(item=>item.id===addonId);
   if(!addon){failAddonProgress('The add-on status is no longer available.');return}
   updateAddonProgress(addon.task||{});
   if(['complete','failed'].includes(addon.task?.state)){
    if(addon.task?.state==='complete'){
     await refreshIntegrationNavigation();
     await checkUpdatesAutomatically({force:true});
    }
    return;
   }
  }catch(error){$('#addon-manager-status').textContent=`Add-on status unavailable: ${error.message}`;failAddonProgress(`Status unavailable: ${error.message}`);return}
 }
 $('#addon-manager-status').textContent='The add-on operation is still running. Refresh in a moment.';
 failAddonProgress('The operation did not report completion. Check the installed add-on list before trying again.');
}
async function waitForAddonMaintenance(addonId,onProgress){
 for(let attempt=0;attempt<300;attempt++){
  await new Promise(resolve=>window.setTimeout(resolve,1000));
  const payload=await maintenanceRequest('/stargate/get/stellar_archive_addons');
  automaticAddonPayload=payload;
  addonsLastCheckedAt=Date.now();
  renderAddons(payload.addons||[],payload.available||[]);
  const addon=[...(payload.addons||[]),...(payload.available||[])].find(item=>item.id===addonId);
  if(!addon)throw new Error('add-on status is no longer available');
  if(onProgress)onProgress(addon.task||{});
  if(addon.task?.state==='failed')throw new Error(addon.task.message||`${addon.name} update failed`);
  if(addon.task?.state==='complete')return addon;
 }
 throw new Error('the add-on operation did not report completion');
}
async function updateAllAddons(){
 automaticAddonPayload=null;
 await loadInstalledAddons();
 const updates=installedAddons.filter(addon=>addon.update_available===true&&addon.can_update&&!addon.check_error);
 if(!updates.length){$('#addon-manager-status').textContent='All known add-on revisions are current.';return}
 const bulk={id:'update-all',name:`${updates.length} ADD-ONS`,restart_required:updates.some(addon=>addon.restart_required)};
 const names=updates.map(addon=>addon.name).join(' · ');
 if(!await confirmAddonAction(bulk,'update',`Update all ${updates.length} add-ons in sequence? ${names}`))return;
 showAddonProgress(bulk,'update');
 automaticAddonPayload=null;
 try{
  for(let index=0;index<updates.length;index++){
   const addon=updates[index];
   $('#addon-progress-name').textContent=`${index+1} / ${updates.length} · ${addon.name}`;
   $('#addon-progress-status').textContent=`Starting ${addon.name}…`;
   await maintenanceRequest('/stargate/do/stellar_archive_addon_update',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:addon.id})});
   await waitForAddonMaintenance(addon.id,task=>{
    const itemProgress=Number.isFinite(Number(task.progress))?Number(task.progress):5;
    const totalProgress=Math.min(99,Math.max(5,((index+(itemProgress/100))/updates.length)*100));
    $('#addon-progress-bar').value=totalProgress;
    $('#addon-progress-bar').textContent=`${Math.round(totalProgress)}%`;
    $('#addon-progress-status').textContent=`${index+1} / ${updates.length} · ${addon.name} · ${task.message||'Updating…'}`;
    updateAddonProgressSteps(task.phase||'prepare');
   });
  }
  await refreshIntegrationNavigation();
  await checkUpdatesAutomatically({force:true});
  addonProgressContext={id:'update-all',name:`${updates.length} add-ons`,action:'update',restartRequired:bulk.restart_required};
  updateAddonProgress({state:'complete',phase:'complete',progress:100,message:`Updated: ${names}`});
 }catch(error){
  $('#addon-manager-status').textContent=`Update all stopped: ${error.message}`;
  failAddonProgress(`Update all stopped: ${error.message}`);
 }
}
$('#addon-progress-close').addEventListener('click',()=>{
 $('#addon-progress-overlay').hidden=true;
 addonProgressContext=null;
 if(addonConfirmResolve){const resolve=addonConfirmResolve;addonConfirmResolve=null;resolve(false);return}
 loadInstalledAddons();
});
$('#addon-progress-restart').addEventListener('click',async()=>{
 if(addonConfirmResolve){
  const resolve=addonConfirmResolve;
  addonConfirmResolve=null;
  $('#addon-progress-restart').hidden=true;
  resolve(true);
  return;
 }
 if(!addonProgressContext)return;
 const overlay=$('#addon-progress-overlay');
 if(overlay.dataset.state!=='confirm-restart'){
  overlay.dataset.state='confirm-restart';
  $('#addon-progress-title').textContent='CONFIRM RESTART';
  $('#addon-progress-status').textContent=`Restart the Stargate service for ${addonProgressContext.name} now?`;
  $('#addon-progress-close').textContent='CANCEL';
  $('#addon-progress-restart').textContent='RESTART NOW';
  return;
 }
 $('#addon-progress-close').hidden=true;
 $('#addon-progress-restart').hidden=true;
 overlay.dataset.running='true';
 overlay.dataset.state='restarting';
 $('#addon-progress-title').textContent='RESTARTING SERVICE';
 $('#addon-progress-status').textContent='Sending a target-specific restart request…';
 try{
  try{
   await maintenanceRequest('/stargate/do/stellar_archive_restart',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
  }catch(error){
   if(!isExpectedSystemDisconnect(error))throw error;
  }
  $('#addon-progress-status').textContent='Restart requested. Waiting for the Stargate service…';
  await new Promise(resolve=>window.setTimeout(resolve,1500));
  let online=false;
  for(let attempt=0;attempt<60;attempt++){
   try{await maintenanceRequest('/stargate/get/stellar_archive_update');online=true;break}catch(error){await new Promise(resolve=>window.setTimeout(resolve,1000))}
  }
  if(!online)throw new Error('the service did not return within 60 seconds');
  if(addonProgressContext.id==='stellar-archive'&&addonProgressContext.action==='update'){
   $('#addon-progress-title').textContent='SERVICE ONLINE';
   $('#addon-progress-status').textContent='Update installed. Loading the new Stellar Archive files…';
   window.setTimeout(()=>reloadArchiveWithFreshAssets('software-update'),350);
   return;
  }
  $('#addon-progress-overlay').dataset.running='false';
  $('#addon-progress-title').textContent='SERVICE ONLINE';
  $('#addon-progress-status').textContent='The correct Stargate service restarted successfully.';
  $('#addon-progress-close').textContent='CLOSE';
  $('#addon-progress-close').hidden=false;
 }catch(error){failAddonProgress(`Restart failed: ${error.message}`)}
});
$('#refresh-addons').addEventListener('click',()=>{automaticAddonPayload=null;loadInstalledAddons()});
$('#update-all-addons').addEventListener('click',updateAllAddons);
async function handleAddonAction(event){
 const button=event.target.closest('button[data-addon-action]');
 if(!button)return;
 const row=button.closest('[data-addon-id]');
 const addonId=row?.dataset.addonId;
 const action=button.dataset.addonAction;
 let addon=[...installedAddons,...availableAddons].find(item=>item.id===addonId);
 if(!addon)return;
 if(action==='info'){
  // Record the user's explicit INFO action before leaving the browser. Mobile
  // systems often hand the URL to the GitHub app and return null from
  // window.open(), even though the information opened successfully.
  rememberReviewedAddon(addon.id);
  renderAddons(installedAddons,availableAddons);
  $('#addon-manager-status').textContent=`${addon.name} information opened. INSTALL is now available.`;
  const opened=window.open(addon.repository_url,'_blank');
  if(opened!==null){try{opened.opener=null}catch(error){}}
  return;
 }
 if(action==='update'){
  await loadInstalledAddons();
  addon=installedAddons.find(item=>item.id===addonId);
  if(!addon)return;
  if(addon.check_error){$('#addon-manager-status').textContent=`${addon.name}: ${addon.check_error}`;return}
  if(addon.update_available===false){$('#addon-manager-status').textContent=`${addon.name} is up to date.`;return}
  const question=addon.update_available===true
   ?`Update ${addon.name} from ${addon.current_revision||'unknown'} to ${addon.latest_revision||'latest'}?`
   :`The installed ${addon.name} revision is unknown. Install the latest GitHub revision ${addon.latest_revision||''}?`;
  if(!await confirmAddonAction(addon,'update',question))return;
 }else if(action==='install'){
  if(!reviewedAddonRepositories.has(addon.id)){ $('#addon-manager-status').textContent='Open the information link before installation.';return }
  if(!addon.can_install){
   const reason=addon.missing_dependencies?.length
    ?`Install required add-on(s) first: ${(addon.missing_dependency_names||addon.missing_dependencies).join(', ')}.`
    :'Installation is blocked until a safe uninstall procedure is verified.';
   $('#addon-manager-status').textContent=`${addon.name}: ${reason}`;
   return;
  }
  if(!await confirmAddonAction(addon,'install',`Install ${addon.name} from its verified matelv-x repository? A Stargate software restart may be required afterward.`))return;
 }else if(!await confirmAddonAction(addon,'uninstall','Check GitHub for the newest surgical uninstaller, then remove only this add-on?'))return;
 button.disabled=true;
 automaticAddonPayload=null;
 $('#addon-manager-status').textContent=`Starting ${action} for ${addon.name}…`;
 showAddonProgress(addon,action);
 try{
  const requestPayload={id:addonId};
  if(action==='install'&&Object.keys(pendingAddonOptions).length)requestPayload.options={...pendingAddonOptions};
  const payload=await maintenanceRequest(`/stargate/do/stellar_archive_addon_${action}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(requestPayload)});
  $('#addon-manager-status').textContent=payload.message||`${action} started.`;
  updateAddonProgress(payload.task||{state:'running',phase:'prepare',progress:5,message:payload.message});
  pollAddonMaintenance(addonId);
 }catch(error){$('#addon-manager-status').textContent=`${addon.name}: ${error.message}`;button.disabled=false;failAddonProgress(error.message)}
}
$('#addon-list').addEventListener('click',handleAddonAction);
$('#available-addon-list').addEventListener('click',handleAddonAction);
async function pollMaintenance(){
 let consecutiveFailures=0;
 for(let attempt=0;attempt<180;attempt++){
  await new Promise(resolve=>window.setTimeout(resolve,2000));
  try{
   const payload=await maintenanceRequest('/stargate/get/stellar_archive_update');
   consecutiveFailures=0;
   const task=payload.task||{};
   if(task.message)$('#maintenance-status').textContent=task.message;
   updateAddonProgress(task);
   if(task.state==='complete'||task.state==='failed'){
    setMaintenanceBusy(false,task.message);
    if(task.state==='complete'){
     automaticUpdateSummary=null;
     updateAboutUpdateIndicator();
     $('#update-notice').hidden=true;
     syncPendingNoticePosition();
    }
    return;
   }
  }catch(error){
   consecutiveFailures+=1;
   if(consecutiveFailures<10){
    $('#maintenance-status').textContent=`Status temporarily unavailable; retrying (${consecutiveFailures}/9)…`;
    $('#addon-progress-status').textContent='Local status temporarily unavailable; retrying without stopping the update…';
    continue;
   }
   setMaintenanceBusy(false,`Maintenance status unavailable: ${error.message}`);
   failAddonProgress(`Status unavailable after repeated retries: ${error.message}`);
   return;
  }
 }
 setMaintenanceBusy(false,'Maintenance is still running. Check again in a moment.');
 failAddonProgress('The update did not report completion. Check the installed version before trying again.');
}
$('#check-archive-update').addEventListener('click',async()=>{
 setMaintenanceBusy(true,'Checking the GitHub release…');
 try{
  const status=await maintenanceRequest('/stargate/get/stellar_archive_update');
  applyAutomaticUpdateSummaryToMaintenance(status.update_available?{
   archiveLatest:status.latest_version,archiveNotes:status.update_notes,archiveChangesUrl:status.release_url
  }:null);
  if(!status.update_available){setMaintenanceBusy(false,`Stellar Archive ${status.current_version} is up to date.`);return}
  confirmSystemAction({
   title:'UPDATE STELLAR ARCHIVE',
   question:`Update Stellar Archive ${status.current_version} to ${status.latest_version}?`,
   label:'UPDATE'
  },async()=>{
   try{
    const archiveUpdate={id:'stellar-archive',name:`STELLAR ARCHIVE ${status.current_version} → ${status.latest_version}`,restart_required:true};
    showAddonProgress(archiveUpdate,'update');
    const result=await maintenanceRequest('/stargate/do/stellar_archive_update',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
    setMaintenanceBusy(true,result.message||'Update started…');
    updateAddonProgress(result.task||{state:'running',phase:'download',progress:5,message:result.message||'Update started…'});
    pollMaintenance();
   }catch(error){setMaintenanceBusy(false,`Update failed: ${error.message}`);failAddonProgress(error.message)}
  },()=>setMaintenanceBusy(false,'Update cancelled.'));
 }catch(error){setMaintenanceBusy(false,`Update check failed: ${error.message}`);failAddonProgress(error.message)}
});
$('#update-archive-local').addEventListener('click',()=>{
 confirmSystemAction({
  title:'UPDATE FROM LOCAL ZIP',
  question:'Use the official ZIP and its matching .sha256 staged by an administrator in /var/lib/stellar-archive/local-releases?',
  label:'UPDATE'
 },async()=>{
  setMaintenanceBusy(true,'Checking the local package…');
  showAddonProgress({id:'stellar-archive',name:'STELLAR ARCHIVE · LOCAL ZIP',restart_required:true},'update');
  try{
   const result=await maintenanceRequest('/stargate/do/stellar_archive_update_local',{
    method:'POST',headers:{'Content-Type':'application/json'},body:'{}'
   });
   updateAddonProgress(result.task);
   if(result.task?.state==='running') pollMaintenance();
   else { setMaintenanceBusy(false,result.message); $('#addon-progress-overlay').hidden=true; addonProgressContext=null; }
  }catch(error){setMaintenanceBusy(false,error.message);failAddonProgress(error.message)}
 });
});
$('#uninstall-archive').addEventListener('click',()=>{
 confirmSystemAction({
  title:'UNINSTALL STELLAR ARCHIVE',
  question:'Uninstall Stellar Archive and restore the files captured before installation?',
  label:'UNINSTALL'
 },async()=>{
  setMaintenanceBusy(true,'Starting uninstall…');
  try{
   const result=await maintenanceRequest('/stargate/do/stellar_archive_uninstall',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
   setMaintenanceBusy(true,result.message||'Uninstall started…');
   pollMaintenance();
  }catch(error){setMaintenanceBusy(false,`Uninstall failed: ${error.message}`)}
 });
});
$('#close-dialog').addEventListener('click',()=>$('#details').close());
$('#details').addEventListener('click',event=>{if(event.target===$('#details')){const r=event.target.getBoundingClientRect();if(event.clientX<r.left||event.clientX>r.right||event.clientY<r.top||event.clientY>r.bottom)event.target.close()}});
$('#pending-destinations-open').addEventListener('click',()=>$('#pending-destinations-dialog').showModal());
$('#close-pending-destinations').addEventListener('click',()=>$('#pending-destinations-dialog').close());
$('#pending-destinations-dialog').addEventListener('click',event=>{if(event.target===$('#pending-destinations-dialog')){const r=event.target.getBoundingClientRect();if(event.clientX<r.left||event.clientX>r.right||event.clientY<r.top||event.clientY>r.bottom)event.target.close()}});
$('#download-pending-destinations').addEventListener('click',()=>{
 const blob=new Blob([`${JSON.stringify(pendingDestinationsExport(),null,2)}\n`],{type:'application/json'});
 const url=URL.createObjectURL(blob);
 const link=document.createElement('a');
 link.href=url;
 link.download=`stellar-archive-pending-${new Date().toISOString().slice(0,10)}.json`;
 link.click();
 window.setTimeout(()=>URL.revokeObjectURL(url),1000);
});
async function refreshGateStatuses(){
 const controller=new AbortController();
 const timeout=window.setTimeout(()=>controller.abort(),5000);
 try{
  const request={cache:'no-store',credentials:'same-origin',signal:controller.signal};
  const [bookResponse,statusResponse]=await Promise.all([
   fetch('/stargate/get/address_book?type=all',request),
   fetch('/stargate/get/dialing_status',request)
  ]);
  if(!bookResponse.ok||!statusResponse.ok)throw new Error(`HTTP ${bookResponse.status}/${statusResponse.status}`);
  const [payload,dialingStatus]=await Promise.all([bookResponse.json(),statusResponse.json()]);
  updateInstalledGateName(dialingStatus.gate_name);
  const entries=Object.values(payload.address_book||{});
  renderPendingDestinations(entries);
  const directoryFresh=payload.status_freshness?.stale===false;
  const localAddress=Array.isArray(dialingStatus.local_address)?addressKey(dialingStatus.local_address):'';
  if(!localDefaultResolved&&!userSelectedDestination&&localAddress){
   const localName=normalizedDestinationName(dialingStatus.gate_name);
   const addressMatches=worlds.filter(world=>addressKey(world.storedAddress)===localAddress);
   const localWorld=addressMatches.find(world=>normalizedDestinationName(world.name)===localName)
    ||worlds.find(world=>normalizedDestinationName(world.name)===localName)
    ||addressMatches[0];
   localDefaultResolved=true;
   if(localWorld){selected=localWorld;renderSelection()}
  }
  const v3=dialingStatus.platform==='sg1_v3'||payload.platform==='sg1_v3';
  const counts={online:v3||!directoryFresh?'—':0,offline:v3||!directoryFresh?'—':0,standard:0,lan:0};
  for(const entry of entries){
   if(!Array.isArray(entry.gate_address))continue;
   if(entry.type==='standard'){counts.standard++;continue}
   if(entry.type==='lan'){counts.lan++;continue}
   if(entry.type!=='fan'||v3)continue;
   const online=gateOnline(entry,localAddress,directoryFresh);
   if(typeof online==='boolean')counts[online?'online':'offline']++;
  }
  const statusEntries=v3?entries.filter(entry=>Array.isArray(entry.gate_address)&&addressKey(entry.gate_address)===localAddress):entries.filter(entry=>Array.isArray(entry.gate_address));
  const next=new Map(statusEntries.map(entry=>{
   const address=addressKey(entry.gate_address);
   return [address,gateOnline(entry,localAddress,directoryFresh)];
  }));
  const nextLanAddresses=new Set(entries.filter(entry=>entry.type==='lan'&&Array.isArray(entry.gate_address)).map(entry=>addressKey(entry.gate_address)));
  if(!next.size)throw new Error('empty address book');
  const signature=[...next].sort(([a],[b])=>a.localeCompare(b)).map(([address,online])=>`${address}:${online===true?1:online===false?0:'?'}`).join('|')+`|lan:${[...nextLanAddresses].sort().join(',')}`;
  liveGateStatuses=next;
  liveLanAddresses=nextLanAddresses;
  liveStatusState=directoryFresh?'ready':'stale';
  renderGateSummary(counts);
  renderCategoryCounts();
  if(signature!==liveStatusSignature){
   liveStatusSignature=signature;
   if(['online','offline','lan'].includes($('#category').value))render();
   else updateRenderedGateStatuses();
  }
 }catch(error){
  if(liveStatusState!=='error'){
   liveGateStatuses=new Map();liveLanAddresses=new Set();liveStatusState='error';liveStatusSignature='';
   renderGateSummary(null);renderCategoryCounts();
   if(['online','offline','lan'].includes($('#category').value))render();
   else updateRenderedGateStatuses();
  }
 }finally{window.clearTimeout(timeout)}
}
async function refreshCatalogueRevision(){
 try{
  const response=await fetch('/stargate/get/stellar_archive_catalogue',{cache:'no-store',credentials:'same-origin'});
  if(!response.ok)return;
  const payload=await response.json();
  const revision=payload?.catalogue?.revision;
  if(payload?.success&&revision&&revision!==loadedCatalogueRevision)reloadArchiveWithFreshAssets('catalogue-update');
 }catch(error){}
}
configureIntegration();
refreshIntegrationNavigation().catch(()=>{});
fitArchiveToWindow();
window.addEventListener('resize',fitArchiveToWindow,{passive:true});
window.visualViewport?.addEventListener('resize',fitArchiveToWindow,{passive:true});
renderCategoryCounts();
render();
refreshGateStatuses();
window.setInterval(refreshGateStatuses,15000);
window.setTimeout(refreshCatalogueRevision,5000);
window.setInterval(refreshCatalogueRevision,5*60*1000);
window.setTimeout(()=>checkUpdatesAutomatically(),1200);
window.setInterval(()=>checkUpdatesAutomatically({force:true}),automaticUpdateInterval);
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&!cachedAutomaticUpdateSummary())checkUpdatesAutomatically({force:true})});
