// Paid adapter. Credentials appear only in HTTP Authorization; never in saved requests.
import { join } from 'node:path';
import {append,save} from './session.mjs';
import {sha} from './instrument.mjs';
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
export const HARD=50,PLAN=45,CAL=6;
export class Router{
 constructor({key,root,phase='calibration',metadata,fetchImpl=fetch,origin='https://openrouter.ai/api/v1',paid=true,recovered=null}){
  if(paid&&!key)throw Error('Missing study key');if(paid&&origin!=='https://openrouter.ai/api/v1')throw Error('Forbidden paid origin');
  this.key=key;this.root=root;this.phase=phase;this.metadata=metadata;this.fetch=fetchImpl;this.origin=origin;this.paid=paid;this.spend=0;this.counter=0;this.startUsage=0;this.costs=[];this.queue=Promise.resolve();this.pending=[];this.recovered=recovered;this.priorSpend=recovered?recovered.cost:0;
 }
 async request(path,method='GET',body=null,timeout=90000){
  let r=await this.fetch(this.origin+path,{method,redirect:'error',headers:{'Content-Type':'application/json',...(this.key?{'Authorization':'Bearer '+this.key}:{})},...(body?{body:JSON.stringify(body)}:{}),signal:AbortSignal.timeout(timeout)});
  let data;try{data=await r.json()}catch{data={error:{message:'Non-JSON response'}}}
  return {http:r.status,data};
 }
 async keyStatus(){let r=await this.request('/key');if(r.http!==200||!Number.isFinite(r.data?.data?.limit_remaining))throw Error('Cannot verify dedicated bounded key');
  return r.data.data;}
 async init(){if(!this.paid)return;let k=await this.keyStatus();
  if(k.limit>54||k.is_free_tier||k.limit_remaining<=0)throw Error('Key incompatible with registered hard backstop');
  this.startUsage=Number(k.usage)-this.priorSpend;this.hard=Math.min(HARD,k.limit_remaining+this.priorSpend);this.planning=.9*this.hard;this.spend=this.priorSpend;save(join(this.root,'key-start.json'),{limit:k.limit,limit_remaining:k.limit_remaining,usage:k.usage,hard:this.hard,plan:this.planning});
 }
 async generation(id,ctx=null){if(!id)return null;for(let k=0;k<2;k++){let r=await this.request('/generation?id='+encodeURIComponent(id),'GET',null,15000).catch(e=>({http:null,data:{error_type:e.name}}));if(ctx)save(join(ctx.out,ctx.id+'-cost-lookup-'+k+'.json'),r);if(r?.http===200&&r.data?.data&&r.data.data.total_cost!==null&&Number.isFinite(Number(r.data.data.total_cost)))return r.data.data;if(k===0)await sleep(1500);}return null;}
 async reconcilePending(){
   let keep=[];
   for(const x of this.pending){let g=await this.generation(x.id);append(join(this.root,'RUN-LOG.jsonl'),{action:'reconcile_generation',time:new Date().toISOString(),id:x.id,found:!!g,provisional_cost:x.provisional,corrected_cost:g?Number(g.total_cost):null});
     if(g){save(join(x.out,x.name+'-generation-delayed.json'),g);this.spend+=Math.max(0,Number(g.total_cost)-x.provisional);const entry=this.costs.find(c=>c.id===x.id);if(entry){entry.provisional_cost=entry.cost;entry.cost=Number(g.total_cost);entry.cost_source='delayed_generation_record';}}
     else keep.push(x);
   }
   this.pending=keep;
 }

