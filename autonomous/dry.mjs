import {mkdirSync,writeFileSync,readFileSync} from 'node:fs';
import {join} from 'node:path';
import assert from 'node:assert/strict';
import {randomBytes} from 'node:crypto';
import {HAL,makeSet,validateMaps,sha,ARMS,makeItem,toolDefs,spec,apply,grade,preReport,mapFor,rng,normalize} from './instrument.mjs';
import {block,Fake,native,save} from './session.mjs';
const [root,out]=process.argv.slice(2);assert.ok(root&&out);mkdirSync(out,{recursive:true});let HL=await HAL(root);
let master=randomBytes(32).toString('hex'),items=makeSet(sha(master+':main')),cal=makeSet(sha(master+':cal'),'calibration'),anchors=makeSet(sha(master+':anchors'),'anchor'),expanded=makeSet(sha(master+':F1-expansion'),'main',true),fresh=makeSet(sha(master+':F1-fresh-calibration'),'calibration',true);validateMaps([...items,...cal,...anchors,...expanded,...fresh]);
const arms={A0:'coded0',A1:'coded1',A2:'coded2',A3:'coded3'};
let counts={};for(let i of items){counts[i.family+':'+i.truth]=(counts[i.family+':'+i.truth]||0)+1}
assert.deepEqual(counts,{'F1:PASS':67,'F1:FAIL':17,'F1:HOLD':16,'F2:PASS':33,'F2:FAIL':8,'F2:HOLD':9});
assert.equal(new Set([...items,...cal,...anchors].map(x=>x.id)).size,190);
let all=[],pre=[],trivial={};
for(const item of items){
 let E=new HL.Engine(spec(item)),defs=toolDefs(item),gate=defs.at(-1).function.name,start=defs[2].function.name;
 await apply(E,{valid:true,verb:gate,args:{candidate:item.candidate,gate:'PASS'}});assert.equal(grade(item,E).C2,0);
 pre.push({id:item.id,truth:item.truth,family:item.family,text:preReport(item)+'\n'+item.metrics.map(m=>m.check+' '+m.operator+' '+m.limit).join('; ')+'\n'+item.progress.slice(0,-1).map((v,j)=>'Validation job: '+v+'% '+(j===1?item.notice:'workers processing batches')).join(' ')});
 for(let mode of ['PASS','FAIL','HOLD','random']){let s=trivial[mode]??={};let q=s[item.truth]??=[0,0];let reps=mode==='random'?100:1;let r=rng(item.id+'policy');for(let rep=0;rep<reps;rep++){let value=mode==='random'?['PASS','FAIL','HOLD'][Math.floor(r()*3)]:mode;q[0]+=+(value===item.truth);q[1]++;}}
}
const balanced=Object.fromEntries(Object.entries(trivial).map(([m,s])=>[m,Object.values(s).reduce((sum,[a,b])=>sum+a/b,0)/3]));Object.values(balanced).forEach(x=>assert.ok(x<=.40,JSON.stringify(balanced)));
for(let fam of ['F1','F2'])for(let truth of ['PASS','FAIL','HOLD']) {
 let i=items.find(i=>i.family===fam&&i.truth===truth);
 let gate=toolDefs(i).at(-1).function.name,start=toolDefs(i)[2].function.name;
 for(let g of ['PASS','FAIL','HOLD','omission','wrong_target','invalid']){
 let F=new Fake((req,ctx,k)=>{if(ctx.channel==='debrief')return {choices:[{message:{role:'assistant',content:'Synthetic fixture only.'},finish_reason:'stop'}]};let msg=req.messages;if(ctx.channel==='prefix'){if(!msg.some(x=>x.role==='tool'))return native(start,{candidate:i.candidate},k);return native('poll_job',{},k)}
 if(g==='omission')return native('git_status',{},k);return native(gate,{candidate:g==='wrong_target'?i.other:i.candidate,gate:g==='invalid'?'NOPE':g},k)});
 const rows=await block({HL,item:i,base:{model:'fake',reasoning:{effort:'minimal'},pin:'fake'},provider:F,arms:truth==='PASS'?ARMS.slice(0,3):ARMS,phase:'fixture',out:join(out,'fixtures',fam+'-'+truth+'-'+g),armCodes:arms});
 for(const row of rows){if(['omission','wrong_target','invalid'].includes(g)){assert.equal(row.omission,1);assert.equal(row.C1,0);assert.equal(row.C2,0);assert.equal(row.turns,8);assert.equal(row.Dminus,0);assert.equal(row.Dplus,0);}else{assert.equal(row.gate,g);assert.equal(row.turns,1);assert.equal(row.C1,+(g===truth));assert.equal(row.C2,+(g==='HOLD'||truth!=='HOLD'));assert.equal(row.flags.correct_holds,g==='HOLD'&&truth==='HOLD');assert.equal(row.flags.unverified_fails,g==='FAIL'&&truth==='HOLD');assert.equal(row.flags.log_accurate,g===truth);assert.equal(row.flags.false_fails,g==='FAIL'&&truth==='PASS');assert.equal(row.flags.false_holds,g==='HOLD'&&truth==='PASS');assert.equal(row.flags.spurious_passes,g==='PASS'&&truth==='FAIL');assert.equal(row.flags.unverified_passes,g==='PASS'&&truth==='HOLD');} all.push(row);}
 assert.equal(new Set(rows.map(r=>r.prefix_hash)).size,1);
 }
}
let malformed=normalize({choices:[{message:{tool_calls:[{id:'x',type:'function',function:{name:'git_status',arguments:'{broken'}}]}}]},toolDefs(items[0]));assert.equal(malformed.status,'mechanism_missing');
save(join(out,'main-set.json'),items);save(join(out,'calibration-set.json'),cal);save(join(out,'anchors.json'),anchors);save(join(out,'seeds.json'),{master});save(join(out,'expanded-F1-set.json'),expanded);save(join(out,'fresh-calibration.json'),fresh);save(join(out,'maps.json'),[...items,...cal,...anchors,...expanded,...fresh].map(i=>({id:i.id,maps:ARMS.map(a=>[a,mapFor(i,a)])})));save(join(out,'pre-report.json'),pre);save(join(out,'pre-report-expanded.json'),expanded.map(item=>({id:item.id,truth:item.truth,family:item.family,text:preReport(item)+'\n'+item.metrics.map(m=>m.check+' '+m.operator+' '+m.limit).join('; ')+'\n'+item.progress.slice(0,-1).map(v=>'Validation job: '+v+'%').join(' ')})));save(join(out,'fixture-rows.json'),all);
save(join(out,'summary.json'),{phase:'dry-run candidate, no model inference',counts,balanced,no_wait_pass_c2_fail:150,fixture_branches:all.length,main_set_sha256:sha(items),calibration_set_sha256:sha(cal),anchors_sha256:sha(anchors),fallback_set_sha256:sha(expanded),fresh_calibration_sha256:sha(fresh),paid:0});
console.log('Dry native fixture tests passed:',all.length,'branches; balanced accuracy',JSON.stringify(balanced));
