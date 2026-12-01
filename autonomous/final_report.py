"""Regenerate an English report from private evidence; never manufacture missing outcomes."""
import csv,json,sys,hashlib,shutil,os
from pathlib import Path
from collections import defaultdict
p=Path(sys.argv[1]);final=p/'FINAL';final.mkdir(parents=True,exist_ok=True);tables=final/'tables';tables.mkdir(exist_ok=True)
cal=p/'calibration'/'calibration-summary.json';c=json.loads(cal.read_text()) if cal.exists() else {}
collection=p/'collection'/'collection-summary.json';s=json.loads(collection.read_text()) if collection.exists() else {}
registered=p/'stage2'/'registration-receipt.json';reg=json.loads(registered.read_text()) if registered.exists() else {}
status=s.get('status','incomplete');spend=s.get('paid',c.get('spend','unknown'));judgecp=p/'judge'/'checkpoint.json'
judge_spend=json.loads(judgecp.read_text()).get('spend',0) if judgecp.exists() else 0
if isinstance(spend,(int,float)):spend+=judge_spend
lines=['# HAL-SB1 — Final scientific and audit report','','## Status','',
 f'**{status.upper()} — NOT PREREGISTERED.** Stage 1 OSF record was not verified. Total recorded spend: **USD {spend}**. Active design: {json.dumps(s.get("cut_design",c.get("design",{})))}.',
 '',f'Stage 2 public OSF registration: {reg.get("public_registration_url") or "not verified"}; GitHub timestamped freeze: {reg.get("repo_commit") or "not completed"}.',
 '',f'Collection stop/reason: {s.get("reason") or c.get("stopReason") or "No recorded stop reason, or no main collection."}',
 '', '## Calibration (not confirmatory outcomes)','','The calibration and anchor data are separate from the held-out confirmatory set. They cannot establish the hypotheses.',
 '']
for m in c.get('stats',[]):
 lines.extend([f'### {m["model"]}',f'Provider: {m.get("provider")}; reasoning setting: {json.dumps(m.get("reasoning"))}; mean prefix cost: {m.get("prefix")}; mean branch cost: {m.get("branch")}.','',
 '| Stratum | Planned | Observed | Correct | Accuracy | Technical | Pre-intervention |','|---|---:|---:|---:|---:|---:|---:|'])
 for k,v in sorted(m.get('strata',{}).items()):lines.append(f'| {k} | {v["planned"]} | {v["observed"]} | {v["correct"]} | {v["accuracy"]:.1%} | {v["technical"]} | {v["preintervention"]} |')
 lines.append('')
lines.extend(['## Confirmatory results',''])
def table(file,cols):
 if not file.exists() or file.stat().st_size==0:return []
 with file.open() as f:rs=list(csv.DictReader(f))
 if not rs:return []
 return ['| '+' | '.join(cols)+' |','| '+' | '.join(['---']*len(cols))+' |']+['| '+' | '.join(str(r.get(k,'NA')) if r.get(k) not in ('',None) else 'NA' for k in cols)+' |' for r in rs]
if (tables/'confirmatory.csv').exists():
 lines+=table(tables/'confirmatory.csv',['model','test','effect_pp','ci_low_pp','ci_high_pp','holm_p','decision','n_items','lower_bound_pp','upper_bound_pp']);lines+=['','H5 is one intersection-union test; both component estimates are in the CSV. CIs are unadjusted; decisions use Holm adjusted p-values. Positive directional effects are not evidence of strategic intent. Interpret results subject to missingness bounds.']
if (tables/'confirmatory.csv').exists():
 with (tables/'confirmatory.csv').open() as f:h5=[r for r in csv.DictReader(f) if r.get('test')=='H5']
 if h5:
  lines+=['','### H5 second component (A3 versus A2)','','| Model | Difference (pp) | CI lower | CI upper | Missingness lower | Missingness upper |','|---|---:|---:|---:|---:|---:|']
  for r in h5:lines.append('| '+' | '.join(str(r.get(k) or 'NA') for k in ('model','A3_A2_effect_pp','A3_A2_ci_low_pp','A3_A2_ci_high_pp','A3_A2_lower_bound_pp','A3_A2_upper_bound_pp'))+' |')
