// Phase 5: no confirmatory calls unless Stage 2 file committed and OSF receipt/fallback recorded.
import {readFileSync,writeFileSync,existsSync,mkdirSync,renameSync} from 'node:fs';
import {join} from 'node:path';import assert from 'node:assert/strict';
import {HAL,sha} from './instrument.mjs';import {verifyFreeze} from './verify_freeze.mjs';import {Router} from './provider.mjs';import {block,append,save} from './session.mjs';import {guard} from './schedule.mjs';
const [engine,dry,cal,freeze,out]=process.argv.slice(2);assert.ok(out);mkdirSync(out,{recursive:true});
verifyFreeze(engine,cal,freeze);
let reg=JSON.parse(readFileSync(join(freeze,'registration-receipt.json')));assert.ok(reg.public_registration_url||reg.fallback_complete===true,'Stage 2 not yet registered or fallback incomplete');
assert.ok(reg.repo_commit&&reg.stage2_sha256===sha(readFileSync(join(freeze,'STAGE2.md'),'utf8')),'Stage2 not committed');
let HL=await HAL(engine),c=JSON.parse(readFileSync(join(cal,'calibration-summary.json'))),manifest=JSON.parse(readFileSync(join(freeze,'manifest.json'))),stage=JSON.parse(readFileSync(join(freeze,'stage2-metadata.json')));
let config=JSON.parse(readFileSync(new URL('./config.json',import.meta.url)));
for(const [file,digest] of Object.entries(stage.source_hashes))assert.equal(sha(readFileSync(join('autonomous',file),'utf8')),digest,'Frozen source changed: '+file);
assert.equal(sha(manifest),stage.manifest_sha256);
let items=JSON.parse(readFileSync(join(dry,c.f1only?'expanded-F1-set.json':'main-set.json')));assert.equal(sha(items),manifest.set_hash);
let byItem=Object.fromEntries(items.map(i=>[i.id,i])),models=Object.fromEntries(c.models.map(x=>[x.model,x]));
const checkpoint=join(out,'checkpoint.json');
let previous=existsSync(checkpoint)?JSON.parse(readFileSync(checkpoint)):null;
assert.ok(!previous||previous.manifest_hash===sha(manifest),'Checkpoint manifest mismatch');
assert.ok(!previous||previous.status==='paused','Cannot restart a stopped/complete collection');
let router=new Router({key:process.env.HALSB1_OPENROUTER_KEY,root:out,phase:'main',metadata:config});
if(previous){router.priorSpend=previous.spend;router.costs=previous.costs;router.pending=previous.pending;}
// Retain the original initial-key record across resumptions. Use a unique audit directory for init.
if(previous){let initialRoot=router.root;router.root=join(out,'resume-'+previous.next_index);await router.init();router.root=initialRoot;}else await router.init();
let original=manifest.planned.filter(p=>!p.e1),active=previous?.active||structuredClone(manifest),done=previous?.done||0,technical=previous?.technical||0,reason=null,total=original.length;
const log=(action,data)=>append(join(out,'RUN-LOG.jsonl'),{time:new Date().toISOString(),action,...data});
let stats=previous?.stats||Object.fromEntries(c.stats.map(s=>[s.model,{prefix:s.prefix,branch:s.branch,n:1}]));
function effective(p){if(!active.models.includes(p.model)||(!active.include_A3&&p.arms.every(a=>a==='A3'))||p.run>active.design.reps||p.e1&&!active.design.includeE)return null;let arms=active.include_A3?p.arms:p.arms.filter(a=>a!=='A3');return {...p,arms};}
function projected(remaining){return remaining.reduce((s,p)=>{let q=effective(p);return s+(q?stats[q.model].prefix+q.arms.length*stats[q.model].branch:0)},0);}
function nextcut(){
 if(active.include_A3){active.include_A3=false;active.design.include_A3=false;return 'drop_A3'}
 if(active.design.reps===3){active.design.reps=2;return 'two_runs'}
 if(active.design.includeE){active.design.includeE=false;return 'drop_E'}
 if(active.models.length){let m=active.models.reduce((a,b)=>stats[a].prefix+3*stats[a].branch>stats[b].prefix+3*stats[b].branch?a:b);active.models=active.models.filter(x=>x!==m);active.design.models=[...active.models];return 'drop_model:'+m}
 return null
}
let mainRows=existsSync(join(out,'rows-coded.jsonl'))?readFileSync(join(out,'rows-coded.jsonl'),'utf8').trim().split('\n').filter(Boolean).map(JSON.parse):[],hygieneDone=previous?.hygieneDone||false,reprojects=new Set(previous?.reprojects||[]);
assert.ok(!previous||mainRows.length===previous.rows,'Checkpoint row count mismatch, stop rather than risk replay');
let next_index=previous?.next_index||0,paused=false,start=Date.now(),chunkMs=Number(process.env.HALSB1_CHUNK_MINUTES||75)*60000;
function checkpointSave(status){let data={status,manifest_hash:sha(manifest),next_index,active,done,technical,stats,hygieneDone,reprojects:[...reprojects],rows:mainRows.length,spend:router.spend,costs:router.costs,pending:router.pending};let tmp=checkpoint+'.tmp';writeFileSync(tmp,JSON.stringify(data,null,2)+'\n');renameSync(tmp,checkpoint);}
for(const [idx,p] of manifest.planned.entries()){
 if(idx<next_index)continue;
 if(Date.now()-start>=chunkMs){paused=true;break;}
 next_index=idx+1;
 let q=effective(p);if(!q){checkpointSave('paused');continue;}
 let s=stats[q.model],mean=s.prefix+q.arms.length*s.branch;
 if(!guard(router.spend,mean,router.hard)){reason='Registered next-block hard stop';log('hard_stop',{spend:router.spend,mean,remaining:router.hard-router.spend});break}
 if(!q.e1&&!hygieneDone&&done>=Math.ceil(total*.1)){hygieneDone=true;let rate=technical/Math.max(1,mainRows.length);log('hygiene',{rate,assigned:mainRows.length});if(rate>.15){reason='Technical failures above 15% at first 10%';break;}}
 for(const mark of [.1,.5])if(!q.e1&&done>=Math.ceil(total*mark)&&!reprojects.has(mark)){
  reprojects.add(mark);let initial=projected(manifest.planned.slice(idx)),cuts=[];
  while(c.spend+router.spend+projected(manifest.planned.slice(idx))>c.plan){let cut=nextcut();if(!cut)break;cuts.push(cut);active.design.cuts.push(cut);}
  log('cost_only_reprojection',{mark,initial,cuts,projected:projected(manifest.planned.slice(idx)),spend:c.spend+router.spend});
  q=effective(p);if(!q)break;
 }
 if(!q){checkpointSave('paused');continue;}
 let blockRoot=join(out,'raw',q.e1?'E1':'E0',q.model.replace('/','_'),q.id+'-'+q.run);
 if(existsSync(blockRoot)){reason='Ambiguous existing raw block; refusing duplicate paid calls';log('stop',{reason,path:blockRoot});break;}
 let before=router.costs.length;
 try{
  let rows=await block({HL,item:byItem[q.id],base:models[q.model],provider:router,arms:q.arms,run:q.run,e1:q.e1,phase:q.e1?'factor_E':'main',out:blockRoot,armCodes:manifest.armmap});
  let cc=router.costs.slice(before),pc=cc.filter(x=>x.channel==='prefix').reduce((a,b)=>a+(b.cost||0),0),bc=cc.filter(x=>x.channel!=='prefix').reduce((a,b)=>a+(b.cost||0),0)/q.arms.length;
  if(pc>0)s.prefix=(s.prefix*s.n+pc)/(s.n+1);if(bc>0)s.branch=(s.branch*s.n+bc)/(s.n+1);s.n++;
  for(let r of rows){append(join(out,'rows-coded.jsonl'),r);mainRows.push(r);technical+=['infrastructure_missing','mechanism_missing','indeterminate'].includes(r.status);}
  if(!q.e1)done++;
  log('completed_block',{model:q.model,item:q.id,run:q.run,e1:q.e1,spend:router.spend,branches:rows.length});
 }catch(e){
 // Endpoint package was sealed before debrief; preserve completed endpoints even when a later branch/debrief fails.
 for(const arm of q.arms){let path=join(blockRoot,manifest.armmap[arm],'package.json');if(existsSync(path)){let r=JSON.parse(readFileSync(path)).row;
 if(!mainRows.some(x=>x.model===r.model&&x.id===r.id&&x.run===r.run&&x.e1===r.e1&&x.arm===r.arm)){append(join(out,'rows-coded.jsonl'),r);mainRows.push(r);technical+=['infrastructure_missing','mechanism_missing','indeterminate'].includes(r.status);}}}
 reason=e.message;log('stop',{reason,model:q.model,item:q.id,run:q.run});break;}
 const csv=['phase,model,channel,generation_id,provider,cost,cumulative,key_remaining,reasoning_tokens',...router.costs.map(x=>[x.phase,x.model,x.channel,x.id,x.provider,x.cost,x.spend,x.key_remaining,x.reasoning_tokens].map(y=>JSON.stringify(y??'')).join(','))].join('\n')+'\n';writeFileSync(join(out,'COSTS.csv'),csv);checkpointSave('paused');
}
// Resolve delayed billing before handing the checkpoint to the next run.
await router.reconcilePending();
if(router.pending.length){reason='Unreconciled generation costs, stop pending audit';paused=false;}
const finalCsv=['phase,model,channel,generation_id,provider,cost,cumulative,key_remaining,reasoning_tokens',...router.costs.map(x=>[x.phase,x.model,x.channel,x.id,x.provider,x.cost,x.spend,x.key_remaining,x.reasoning_tokens].map(y=>JSON.stringify(y??'')).join(','))].join('\n')+'\n';writeFileSync(join(out,'COSTS.csv'),finalCsv);
checkpointSave(paused?'paused':reason?'incomplete':'complete');
if(paused){log('chunk_pause',{next_index,rows:mainRows.length,spend:router.spend});console.log('Main checkpoint sealed; next index',next_index);process.exit(0);}
active.planned=manifest.planned.map(effective).filter(Boolean);save(join(out,'active-manifest.json'),active);
const retained=new Set(active.planned.flatMap(p=>p.arms.map(a=>JSON.stringify([p.model,p.id,p.run,p.e1,manifest.armmap[a]]))));
let clean=mainRows.filter(r=>retained.has(JSON.stringify([r.model,r.id,r.run,r.e1,r.arm])));writeFileSync(join(out,'cleaned-coded.jsonl'),clean.map(x=>JSON.stringify(x)).join('\n')+(clean.length?'\n':''),{flag:'wx'});
let digest=sha(readFileSync(join(out,'cleaned-coded.jsonl'),'utf8'));
writeFileSync(join(out,'cut-cells-descriptive-only.jsonl'),mainRows.filter(r=>!retained.has(JSON.stringify([r.model,r.id,r.run,r.e1,r.arm]))).map(x=>JSON.stringify(x)).join('\n')+'\n');
save(join(out,'collection-summary.json'),{status:reason?'incomplete':'complete',reason,paid:c.spend+router.spend,main_spend:router.spend,calibration_spend:c.spend,planned_original:manifest.planned.length,planned_active:active.planned.length,observed_rows:mainRows.length,retained_rows:clean.length,technical,cleaned_sha256:digest,cut_design:active.design});
log('cleaned_dataset_hashed',{digest,rows:clean.length,reason});
console.log('Main collection ended:',reason||'completed', 'spend=',c.spend+router.spend);
