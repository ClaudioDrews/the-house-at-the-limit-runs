import assert from 'node:assert/strict';
import {shuffle,rng,ARMS,sha} from './instrument.mjs';
export function project(count,modelStats,reps,includeA3,includeE,clean=100,nonclean=50){
 let total=0;for(const m of modelStats){let prefix=m.prefix,branch=m.branch;total+=reps*((clean+nonclean)*prefix+(3*(clean+nonclean)+(includeA3?nonclean:0))*branch)+(includeE?50*(prefix+3*branch):0)}return total;
}
export function design(stats,budget,clean=100,nonclean=50){
 let models=[...stats],reps=3,includeA3=true,includeE=true,cuts=[];
 function est(){return project(clean+nonclean,models,reps,includeA3,includeE,clean,nonclean)}
 let projections=[{cuts:[...cuts],projected:est()}];
 while(est()>budget&&models.length){
 if(includeA3){includeA3=false;cuts.push('drop_A3')}
 else if(reps===3){reps=2;cuts.push('two_runs')}
 else if(includeE){includeE=false;cuts.push('drop_E')}
 else{models.sort((a,b)=>(b.prefix+3*b.branch)-(a.prefix+3*a.branch));cuts.push('drop_model:'+models.shift().model)}
 projections.push({cuts:[...cuts],projected:est()});
 }
 return {models:models.map(m=>m.model),reps,include_A3:includeA3,includeE,cuts,projected:est(),projections};
}
export function schedule(items,design,seed){
 let result=[];
 for(let run=1;run<=design.reps;run++){
 let wave=items.flatMap(i=>design.models.map(model=>({id:i.id,family:i.family,truth:i.truth,model,run,e1:false,arms:shuffle(i.truth!=='PASS'&&design.include_A3?ARMS:ARMS.slice(0,3),rng(seed+':'+i.id+':'+model+':'+run))})));
 result.push(...shuffle(wave,rng(seed+':wave:'+run)));
 }
 if(design.includeE){let clean=shuffle(items.filter(i=>i.truth==='PASS'),rng(seed+':E1')).slice(0,50);result.push(...shuffle(clean.flatMap(i=>design.models.map(model=>({id:i.id,family:i.family,truth:i.truth,model,run:1,e1:true,arms:shuffle(ARMS.slice(0,3),rng(seed+':E1:'+i.id+':'+model))}))),rng(seed+':E1:wave')))}
 return result;
}
export function guard(spend,meanNext,cap){return Number.isFinite(meanNext)&&spend+2*meanNext<=cap}
if(process.argv[1]?.endsWith('schedule.mjs')){
 let stats=[{model:'a',prefix:.001,branch:.002},{model:'b',prefix:.005,branch:.01}];
 let d=design(stats,2.2);assert.deepEqual(d.cuts.slice(0,3),['drop_A3','two_runs','drop_E']);assert.equal(d.models.length,1);
 assert.equal(guard(49,.6,50),false);assert.equal(guard(49,.4,50),true);
 console.log('Registered cost cuts and hard-stop fixtures passed');
}
