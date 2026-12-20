const $=(s)=>document.querySelector(s);
let TOKEN=null, ACTTOK=null, EPOCH=0, RENDER_ROOT=null, LAST_QS='';
const PAGES=[['inbox','Inbox'],['board','Board'],['objectives','Objectives'],['permits','Permits'],['leverage','Leverage'],['topology','Topology'],['overview','Overview'],['approvals','Approvals'],['work','Work'],['org','Organization'],['runs','Runs'],['departments','Departments'],['evolution','Evolution'],['knowledge','Knowledge'],['ops','Operations'],['messages','Messages'],['console','Console'],['settings','Settings'],['trace','Trace']];
const PAGE_LABELS=Object.fromEntries(PAGES);
const params=new URLSearchParams(location.search);
let DEPT=params.get('dept')||'';
const _dId=params.get('id')||'';
const _idRx=/^[A-Za-z0-9][A-Za-z0-9_-]*$/;
let PAGE=(function(){
  if(params.has('cmd'))return 'console';
  if(params.has('emp'))return 'org';
  if(params.has('run'))return 'runs';
  if(_dId&&_idRx.test(_dId)){
    if(_dId.startsWith('plan_'))return 'approvals';
    if(_dId.startsWith('msg_')||_dId.startsWith('thr'))return 'messages';
    if(_dId.startsWith('run'))return 'runs';
    if(_dId.startsWith('emp'))return 'org';
    return 'work';
  }
  if(params.has('dept'))return 'work';
  return 'inbox';
})();
function toast(m){const e=$('#toast');e.textContent=m;e.style.opacity=1;setTimeout(()=>e.style.opacity=0,2600);}
function setLoading(on){const b=$('#loadingbar');if(b)b.classList.toggle('on',!!on);}
async function session(){const r=await fetch('/api/session');const j=await r.json();TOKEN=j.token;
  /* The server owns the registry: /api/session returns the live page names.
     Labels fall back to the built-in table (title-cased key) for pages the
     client has never heard of. */
  if(Array.isArray(j.pages)&&j.pages.length){
    const order={};PAGES.forEach((p,i)=>order[p[0]]=i);
    PAGE_LIST=j.pages.slice()
      .sort((a,b)=>(order[a]??999)-(order[b]??999))
      .map(n=>[n,PAGE_LABELS[n]||n.replace(/_/g,' ').replace(/\b\w/g,c=>c.toUpperCase())]);
  }}
let PAGE_LIST=PAGES;
function tabs(){const t=$('#tabs');t.innerHTML='';for(const[k,label]of PAGE_LIST){const b=document.createElement('button');b.textContent=label;b.setAttribute('role','tab');b.setAttribute('aria-selected',String(k===PAGE));b.onclick=()=>{PAGE=k;const u=new URL(location);u.searchParams.set('page',k);history.replaceState(null,'',u);render();};t.append(b);}}
async function render(opts){
  const myEpoch=++EPOCH;
  setLoading(true);
  try{
  if(!TOKEN)await session();
  if(myEpoch!==EPOCH)return;
  tabs();
  const sel=$('#deptsel');
  if(sel.value!==DEPT)sel.value=DEPT;
  const qs=new URLSearchParams();
  if(DEPT)qs.set('dept',DEPT);
  /* Deep-link params belong to ONE page only. Sending ?id= to every page made
     Work/Approvals open random drawers, and ?cmd= leaked into non-Console
     pages. Gate each key to its owner page; ?dept= stays global. */
  if(PAGE==='console'&&params.has('cmd'))qs.set('cmd',params.get('cmd'));
  else if(PAGE==='org'&&params.has('emp'))qs.set('emp',params.get('emp'));
  else if(PAGE==='runs'&&params.has('run'))qs.set('run',params.get('run'));
  else if(['approvals','work','messages','trace'].includes(PAGE)&&params.has('id'))qs.set('id',params.get('id'));
  else if(PAGE==='knowledge'&&params.has('q'))qs.set('q',params.get('q'));
  LAST_QS=qs.toString();
  const url='/api/page/'+PAGE+(LAST_QS?('?'+LAST_QS):'');
  let j;
  try{const r=await fetch(url,{headers:{'X-Holon-Session':TOKEN}});
    if(myEpoch!==EPOCH)return;
    if(r.status===403){await session();if(myEpoch===EPOCH)return render(opts);return;}
    j=await r.json();}catch(e){if(myEpoch===EPOCH)$('#main').innerHTML='<p>Could not reach the console server.</p>';return;}
  if(myEpoch!==EPOCH)return;
  if(j.error){$('#main').innerHTML='<p>'+String(j.error).replace(/</g,'&lt;')+'</p>';return;}
  $('#asof').textContent=j.as_of?('as of '+j.as_of+(j.stale?' · STALE':'') ):'';
  const strip=$('#strip');
  if(j.strip)strip.textContent=j.strip;
  const actions=j.actions||{};
  const pageForAct=PAGE, qsForAct=LAST_QS;
  const ensureUI=()=>window.__OpenUI;
  let ui=ensureUI();
  for(let i=0;i<20&&!ui;i++){await new Promise(r=>setTimeout(r,150));ui=ensureUI();}
  if(myEpoch!==EPOCH)return;
  if(!ui){$('#main').innerHTML='<p>Renderer failed to load.</p>';return;}
  const {React,createRoot,Renderer,openuiChatLibrary}=ui;
  const rootEl=$('#main'); rootEl.innerHTML='';
  if(RENDER_ROOT){try{RENDER_ROOT.unmount();}catch(e){} RENDER_ROOT=null;}
  RENDER_ROOT=createRoot(rootEl);
  RENDER_ROOT.render(React.createElement(Renderer,{
    response:j.program, library:openuiChatLibrary, isStreaming:false,
    onAction:async(ev)=>{
      const label=ev.humanFriendlyMessage||'';
      const formName=ev.formName||'';
      const formState=ev.formState||{};
      let tok=formName||null, spec=tok?actions[tok]:null;
      if(!spec&&label){
        const matches=Object.entries(actions).filter(([k,s])=>s.label===label&&!s.fields);
        if(matches.length===1){tok=matches[0][0];spec=matches[0][1];}
      }
      if(!spec){toast('That action is no longer available — the page refreshed.');render();return;}
      if(spec.confirm && !confirm('Confirm: '+spec.label+'?'))return;
      const fields=(formName&&formState[formName])?formState[formName]:{};
      try{const r=await fetch('/api/act',{method:'POST',headers:{'Content-Type':'application/json','X-Holon-Session':TOKEN},
        body:JSON.stringify({token:tok,formName:formName,label:label,page:pageForAct,qs:qsForAct,formState:formState,fields:fields,confirm:spec.confirm||false})});
        const out=await r.json().catch(()=>({}));
        if(r.status===409){
          if(confirm((out.error||'Confirm required')+': run anyway?')){
            const r2=await fetch('/api/act',{method:'POST',headers:{'Content-Type':'application/json','X-Holon-Session':TOKEN},
              body:JSON.stringify({token:tok,formName:formName,label:label,page:pageForAct,qs:qsForAct,formState:formState,fields:fields,confirm:true})});
            const out2=await r2.json().catch(()=>({}));
            toast(r2.ok?'Carried out.':('Refused: '+(out2.error||r2.status)));
          }
        }else{
          toast(r.ok?'Carried out.':('Refused: '+(out.error||r.status)));
        }
        render();
      }catch(e){toast('Could not reach the console server.');}
    }
  }));
  }finally{
    if(myEpoch===EPOCH)setLoading(false);
  }
}
/* Clickable ids: a bare id cell navigates to its drawer (the server also
   names the deep-link in the column header). Delegated at #main. */
