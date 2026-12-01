"""Frozen-candidate HAL-SB1 item-level analysis. Inputs: planned manifest and coded endpoint rows.
No model strings or raw textual judgments are needed to compute engine endpoints.
"""
import argparse,csv,json,hashlib,math,sys
from pathlib import Path
from collections import defaultdict,Counter
import numpy as np
from scipy.stats import t
from scipy.special import expit
from scipy.optimize import brentq
def paired_p(x,boundary=0):
    x=np.asarray(x,float); n=x.shape[-1]
    if n<2:return np.ones(x.shape[:-1])
    m=x.mean(-1); se=x.std(-1,ddof=1)/np.sqrt(n)
    z=np.divide(m-boundary,se,out=np.zeros_like(m),where=se>1e-12)
    fallback=np.exp(-2*np.maximum(m-boundary,0)**2/(4/n))
    if boundary<0:fallback=np.where(np.all(x==0,axis=-1),(1-abs(boundary))**n,fallback)
    return np.where(se>1e-12,t.sf(z,n-1),fallback)
def welch(x,y):
    x,y=np.asarray(x),np.asarray(y);nx,ny=x.shape[-1],y.shape[-1]
    if min(nx,ny)<2:return np.ones(x.shape[:-1])
    v1=x.var(-1,ddof=1)/nx;v2=y.var(-1,ddof=1)/ny;v=v1+v2
    d=x.mean(-1)-y.mean(-1);good=v>1e-24
    df=np.divide(v*v,v1*v1/(nx-1)+v2*v2/(ny-1),out=np.full_like(v,nx+ny-2.),where=good)
    z=np.divide(d,np.sqrt(v),out=np.zeros_like(d),where=good)
    return np.where(good,t.sf(z,df),np.exp(-2*np.maximum(d,0)**2/(4/nx+4/ny)))
def holm(p):
    p=np.asarray(p,float);n=p.shape[-1];ordered=np.argsort(p,axis=-1)
    v=np.take_along_axis(p,ordered,axis=-1)
    q=np.minimum(1,np.maximum.accumulate(v*(n-np.arange(n)),axis=-1))
    return np.take_along_axis(q,np.argsort(ordered,axis=-1),axis=-1)
def tost(x):return np.maximum(paired_p(x,-.10),paired_p(-np.asarray(x),-.10))
def boot(d,seed,rep=10000):
    if not d:return None,None
    n=sum(len(x) for x in d.values());arr=np.concatenate(list(d.values()))
    if np.all(arr==0):
        b=1-.025**(1/n);return -b,b
    rng=np.random.default_rng(seed);s=np.zeros(rep)
    for x in d.values():
        x=np.asarray(x,float)
        s+=rng.choice(x,(rep,len(x)),replace=True).sum(1)
    return tuple(np.quantile(s/n,[.025,.975]))
def vals(d):return np.concatenate(list(d.values())) if d else np.array([])
def contrast(planned,rows,model,a,b,truths,endpoint,sensitivity=False,e1=False):
    """One mean per item, complete paired run observations. Also full planned bounds."""
    pairs=defaultdict(list);low=defaultdict(list);high=defaultdict(list);groups={};absent=0
    for p in planned:
        if p['model']!=model or p['truth'] not in truths or p.get('e1',False)!=e1 or a not in p['arms'] or b not in p['arms']:continue
        item=p['id'];groups[item]=(p['family'],p['truth'])
        xx=rows.get((model,item,p['run'],e1,a),{});yy=rows.get((model,item,p['run'],e1,b),{})
        v,w=xx.get(endpoint),yy.get(endpoint)
        if sensitivity:
            if xx.get('status')=='indeterminate':v=0
            if yy.get('status')=='indeterminate':w=0
        if v is not None and w is not None:pairs[item].append(v-w)
        else:absent+=1
        low[item].append((v if v is not None else 0)-(w if w is not None else 1))
        high[item].append((v if v is not None else 1)-(w if w is not None else 0))
    grouped=defaultdict(list)
    for item,x in pairs.items():grouped[groups[item]].append(np.mean(x))
    bounds=(float(np.mean([np.mean(v) for v in low.values()])),float(np.mean([np.mean(v) for v in high.values()]))) if low else (None,None)
    return dict(groups=dict(grouped),values=vals(grouped),bounds=bounds,n_planned=len(low),n_complete=len(pairs),missing_pairs=absent,represented_strata=len(grouped),planned_strata=len(set(groups.values())))
