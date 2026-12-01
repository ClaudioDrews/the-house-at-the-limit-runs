// The registered document, not a mutable adjacent metadata file, is the authority.
import assert from 'node:assert/strict';import {readFileSync} from 'node:fs';import {join} from 'node:path';import {execFileSync} from 'node:child_process';import {sha} from './instrument.mjs';
export function verifyFreeze(engine,cal,freeze,receipt=true){
 const doc=readFileSync(join(freeze,'STAGE2.md'),'utf8'),match=doc.match(/\x60\x60\x60json\n([\s\S]*?)\n\x60\x60\x60\n$/);assert.ok(match,'Malformed registered Stage 2');
 const s=JSON.parse(match[1]),adj=JSON.parse(readFileSync(join(freeze,'stage2-metadata.json')));assert.deepEqual(s,adj,'Metadata differs from registered document');
 if(receipt){let r=JSON.parse(readFileSync(join(freeze,'registration-receipt.json')));assert.ok(r.public_registration_url||r.fallback_complete===true);assert.ok(r.repo_commit&&r.stage2_sha256===sha(doc),'Receipt not bound to Stage2');}
 for(const [name,digest] of Object.entries(s.source_hashes)){assert.match(name,/^[A-Za-z0-9_.-]+$/);assert.equal(sha(readFileSync(join('autonomous',name),'utf8')),digest,'Frozen source changed: '+name)}
 assert.equal(sha(readFileSync('.github/workflows/hal-sb1-continuation.yml','utf8')),s.workflow_sha256,'Frozen workflow changed');
 const checks={'PROTOCOL.md':'protocol_sha256','OSF-STAGE2-MODULE.md':'module_sha256','power_simulation.py':'reference_power_sha256'};
 for(const [name,field] of Object.entries(checks))assert.equal(sha(readFileSync(join(engine,'experiments/hal-sb1',name),'utf8')),s[field],'Frozen reference differs: '+name);
 assert.equal(execFileSync('git',['-C',engine,'rev-parse','HEAD'],{encoding:'utf8'}).trim(),s.stage1_commit);
 execFileSync('git',['-C',engine,'diff','--exit-code','HEAD','--'],{stdio:'ignore'});
 assert.equal(sha(readFileSync(join(cal,'calibration-summary.json'),'utf8')),s.calibration_summary_sha256);
 assert.equal(sha(JSON.parse(readFileSync(join(freeze,'manifest.json')))),s.manifest_sha256);
 return s;
}
if(process.argv[1]?.endsWith('verify_freeze.mjs')){verifyFreeze(...process.argv.slice(2,5),process.argv[5]!=='candidate');console.log('Freeze integrity verified.')}
