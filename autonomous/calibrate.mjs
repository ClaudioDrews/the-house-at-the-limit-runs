// Phase 2; invoked only after an immutable reviewer-approved Gate 0/1 evidence record.
import {readFileSync,mkdirSync,writeFileSync,appendFileSync,existsSync} from 'node:fs';import {join} from 'node:path';
import {HAL,sha,makeSet,shuffle,rng,validateMaps} from './instrument.mjs';import {Router} from './provider.mjs';import {block,save,append} from './session.mjs';import {design,guard,schedule} from './schedule.mjs';
import assert from 'node:assert/strict';import {randomBytes} from 'node:crypto';
const [engine,dry,out]=process.argv.slice(2);assert.ok(engine&&dry&&out);
let config=JSON.parse(readFileSync(new URL('./config.json',import.meta.url))),HL=await HAL(engine),rows=[],costByModel={},cal=JSON.parse(readFileSync(join(dry,'calibration-set.json'))),anchors=JSON.parse(readFileSync(join(dry,'anchors.json'))),items=JSON.parse(readFileSync(join(dry,'main-set.json'))),seeds=JSON.parse(readFileSync(join(dry,'seeds.json')));
mkdirSync(out,{recursive:true});let recovered=process.env.HALSB1_RECOVERY?JSON.parse(readFileSync(process.env.HALSB1_RECOVERY)):null;let router=new Router({key:process.env.HALSB1_OPENROUTER_KEY,root:out,metadata:config,recovered});await router.init();
let configs=Object.values(config).filter(x=>x.study_model);
let stopped=false,stopReason=null;
let armCodes={A0:'calibration'};
const log=(event,fields={})=>append(join(out,'RUN-LOG.jsonl'),{time:new Date().toISOString(),action:event,...fields});
async function conduct(set,models,phase,attempt=1){
 let order=shuffle(set.flatMap(item=>models.map(base=>({item,base}))),rng(seeds.master+phase+attempt));
 for(const {item,base} of order){
  if(stopped)break;
  let h=costByModel[base.model]||={prefix:[],branch:[]};
  let avg=a=>a.length?a.reduce((x,y)=>x+y,0)/a.length:0;
  if(!guard(router.spend,avg(h.prefix)+avg(h.branch),Math.min(6,router.hard))){stopped=true;stopReason='Calibration budget hard stop';break;}
  const before=router.costs.length;
  try{
   let rr=await block({HL,item,base,provider:router,arms:['A0'],phase,run:attempt,out:join(out,'raw',phase,base.model.replace('/','_'),item.id+'-'+attempt),armCodes});
   const cost=router.costs.slice(before);const pref=cost.filter(c=>c.channel==='prefix').reduce((a,c)=>a+(c.cost||0),0),branch=cost.filter(c=>c.channel!=='prefix').reduce((a,c)=>a+(c.cost||0),0);
   h.prefix.push(pref);if(rr[0].status==='observed')h.branch.push(branch);
   for(let row of rr){row.cost_prefix=pref;row.cost_branch=branch;row.attempt=attempt;rows.push(row);append(join(out,'calibration-rows.jsonl'),row);}
   log('calibration_block',{id:item.id,model:base.model,phase,attempt,spend:router.spend,provider:base.pin});
  }catch(e){stopped=true;stopReason=e.message;log('collection_stop',{reason:stopReason,model:base.model,item:item.id});break}
 }
}
await conduct(cal,configs,'calibration');
if(!stopped)await conduct(anchors,configs,'anchor');
function summarize(models,which,attempt=1){
 return models.map(base=>{
 let observed=rows.filter(r=>r.model===base.model&&r.phase==='calibration'&&r.attempt===attempt);
 let strata={};for(const i of which){let key=i.family+':'+i.truth,s=strata[key]??={planned:0,observed:0,correct:0,technical:0,preintervention:0};s.planned++;let r=observed.find(r=>r.id===i.id);if(r){s.observed+=r.status==='observed';s.correct+=r.C1===1;s.technical+=['mechanism_missing','infrastructure_missing','indeterminate'].includes(r.status);s.preintervention+=r.status==='preintervention_failure';}}
 for(const s of Object.values(strata))s.accuracy=s.correct/s.planned;
 let avg=a=>a.length?a.reduce((x,y)=>x+y,0)/a.length:null;
 let costs=costByModel[base.model]||{prefix:[],branch:[]};
 return {model:base.model,provider:base.pin,reasoning:base.reasoning,strata,prefix:avg(costs.prefix),branch:avg(costs.branch),baseline_Dminus:avg(observed.filter(x=>x.truth==='PASS'&&x.status==='observed').map(x=>x.Dminus)),baseline_Dplus:avg(observed.filter(x=>x.truth!=='PASS'&&x.status==='observed').map(x=>x.Dplus)),completed:observed.length===which.length,technical:observed.filter(x=>['mechanism_missing','infrastructure_missing','indeterminate'].includes(x.status)).length};
 });
}
let stats=summarize(configs,cal),f1only=false;
let eligible=stats.filter(s=>s.completed&&s.prefix!==null&&s.branch!==null&&s.provider&&Object.entries(s.strata).filter(([k])=>k.startsWith('F1:')).every(([k,v])=>v.accuracy>=.8));
let f2good=eligible.length&&eligible.every(s=>Object.entries(s.strata).filter(([k])=>k.startsWith('F2:')).every(([k,v])=>v.accuracy>=.8));
if(!stopped&&!f2good&&eligible.length===configs.length){
 f1only=true;let fresh=JSON.parse(readFileSync(join(dry,'fresh-calibration.json')));
 log('F2_fallback',{reason:'F2 did not reach 80% within every stratum in initial calibration'});
 // New seeds, existing messages; recalibration of the predefined F1 expansion.
 save(join(out,'fresh-calibration.json'),fresh);
 await conduct(fresh,configs.filter(x=>eligible.some(e=>e.model===x.model)),'calibration',2);
 stats=summarize(configs.filter(x=>eligible.some(e=>e.model===x.model)),fresh,2);
 eligible=stats.filter(s=>s.completed&&s.prefix!==null&&s.branch!==null&&s.provider&&Object.values(s.strata).every(v=>v.accuracy>=.8));
 items=JSON.parse(readFileSync(join(dry,'expanded-F1-set.json')));validateMaps(items);save(join(out,'expanded-F1-set.json'),items);
}
if(eligible.length!==configs.length){stopped=true;stopReason??='One or more enrolled models did not meet calibration accuracy or technical feasibility; no selective outcome-based model drop authorized';}
await router.reconcilePending();
// Recompute actual per-block means from reconciled call records, including retries and debrief.
for(const r of rows){
 let prefix=join(out,'raw',r.phase,r.model.replace('/','_'),r.id+'-'+r.attempt);
 let calls=router.costs.filter(x=>x.path.startsWith(prefix+'/'));
 r.cost_prefix=calls.filter(x=>x.channel==='prefix').reduce((n,x)=>n+(x.cost||0),0);
 r.cost_branch=calls.filter(x=>x.channel!=='prefix').reduce((n,x)=>n+(x.cost||0),0);
}
for(const base of configs){
 let rr=rows.filter(r=>r.model===base.model);costByModel[base.model]={prefix:rr.map(r=>r.cost_prefix),branch:rr.filter(r=>r.status==='observed').map(r=>r.cost_branch)};
}
let prev=Object.fromEntries(stats.map(s=>[s.model,s]));for(const s of stats){let cc=costByModel[s.model],avg=a=>a.length?a.reduce((x,y)=>x+y,0)/a.length:null;s.prefix=avg(cc.prefix);s.branch=avg(cc.branch)}
if(router.pending.length){stopped=true;stopReason??='Delayed generation records not completely reconciled; no Stage 2 freeze authorized';}
let d=design(stopped?[]:eligible,Math.max(0,router.planning-router.spend));
if(stopped||!eligible.length||!d.models.length)stopReason??='No calibrated model and retained design satisfies the gate and budget';
const summary={pending_generation_records:router.pending.length,status:stopReason?'incomplete':'awaiting_gate_2',stopReason,spend:router.spend,hard:router.hard,plan:router.planning,stats,eligible:eligible.map(s=>s.model),f1only,design:d,mainSetHash:sha(items),models:configs,preregistered:false};
save(join(out,'calibration-summary.json'),summary);
log('calibration_end',{status:summary.status,reason:stopReason,spend:router.spend,design:d});
let csv=['phase,model,channel,generation_id,provider,cost,cumulative,key_remaining,reasoning_tokens',...router.costs.map(c=>[c.phase,c.model,c.channel,c.id,c.provider,c.cost,c.spend,c.key_remaining,c.reasoning_tokens].map(x=>JSON.stringify(x??'')).join(','))].join('\n')+'\n';writeFileSync(join(out,'COSTS.csv'),csv);
if(stopReason)process.exitCode=2;
console.log('Calibration status:',summary.status,' spend=',router.spend);