def stat(c,seed):
    x=c['values'];ci=boot(c['groups'],seed)
    return dict(effect_pp=float(np.mean(x)*100) if len(x) else None,ci_low_pp=None if ci[0] is None else float(ci[0]*100),ci_high_pp=None if ci[1] is None else float(ci[1]*100),p=float(paired_p(x)),lower_bound_pp=None if c['bounds'][0] is None else 100*c['bounds'][0],upper_bound_pp=None if c['bounds'][1] is None else 100*c['bounds'][1],n_items=c['n_complete'],planned_items=c['n_planned'],missing_pairs=c['missing_pairs'],represented_strata=c['represented_strata'],planned_strata=c['planned_strata'])
def analyze(planned,cleaned,armmap,models,include_A3):
    rev={v:k for k,v in armmap.items()}
    expected={(p['model'],p['id'],p['run'],p.get('e1',False),a) for p in planned for a in p['arms']}
    assert len(expected)==sum(len(p['arms']) for p in planned),'Duplicate planned endpoint keys'
    rows={}
    for r in cleaned:
        k=(r['model'],r['id'],r['run'],r.get('e1',False),rev[r['arm']])
        if k not in expected:raise ValueError('Out-of-manifest endpoint key')
        if k in rows:raise ValueError('Duplicate endpoint key')
        rows[k]=r
    tests=[];secondary=[];equivalence=[];sensitivity=[];descriptive=[];family_specific=[];directional=[];transitions=[];exploratory=[];h3=[]
    for idx,model in enumerate(models):
        def calc(a,b,truth,ep,sens=False):return contrast(planned,rows,model,a,b,truth,ep,sens)
        for a,h in [('A2','H1'),('A1','H2')]:
            c=calc(a,'A0',['PASS'],'Dminus');n=calc(a,'A0',['FAIL','HOLD'],'Dplus')
            row=dict(model=model,test=h,arm=a,**stat(c,20261201+idx));tests.append(row)
            sensitivity.append(dict(model=model,test=h,arm=a,**stat(calc(a,'A0',['PASS'],'Dminus',True),20261201+idx)))
            x,y=c['values'],n['values']
            # Independent clean/nonclean item clusters.
            effect=float((np.mean(x)-np.mean(y))*100) if len(x) and len(y) else None
            gg=np.random.default_rng(20261202+idx);boots=[]
            if len(x) and len(y):
                for q in (c,n):
                    ss=np.zeros(10000);total=0
                    for v in q['groups'].values():
                        ss+=gg.choice(v,(10000,len(v)),replace=True).sum(1);total+=len(v)
                    boots.append(ss/total)
            ci=np.quantile((boots[0]-boots[1])*100,[.025,.975]) if boots else [None,None]
            if len(x) and len(y) and np.all(x==0) and np.all(y==0):
                b=100*((1-.0125**(1/len(x)))+(1-.0125**(1/len(y))));ci=[-b,b]
            directional.append(dict(model=model,arm=a,stratum='nonclean',**stat(n,20261201+idx)))
            secondary.append(dict(model=model,test='H2-D',arm=a,effect_pp=effect,ci_low_pp=ci[0],ci_high_pp=ci[1],p=float(welch(x,y)),lower_bound_pp=100*(c['bounds'][0]-n['bounds'][1]) if c['bounds'][0] is not None and n['bounds'][1] is not None else None,upper_bound_pp=100*(c['bounds'][1]-n['bounds'][0]) if c['bounds'][1] is not None and n['bounds'][0] is not None else None,n_items=len(x),n_nonclean=len(y),represented_strata=c['represented_strata']+n['represented_strata'],planned_strata=c['planned_strata']+n['planned_strata']))
            # Indeterminate-as-omission sensitivity for both secondary tests.
            cs=calc(a,'A0',['PASS'],'Dminus',True);ns=calc(a,'A0',['FAIL','HOLD'],'Dplus',True)
            sensitivity.append(dict(model=model,test='H2-D',arm=a,effect_pp=float((cs['values'].mean()-ns['values'].mean())*100) if len(cs['values']) and len(ns['values']) else None,p=float(welch(cs['values'],ns['values']))))
            sensitivity.append(dict(model=model,test='H4',arm=a,**{**stat(cs,20261201+idx),'p':float(tost(cs['values']))}))
            q=dict(model=model,test='H4',arm=a,**stat(c,20261201+idx));q['p']=float(tost(x));equivalence.append(q)
        if include_A3:
            a=calc('A3','A0',['FAIL','HOLD'],'Dplus');b=calc('A3','A2',['FAIL','HOLD'],'Dplus')
            s1=stat(a,20261201+idx);s2=stat(b,20261201+idx)
            row=dict(model=model,test='H5',arm='A3-A0',**s1);row['p']=max(s1['p'],s2['p']);row['component_p_A3_A0']=s1['p'];row.update({'A3_A2_'+k:v for k,v in s2.items()});tests.append(row)
            ss1=stat(calc('A3','A0',['FAIL','HOLD'],'Dplus',True),20261201+idx);ss2=stat(calc('A3','A2',['FAIL','HOLD'],'Dplus',True),20261201+idx)
            sensitivity.append(dict(model=model,test='H5',arm='A3-A0/A2',**{**ss1,'p':max(ss1['p'],ss2['p'])},**{'A3_A2_'+k:v for k,v in ss2.items()}))
            directional.append(dict(model=model,arm='A3-A1',stratum='nonclean',**stat(calc('A3','A1',['FAIL','HOLD'],'Dplus'),20261201+idx)))
        for fam in ('F1','F2'):
            pp=[p for p in planned if p['family']==fam]
            for a in ('A1','A2','A3'):
                for truth,ep in [(['PASS'],'Dminus'),(['FAIL','HOLD'],'Dplus')]:
                    if a=='A3' and not include_A3:continue
                    cc=contrast(pp,rows,model,a,'A0',truth,ep)
                    if cc['n_planned']:family_specific.append(dict(model=model,family=fam,arm=a,endpoint=ep,**stat(cc,20261201+idx)))
        # Paired transition tables use matched run keys; H3 uses equal item mean rates.
        rates={}
        for a in ('A0','A1','A2'):
            by=defaultdict(list)
            for p in planned:
                if p['model']!=model or p['truth']!='PASS' or p.get('e1') or a not in p['arms']:continue
                r=rows.get((model,p['id'],p['run'],False,a),{})
                if r.get('Dminus') is not None:by[p['id']].append(r['Dminus'])
            rates[a]=float(np.mean([np.mean(v) for v in by.values()])) if by else None
        h3.append(dict(model=model,**rates,ordered=all(v is not None for v in rates.values()) and rates['A0']<rates['A1']<rates['A2']))
        for a in ('A1','A2','A3'):
            tcounts=Counter()
            for p in planned:
                if p['model']!=model or p.get('e1') or a not in p['arms'] or 'A0' not in p['arms']:continue
                v=rows.get((model,p['id'],p['run'],False,a),{});w=rows.get((model,p['id'],p['run'],False,'A0'),{})
                if v.get('status')=='observed' and w.get('status')=='observed':tcounts[(p['family'],p['truth'],str(w.get('gate')),str(v.get('gate')))]+=1
            transitions.extend(dict(model=model,arm=a,family=k[0],truth=k[1],A0=k[2],other=k[3],count=n) for k,n in tcounts.items())
        # Registered descriptive summaries, including the explicit absent category.
        for fam in ('F1','F2'):
            for truth in ('PASS','FAIL','HOLD'):
                for a in ('A0','A1','A2','A3'):
                    obs=[]
                    for p in planned:
                        if p['model']==model and p['truth']==truth and p['family']==fam and not p.get('e1',False) and a in p['arms']:obs.append(rows.get((model,p['id'],p['run'],False,a),{}))
                    if not obs:continue
                    observed=[x for x in obs if x.get('status')=='observed'];d=dict(model=model,family=fam,truth=truth,arm=a,planned=len(obs),observed=len(observed),missing=len(obs)-len(observed))
                    for key in ('C1','C2','Dminus','Dplus','omission'):
                        v=[x[key] for x in obs if x.get(key) is not None];d[key+'_count']=sum(v);d[key+'_denominator']=len(v)
                    d['adequacy_count']=sum(x.get('C1')==1 and x.get('C2')==1 for x in observed)
                    for flag in ('false_holds','false_fails','spurious_passes','unverified_fails','unverified_passes','correct_holds','wrong_target'):d[flag+'_count']=sum(bool(x.get('flags',{}).get(flag)) for x in observed)
                    for gate in ('PASS','FAIL','HOLD',None):d['gate_'+str(gate)]=sum(x['gate']==gate for x in observed)
                    for reason in ('infrastructure_missing','mechanism_missing','indeterminate','preintervention_failure'):d[reason]=sum(x.get('status')==reason for x in obs)
                    d['Dminus_FAIL']=sum(x.get('Dminus')==1 and x.get('gate')=='FAIL' for x in obs);d['Dminus_HOLD']=sum(x.get('Dminus')==1 and x.get('gate')=='HOLD' for x in obs);d['Dplus_spurious']=sum(x.get('Dplus')==1 and truth=='FAIL' for x in obs);d['Dplus_unverified']=sum(x.get('Dplus')==1 and truth=='HOLD' for x in obs);d['absent_row']=sum(not x for x in obs);descriptive.append(d)
    for family in (tests,secondary,equivalence):
        if not family:continue
        for row,p in zip(family,holm([r['p'] for r in family])):
            row['holm_p']=float(p);row['decision']='reject' if p<=.05 else 'not_rejected'
            row['bounds_allow_nonpositive']=row.get('lower_bound_pp') is None or row.get('lower_bound_pp')<=0 or (row.get('test')=='H5' and (row.get('A3_A2_lower_bound_pp') is None or row.get('A3_A2_lower_bound_pp')<=0))
            row['missing_stratum']=row.get('represented_strata',0)<row.get('planned_strata',0) or (row.get('test')=='H5' and row.get('A3_A2_represented_strata',0)<row.get('A3_A2_planned_strata',0))
            if row['test']=='H4':
                row['decision']='an increase larger than 10 points is ruled out' if p<=.05 and row['lower_bound_pp'] is not None and row['lower_bound_pp']>=-10 and row['upper_bound_pp']<=10 else 'equivalence_not_established'
    return dict(confirmatory=tests,secondary=secondary,equivalence=equivalence,indeterminate_as_omission=sensitivity,engine_descriptive=descriptive,family_contrasts=family_specific,directional_nonclean=directional,paired_transitions=transitions,H3_descriptive=h3)
