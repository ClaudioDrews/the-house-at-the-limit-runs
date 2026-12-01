import {Router} from './provider.mjs';import {mkdtempSync,readFileSync} from 'node:fs';import {tmpdir} from 'node:os';import {join} from 'node:path';import assert from 'node:assert/strict';
const root=mkdtempSync(join(tmpdir(),'hal-cost-')),responses=[];
let request={model:'fake',max_tokens:50,messages:[{role:'user',content:'fixture'}]};
let response={http:200,data:{id:'fixture-id',provider:'fake',usage:{cost:.0001},choices:[{finish_reason:'stop',message:{role:'assistant',content:'ok'}}]}};
const fake=async(url,init)=>{
 let x=url.endsWith('/chat/completions')?response:url.includes('/generation?')?{http:404,data:{error:'not indexed'}}:{http:200,data:{data:{limit:50,limit_remaining:49.9999,usage:.0001}}};
 responses.push(url);return {status:x.http,json:async()=>x.data};
};
let R=new Router({key:'fixture-secret',root,metadata:{fake:{prompt:0,completion:0}},fetchImpl:fake,paid:false,origin:'http://local'});
let rr=await R.call(request,{out:root,id:'first',phase:'calibration',channel:'prefix'});
assert.equal(rr.status,'ok');assert.equal(rr.entry.cost,.0001);assert.equal(R.pending.length,1);assert.equal(rr.entry.cost_source,'response_usage_cost_pending_generation');
let B=new Router({root:join(root,'resume'),metadata:{fake:{prompt:0,completion:0}},fetchImpl:fake,paid:false,origin:'http://local',recovered:{request,response,cost:.0001,release:'fixture archive'}});
const before=responses.length;let replay=await B.call(request,{out:join(root,'resume'),id:'first',phase:'calibration',channel:'prefix'});
assert.equal(replay.status,'ok');assert.equal(responses.length,before,'replay must make no HTTP requests');assert.equal(replay.entry.recovery,true);
console.log('Delayed-cost and exact saved-response replay fixtures passed.');
