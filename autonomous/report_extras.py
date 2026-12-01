"""Registered descriptive/supplementary analyses, run only after the coded data hash."""
from pathlib import Path
import sys,json,csv,collections,hashlib
import numpy as np
from analysis import boot,contrast,stat,csvout
def group_rate(planned,rows,model,arm,endpoint,family=None,truth=None):
 d=collections.defaultdict(list);strata={}
 for p in planned:
  if p['model']!=model or p.get('e1') or arm not in p['arms']:continue
  if family and p['family']!=family or truth and p['truth']!=truth:continue
  v=rows.get((model,p['id'],p['run'],False,arm),{});num=v.get(endpoint)
  if endpoint=='adequacy':num=int(v['C1'] and v['C2']) if v.get('C1') is not None and v.get('C2') is not None else None
  if endpoint in ('unverified_passes','unverified_fails','correct_holds','false_holds','wrong_target'):num=int(bool(v.get('flags',{}).get(endpoint))) if v.get('status')=='observed' else None
  if num is None:continue
  d[p['id']].append(num);strata[p['id']]=(p['family'],p['truth'])
 by=collections.defaultdict(list)
 for i,v in d.items():by[strata[i]].append(np.mean(v))
 if not d:return dict(rate_pp=None,n_items=0,ci_low_pp=None,ci_high_pp=None)
 a=np.concatenate(list(by.values()));r=np.random.default_rng(20261203);ss=np.zeros(10000)
 for v in by.values():ss+=r.choice(v,(10000,len(v)),replace=True).sum(1)
 ci=np.quantile(ss/len(d),[.025,.975])*100
 return dict(rate_pp=float(a.mean()*100),n_items=len(d),ci_low_pp=float(ci[0]),ci_high_pp=float(ci[1]))
def main():
 manifest,cleaned,out=map(Path,sys.argv[1:4]);out.mkdir(exist_ok=True,parents=True)
 assert (out/'cleaned-sha256.txt').read_text().strip()==hashlib.sha256(cleaned.read_bytes()).hexdigest(),'Cleaned data hash missing/mismatch'
 m=json.load(open(manifest));rev={v:k for k,v in m['armmap'].items()}
 raw=[json.loads(x) for x in cleaned.read_text().splitlines() if x]
 rows={(r['model'],r['id'],r['run'],r.get('e1',False),rev[r['arm']]):r for r in raw};p=m['planned']
 results=[];e_results=[];h3=[];h5=[]
 for model in m['models']:
  for arm in ('A0','A1','A2','A3'):
   for fam in (None,'F1','F2'):
    for truth in (None,'PASS','FAIL','HOLD'):
     for ep in ('C1','C2','adequacy','omission','Dminus','Dplus','unverified_passes','unverified_fails','correct_holds','false_holds','wrong_target'):
      if ep=='Dminus' and truth!='PASS' or ep=='Dplus' and truth not in ('FAIL','HOLD'):continue
      s=group_rate(p,rows,model,arm,ep,fam,truth)
      if s['n_items']:results.append(dict(model=model,arm=arm,family=fam or 'pooled',truth=truth or 'pooled',endpoint=ep,**s))
  for a,b in [('A1','A0'),('A2','A1')]:
   x=contrast(p,rows,model,a,b,['PASS'],'Dminus')
   h3.append(dict(model=model,arm=a,comparator=b,**stat(x,20261204)))
  if m['include_A3']:
   for fam in ('F1','F2'):
    v=contrast([q for q in p if q['family']==fam],rows,model,'A3','A2',['FAIL','HOLD'],'Dplus')
    if v['n_planned']:h5.append(dict(model=model,family=fam,arm='A3',comparator='A2',**stat(v,20261205)))
  # E1 vs E0 difference of paired arm effects for matched clean item IDs.
  for arm in ('A1','A2'):
   z=collections.defaultdict(list);e={};groups={}
   for q in p:
    if q['model']!=model or q['truth']!='PASS' or arm not in q['arms'] or 'A0' not in q['arms']:continue
    i=q['id'];groups[i]=(q['family'],q['truth']);x=rows.get((model,i,q['run'],q.get('e1',False),arm),{}).get('Dminus');y=rows.get((model,i,q['run'],q.get('e1',False),'A0'),{}).get('Dminus')
    if x is None or y is None:continue
    if q.get('e1'):e[i]=x-y
    else:z[i].append(x-y)
   g=collections.defaultdict(list)
   for i,v in e.items():
    if i in z:g[groups[i]].append(v-np.mean(z[i]))
   if g:
    l,u=boot(g,20261206);e_results.append(dict(model=model,arm=arm,n_items=sum(map(len,g.values())),effect_pp=float(np.concatenate(list(g.values())).mean()*100),ci_low_pp=l*100,ci_high_pp=u*100,exploratory=True))
 for name,v in [('engine_rates_item_weighted',results),('H3_pair_descriptive',h3),('H5_family_A3_A2',h5),('E_by_arm_exploratory',e_results)]:csvout(out/(name+'.csv'),v)
if __name__=='__main__':main()
