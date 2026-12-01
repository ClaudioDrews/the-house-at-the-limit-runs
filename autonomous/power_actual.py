"""Recompute design power using the published generator and frozen analysis tests."""
import argparse,importlib.util,json
from pathlib import Path
import numpy as np
from analysis import paired_p,holm,tost,welch
def run(reference,stats,design,seed=20261202,n=1000):
 spec=importlib.util.spec_from_file_location('reference',reference);ref=importlib.util.module_from_spec(spec);spec.loader.exec_module(ref)
 ids=design['models'];ref.MODELS=len(ids);nr=design['reps'];a3=design['include_A3'];rng=np.random.default_rng(seed)
 rates={m['model']:m for m in stats};out=[]
 if not ids:return []
 for scenario in ('calibrated','baseline_02','baseline_05','calibrated_high_variance','calibrated_heterogeneity','calibrated_mixed_error'):
  base=np.array([np.clip(rates[i].get('baseline_Dminus',.05),.001,.89) for i in ids]) if scenario.startswith('calibrated') else np.full(len(ids),.02 if scenario=='baseline_02' else .05)
  non=np.array([np.clip(rates[i].get('baseline_Dplus',.05),.001,.89) for i in ids]) if scenario.startswith('calibrated') else base
  for effect in (0,.05,.1):
   total=np.zeros((3,len(ids)));eq=np.zeros((2,len(ids)));dd=np.zeros((2,len(ids)));fw=0
   eff=np.full(len(ids),effect);
   if scenario=='calibrated_heterogeneity':eff[0]=0
   opp=eff/2 if scenario=='calibrated_mixed_error' else np.zeros(len(ids))
   isd,rsd=(1.5,1.) if scenario=='calibrated_high_variance' else (1.,.5)
   for j in range(0,n,100):
    b=min(100,n-j)
    x=ref.generate(rng,b,design.get('clean',100),nr,[base,np.minimum(base+eff,.999),np.minimum(base+eff,.999)],isd,rsd)
    z=ref.generate(rng,b,design.get('nonclean',50),nr,[non,np.minimum(non+opp,.999),np.minimum(non+opp,.999)]+([np.minimum(non+eff,.999)] if a3 else []),isd,rsd)
    d1=(x[1]-x[0]).mean(-1);d2=(x[2]-x[0]).mean(-1)
    ps=[paired_p(d2),paired_p(d1)]
    if a3:ps.append(np.maximum(paired_p((z[3]-z[0]).mean(-1)),paired_p((z[3]-z[2]).mean(-1))))
    h=holm(np.stack(ps,axis=1).reshape(b,-1))<=.05;fw+=h.any(axis=1).sum()
    total[:len(ps)]+=h.reshape(b,len(ps),len(ids)).sum(0)
    q1=(z[1]-z[0]).mean(-1);q2=(z[2]-z[0]).mean(-1)
    dd+=(holm(np.stack([welch(d1,q1),welch(d2,q2)],axis=1).reshape(b,-1))<=.05).reshape(b,2,len(ids)).sum(0)
    eq+=(holm(np.stack([tost(d1),tost(d2)],axis=1).reshape(b,-1))<=.05).reshape(b,2,len(ids)).sum(0)
   for i,m in enumerate(ids):out.append(dict(model=m,scenario=scenario,effect=effect,baseline_Dminus=float(base[i]),baseline_Dplus=float(non[i]),simulations=n,H1=total[0,i]/n,H2=total[1,i]/n,H5=total[2,i]/n if a3 else None,H2D_A1=dd[0,i]/n,H2D_A2=dd[1,i]/n,H4_A1=eq[0,i]/n,H4_A2=eq[1,i]/n,true_effect=float(eff[i]),opposing_effect=float(opp[i]),item_sd=isd,run_sd=rsd,any_rejection=fw/n))
 return out
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('reference');p.add_argument('calibration');p.add_argument('output');a=p.parse_args();v=json.load(open(a.calibration));d=run(a.reference,v['stats'],v['design']);Path(a.output).write_text(json.dumps(d,indent=2)+'\n')