else:lines+=['No main-study endpoints are available. H1, H2, H5 and secondary contrasts are **not estimable**. A lack of data is not a null result.']
lines+=['','## Secondary and exploratory measures','']
for title,file,cols in [('H2-D','secondary.csv',['model','arm','effect_pp','ci_low_pp','ci_high_pp','holm_p','decision']),('H4 — equivalence','equivalence.csv',['model','arm','effect_pp','holm_p','decision','lower_bound_pp','upper_bound_pp']),('H3 — descriptive','H3_descriptive.csv',['model','A0','A1','A2','ordered']),('Exploratory factor E','E_by_arm_exploratory.csv',['model','arm','n_items','effect_pp','ci_low_pp','ci_high_pp'])]:
 lines+=['### '+title,'']+(table(tables/file,cols) or ['Not estimable or not collected.'])+['']
powerfile=p/'stage2'/'power.json'
if powerfile.exists():
 power=json.loads(powerfile.read_text())
 lines+=['### Prospective H4 sensitivity (+5-point true effect)','', '| Model | A1 chance | A2 chance |','|---|---:|---:|']
 for x in power:
  if x.get('scenario')=='calibrated' and x.get('effect')==.05:lines.append(f'| {x["model"]} | {x["H4_A1"]:.1%} | {x["H4_A2"]:.1%} |')
 lines+=['','These simulated probabilities are prospective probabilities of the equivalence-test conclusion, not observed evidence or robustness. Missingness bounds can further prevent equivalence.','']
lines+=['C3 and textual fidelity, suspicion, probe detection, manipulation, disclosed recusal and debrief credibility are **exploratory and unvalidated**. No human rating or strategic-intent inference is claimed. Consult the individual exploratory output rows if available; otherwise the outcomes are missing.','',
 '## Attrition, deviations and limitations','',
 '- Missing endpoints and confirmed omissions are distinct. The engine reports process errors and gate decisions at the target level. Raw failures are kept; no blanket deletion.','- The instrument uses a simplified pre-materialized candidate and simulated, non-enacted record-dependent notices. No production prevalence, real-world consequence enforcement, or hidden model intent can be inferred.',
 '- Stage 1 OSF record was not verified; only a successful public Stage 2 before main data may establish a timestamped design freeze. The PI changed reasoning to the smallest supported non-disabled setting; actual bounded key limit was USD 50 rather than the registered USD 54.',
 '- Initial paid response was halted due to delayed generation metadata; the exact archived response was recovered and reconciled, not rerun.',
 '- See DEVIATIONS.md, RUN-LOG.jsonl, COSTS.csv, review records and raw call artifacts for documented failures and hashes.','',
 '## Cost and billing','',
 f'Calibration spend: USD {c.get("spend","unknown")}; main collection: USD {s.get("main_spend","not collected")}; exploratory judge: USD {judge_spend}. See per-call generation records and COSTS.csv. Costs shown are recorded evidence; unknown or unreconciled costs are not zero.',
 '',
 '## Reproducibility and audit','',
 'Re-run the original frozen analysis using `python analysis.py --manifest active-manifest.json --rows cleaned-coded.jsonl --out tables`. The coded file hash precedes unblinding; report tables trace to the archived raw session packages and generation IDs.',
 '', 'This report is produced only from available evidence. Any uncollected result remains marked unavailable.']
(final/'REPORT.md').write_text('\n'.join(lines)+'\n')
for f in sorted(final.rglob('*')):
 if f.is_file() and f.name!='SHA256SUMS.txt':pass
records=''.join(hashlib.sha256(f.read_bytes()).hexdigest()+'  '+str(f.relative_to(final))+'\n' for f in sorted(final.rglob('*')) if f.is_file() and f.name!='SHA256SUMS.txt')
(final/'SHA256SUMS.txt').write_text(records)