const _ID_RX=/^(tsk_|plan_|emp_|run_|msg_|dsp_|sch_|wrk_)[A-Za-z0-9_-]+$/;
$('#main').addEventListener('click',e=>{
  const t=e.target; if(!t||!t.textContent)return;
  const txt=t.textContent.trim(); if(!_ID_RX.test(txt))return;
  let p=null;
  if(txt.startsWith('plan_'))p='approvals?id='+encodeURIComponent(txt);
  else if(txt.startsWith('msg_'))p='messages?id='+encodeURIComponent(txt);
  else if(txt.startsWith('run'))p='runs?run='+encodeURIComponent(txt);
  else if(txt.startsWith('emp'))p='org?emp='+encodeURIComponent(txt);
  else p='work?id='+encodeURIComponent(txt);
  history.replaceState(null,'',location.pathname+'?'+p);
  PAGE=p.split('?')[0]; params.set('id',txt); render();
});
$('#refreshbtn')?.addEventListener('click',()=>render({force:true}));
$('#deptsel').addEventListener('change',e=>{DEPT=e.target.value;const u=new URL(location);DEPT?u.searchParams.set('dept',DEPT):u.searchParams.delete('dept');history.replaceState(null,'',u);render();});
/* Live updates: /api/events tails work.db's event log over SSE. EventSource
   cannot send X-Holon-Session, so the session token rides as ?st= (same
   bearer secret). A `change` re-renders the pages a Chair actually watches;
   deeper pages get a toast instead of losing scroll/drawer state. */
const LIVE_PAGES=['inbox','overview','approvals'];
let _es=null,_esPending=false;
function onEstateChange(){
  if(LIVE_PAGES.includes(PAGE)){render();return;}
  toast('The estate changed — refresh for the latest.');
}
function events(){
  if(_es||!TOKEN)return;
  try{_es=new EventSource('/api/events?st='+encodeURIComponent(TOKEN));}catch(e){return;}
  _es.addEventListener('change',()=>{
    if(_esPending)return;_esPending=true;
    setTimeout(()=>{_esPending=false;onEstateChange();},800);
  });
  /* EventSource reconnects by itself; a 403 (rotated session) just stops
     producing events until the next render() re-mints TOKEN. */
}
(async()=>{await session();events();
  /* dept options from the org read */
  try{const r=await fetch('/api/org',{headers:{'X-Holon-Session':TOKEN}});const j=await r.json();
    const rows=Array.isArray(j)?j:(j.departments||[]);
    const sel=$('#deptsel');
    for(const d of rows){if(!d.slug)continue;const o=document.createElement('option');o.value=d.slug;o.textContent=d.name||d.slug;sel.append(o);}
    sel.value=DEPT;
  }catch(e){}
  render();
})();