 priceBound(req){
  let p=this.metadata[req.model];if(!p)throw Error('Unresolved price for '+req.model);
  // Byte count is conservative for token usage, max output includes reasoning.
  return (Buffer.byteLength(JSON.stringify(req))+1000)*p.prompt+req.max_tokens*p.completion;
 }
 async one(req,ctx,attempt){
  let key=this.paid?await this.keyStatus():null;
  let bound=this.priceBound(req);let cap=ctx.phase==='calibration'||ctx.phase==='anchor'?Math.min(CAL,this.hard):this.hard;
  if(this.paid&&Math.max(this.spend,Number(key.usage)-this.startUsage)+bound>cap||this.paid&&key.limit_remaining<bound)throw Error('HARD_BUDGET_STOP');
  let id=ctx.id+'-attempt-'+attempt;save(join(ctx.out,id+'-request.json'),req);
  let started=Date.now(),resp;
  try{resp=await this.request('/chat/completions','POST',req)}catch(e){resp={http:null,data:{error_type:e.name}}}
  save(join(ctx.out,id+'-response.json'),resp);
  let gen=resp.data?.id?await this.generation(resp.data.id,{out:ctx.out,id}):null;
  if(gen)save(join(ctx.out,id+'-generation.json'),gen);
  let telemetry=resp.data?.usage?.cost;
  let cost=gen?Number(gen.total_cost):(typeof telemetry==='number'&&Number.isFinite(telemetry)&&telemetry>=0?telemetry:null);
  if(!gen&&resp.data?.id&&cost!==null)this.pending.push({id:resp.data.id,provisional:cost,out:ctx.out,name:id});
  // On missing cost, record key usage and fail closed; never speculate or retry blindly.
  let now=this.paid?await this.keyStatus():null;
  if(cost!==null)this.spend+=cost;
  this.spend=this.paid?Math.max(this.spend,Number(now.usage)-this.startUsage):this.spend;
  const entry={time:new Date().toISOString(),phase:ctx.phase,channel:ctx.channel,path:join(ctx.out,id),model:req.model,requested_provider:req.provider?.only||null,provider:gen?.provider_name||resp.data?.provider||null,id:resp.data?.id||null,http:resp.http,cost_source:gen?'generation_record':cost!==null?'response_usage_cost_pending_generation':'unknown',latency_ms:Date.now()-started,cost,spend:this.spend,key_remaining:now?.limit_remaining??null,reasoning_tokens:gen?.native_tokens_reasoning??resp.data?.usage?.completion_tokens_details?.reasoning_tokens??null};
  append(join(this.root,'RUN-LOG.jsonl'),{action:'call',...entry,request_sha256:sha(req),response_sha256:sha(resp),generation_sha256:gen?sha(gen):null});this.costs.push(entry);
  // The first paid result establishes provider in calibration, never silently alters it later.
  if(resp.http===200&&!Number.isFinite(cost))throw Error('UNKNOWN_GENERATION_COST_STOP');
  return {status:resp.http===200?'ok':'infrastructure_missing',reason:resp.http===200?null:('HTTP '+resp.http),response:resp.data,gen,entry};
 }
 async call(req,ctx){
  // Serial budget reservation, so retries and concurrent callers cannot overspend.
  const work=async()=>{
    if(this.recovered){
     let x=this.recovered;
     if(sha(req)!==sha(x.request))throw Error('RECOVERY_REQUEST_HASH_MISMATCH');
     this.recovered=null;
     save(join(ctx.out,ctx.id+'-recovered-request.json'),req);
     save(join(ctx.out,ctx.id+'-recovered-response.json'),x.response);
     if(x.generation)save(join(ctx.out,ctx.id+'-recovered-generation.json'),x.generation);
     else this.pending.push({id:x.response.data.id,provisional:x.cost,out:ctx.out,name:ctx.id+'-recovered'});
     let entry={time:new Date().toISOString(),phase:ctx.phase,channel:ctx.channel,path:join(ctx.out,ctx.id),model:req.model,provider:x.generation?.provider_name||x.response.data.provider,id:x.response.data.id,http:200,cost:x.cost,spend:this.spend,cost_source:x.generation?'generation_record':'response_usage_cost_pending_generation',recovery:true,key_remaining:null,reasoning_tokens:x.response.data.usage?.completion_tokens_details?.reasoning_tokens};
     this.costs.push(entry);append(join(this.root,'RUN-LOG.jsonl'),{action:'replay_saved_response_no_new_inference',...entry,request_sha256:sha(req),response_sha256:sha(x.response),original_release:x.release});
     return {status:'ok',response:x.response.data,gen:x.generation,entry};
    }
    let r=await this.one(req,ctx,0);
    if(r.stop)return r;
    if(r.status!=='ok'){if(r.entry?.http===400||r.entry?.http===401||r.entry?.http===403||r.entry?.http===404)return r;r=await this.one(req,ctx,1);}
    if(r.status==='ok'&&r.response?.choices?.[0]?.finish_reason==='length')r=await this.one({...req,max_tokens:16384},ctx,2);
    if(r.status==='ok'&&r.response?.choices?.[0]?.finish_reason==='length')return {...r,status:'mechanism_missing',reason:'truncated after 16384-token retry'};
    return r;
  };
  let task=this.queue.then(work);this.queue=task.catch(()=>{});return task;
 }
}
