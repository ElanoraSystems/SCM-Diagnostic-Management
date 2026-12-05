const { chromium } = require('playwright'); const fs=require('fs');
const S='/tmp/claude-0/s/060677012201/scratchpad/qa2/'; const BASE='http://localhost:5173/';
const users={lee:'lead',ann:'assessor',rev:'reviewer',admin_m:'admin',client_view:'client',funder_view:'funder'};
const pw=['demo-pass-12345','demo-pass-2026'];
const vps={desktop:[1440,900],laptop:[1024,768],tablet:[768,1024],mobile:[390,844]};
const tabs=['questionnaire','workspace','dashboard','risk','actions','delivery','review','reports'];
const settings=['organisations','versions','indicators','structure','gates','questions','rules','legal','reference'];
const out=[]; 
(async()=>{
 const b=await chromium.launch();
 for(const [u,role] of Object.entries(users)){
  // login once, save state
  const ctx0=await b.newContext({viewport:{width:1440,height:900}}); const p0=await ctx0.newPage();
  let logged=false;
  for(const w of pw){ await p0.goto(BASE); await p0.waitForTimeout(500);
    await p0.fill('input >> nth=0',u); await p0.fill('input[type=password]',w); await p0.keyboard.press('Enter'); await p0.waitForTimeout(1200);
    if(await p0.locator('.sidebar, aside').count()){logged=true;break;} }
  if(!logged){out.push({u,fail:'login'});console.log('LOGIN FAIL',u);continue;}
  const state=await ctx0.storageState(); await ctx0.close();
  for(const [vn,[w,h]] of Object.entries(vps)){
   const ctx=await b.newContext({viewport:{width:w,height:h},storageState:state}); const p=await ctx.newPage();
   const cons=[],net=[]; 
   p.on('console',m=>{if(['error','warning'].includes(m.type())) cons.push(m.type()+': '+m.text().slice(0,160))});
   p.on('pageerror',e=>cons.push('pageerror: '+e.message.slice(0,160)));
   p.on('response',r=>{if(r.status()>=400&&r.url().includes('/api/')) net.push(r.status()+' '+r.request().method()+' '+r.url().replace(BASE,'').slice(0,90))});
   const routes=['#/','#/portfolio','#/nope']; 
   for(const eid of [2,1]) for(const t of tabs) routes.push(`#/e/${eid}/${t}`);
   for(const s of settings) routes.push(`#/settings/${s}`);
   for(const r of routes){
     cons.length=0; net.length=0;
     await p.goto(BASE+r); await p.waitForTimeout(vn==='desktop'?900:700);
     const m=await p.evaluate(()=>{const de=document.documentElement; const over=[...document.querySelectorAll('body *')].filter(e=>{const r=e.getBoundingClientRect(); return r.width>0 && r.right>window.innerWidth+1 && getComputedStyle(e).position!=='fixed' && !e.closest('.tablewrap,.table-wrap,.scroll,[data-scroll],table,.tabs,.stages,.sidebar,aside,.scrim')}).slice(0,3).map(e=>e.tagName+'.'+e.className.toString().slice(0,30)+' '+Math.round(e.getBoundingClientRect().right)); return {sw:de.scrollWidth,iw:window.innerWidth,over, h1:(document.querySelector('h1,h2')||{}).innerText, text:document.body.innerText.length, err:/Something went wrong|undefined|NaN|\[object/.test(document.body.innerText)}});
     const rec={u,role,vn,r,h:m.h1,hscroll:m.sw>m.iw+1,sw:m.sw,iw:m.iw,over:m.over,textlen:m.text,badtext:m.err,cons:[...cons],net:[...net]};
     out.push(rec);
     if((m.sw>m.iw+1||m.err||cons.length||net.length)) console.log(`${u}/${vn} ${r} hscroll=${m.sw>m.iw+1}(${m.sw}/${m.iw}) bad=${m.err} over=${m.over.join('|')} cons=${cons.length} net=${net.join(';')}`);
     if(['#/','#/e/2/dashboard','#/e/2/workspace','#/e/2/reports'].includes(r)&&(u==='lee'||u==='client_view'||u==='funder_view')) await p.screenshot({path:S+`shots/${u}_${vn}_${r.replace(/[#\/]+/g,'_')}.png`});
   }
   await ctx.close();
  }
 }
 fs.writeFileSync(S+'ui_sweep.json',JSON.stringify(out,null,1)); console.log('done',out.length); await b.close();
})();
