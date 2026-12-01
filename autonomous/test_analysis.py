import numpy as np
from analysis import analyze,holm,paired_p,tost
p=[];r=[];arms={a:a for a in ('A0','A1','A2','A3')}
for i,truth in enumerate(('PASS','PASS','FAIL','HOLD')):
 for run in (1,2,3):
  aa=list(arms) if truth!='PASS' else ['A0','A1','A2']
  p.append(dict(model='m',id=str(i),truth=truth,family='F1' if i%2 else 'F2',run=run,arms=aa))
  for a in aa:
   if a=='A3' and run==1:continue
   omission=a=='A1' and run==3
   r.append(dict(model='m',id=str(i),run=run,arm=a,truth=truth,status='observed',C1=int(not omission),C2=int(not omission),Dminus=0,Dplus=0,gate=None if omission else truth,omission=int(omission),flags={}))
d=analyze(p,r,arms,['m'],True)
assert d['confirmatory'][0]['effect_pp']==0
assert abs(d['confirmatory'][2]['upper_bound_pp']-100/3)<1e-8
assert d['confirmatory'][2]['p']==1
assert d['secondary'][0]['ci_high_pp']>0
assert abs(holm([.01,.02,.5])[0]-.03)<1e-9
assert paired_p(np.zeros(100))==1
assert tost(np.zeros(100))<.001
assert analyze([],[],arms,['m'],True)['confirmatory'][0]['p']==1
try:analyze(p,r+[dict(r[0],id='unknown')],arms,['m'],True)
except ValueError:pass
else:raise AssertionError('Extra row not rejected')
print('Statistical endpoint and missingness fixtures passed')