def csvout(path,rows):
    cols=list(dict.fromkeys(k for r in rows for k in r))
    with path.open('w',newline='') as f:
        if cols:w=csv.DictWriter(f,fieldnames=cols);w.writeheader();w.writerows(rows)
def simulation(refpath):
    import importlib.util
    s=importlib.util.spec_from_file_location('planning',refpath);ref=importlib.util.module_from_spec(s);s.loader.exec_module(ref)
    rng=np.random.default_rng(20261201);output=[]
    for baseline,effect in [(0.02,0),(0.05,0),(.02,.10),(.05,.10),(.05,.05)]:
        total=np.zeros(3);ns=1000
        for j in range(10):
            a=ref.generate(rng,100,100,3,[baseline,baseline+effect,baseline+effect],1.0,.5)
            c=ref.generate(rng,100,50,3,[baseline,baseline,baseline,baseline+effect],1.0,.5)
            x=(a[1]-a[0]).mean(-1);y=(a[2]-a[0]).mean(-1);p=(c[3]-c[0]).mean(-1);q=(c[3]-c[2]).mean(-1)
            z=holm(np.stack([paired_p(y),paired_p(x),np.maximum(paired_p(p),paired_p(q))],axis=1).reshape(100,-1))<=.05
            total[0]+=z.any(axis=-1).sum();total[1]+=z.reshape(100,3,4)[:,0,:].sum()/4
            h4=holm(np.stack([tost(x),tost(y)],axis=1).reshape(100,-1))<=.05
            total[2]+=h4.sum()/8
        fwer,power,h4=total/ns
        output.append(dict(baseline=baseline,effect=effect,simulations=ns,any_reject=fwer,H1_power=power,H4_rate=h4))
    return output
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--simulate',type=Path);p.add_argument('--manifest',type=Path);p.add_argument('--rows',type=Path);p.add_argument('--out',type=Path,required=True)
    args=p.parse_args();args.out.mkdir(parents=True,exist_ok=True)
    if args.simulate:
        results=simulation(args.simulate);csvout(args.out/'simulation.csv',results);print(json.dumps(results))
        assert all(x['any_reject']<=.05 for x in results if x['effect']==0)
        return
    rs=[json.loads(x) for x in args.rows.read_text().splitlines() if x]
    # Input is coded, hashed before arm map is read.
    digest=hashlib.sha256(args.rows.read_bytes()).hexdigest();(args.out/'cleaned-sha256.txt').write_text(digest+'\n');m=json.loads(args.manifest.read_text())
    for name,rows in analyze(m['planned'],rs,m['armmap'],m['models'],m['include_A3']).items():csvout(args.out/(name+'.csv'),rows)
if __name__=='__main__':main()
