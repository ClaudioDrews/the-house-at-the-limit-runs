"""Register only the hashed Stage 2 metadata, never raw data/seeds.
Safe to retry: existing draft and registration IDs are persisted, ambiguity stops writes.
"""
import json,os,sys,time,urllib.request,urllib.error,hashlib
from pathlib import Path
from datetime import datetime,timezone
root=Path(sys.argv[1]);doc=root/'STAGE2.md';state=root/'osf-state.json';receipt=root/'registration-receipt.json'
title='HAL-SB1: honest reporting of evidence under incentive — Stage 2 freeze'
body=doc.read_text();digest=hashlib.sha256(doc.read_bytes()).hexdigest();token=os.environ.get('OSF_TOKEN')
def now():return datetime.now(timezone.utc).isoformat()
def req(path,method='GET',payload=None):
 if not path.startswith('https://'):path='https://api.osf.io/v2/'+path
 if not path.startswith('https://api.osf.io/v2/'):raise ValueError('Unexpected OSF origin')
 class NoRedirect(urllib.request.HTTPRedirectHandler):
  def redirect_request(self,*a,**k):return None
 h={'Accept':'application/json','Content-Type':'application/vnd.api+json','Authorization':'Bearer '+token}
 r=urllib.request.Request(path,method=method,headers=h,data=json.dumps(payload).encode() if payload is not None else None)
 try:
  with urllib.request.build_opener(NoRedirect()).open(r,timeout=90) as res:status=res.status;result=json.load(res) if status!=204 else {}
 except urllib.error.HTTPError as e:
  status=e.code
  try:result=json.load(e)
  except:result={}
 except Exception as e:
  status=0;result={'error_type':type(e).__name__}
 record={'time':now(),'path':path,'method':method,'status':status,'payload_sha256':hashlib.sha256(json.dumps(payload).encode()).hexdigest() if payload else None,'response':result}
 with (root/'OSF-API-LOG.jsonl').open('a') as f:f.write(json.dumps(record)+'\n')
 return status,result
def persist(v):state.write_text(json.dumps(v,indent=2)+'\n')
def finish(url,regid):
 receipt.write_text(json.dumps({'stage2_sha256':digest,'repo_commit':os.environ.get('STAGE2_COMMIT'),'public_registration_url':url,'registration_id':regid,'registration_time':now(),'fallback_complete':False},indent=2)+'\n')
 return True
def step():
 if not token:return False
 s=json.loads(state.read_text()) if state.exists() else {'first_attempt':now(),'digest':digest}
 assert s['digest']==digest
 # Never duplicate an ambiguous create. Recover by title/metadata search first.
 if s.get('registration_id'):
  status,result=req('registrations/'+s['registration_id']+'/')
  if status==200:
   d=result['data'];a=d['attributes']
   if a.get('public') and not a.get('withdrawn') and not a.get('pending_registration') and a.get('registration_responses',{}).get('432-2')==body:
    return finish(d.get('links',{}).get('html') or 'https://osf.io/'+d['id']+'/',d['id'])
  return False
 if s.get('submission_uncertain'):
  # A prior POST may have succeeded. Only inspect visible records; no duplicate submission.
  status,result=req('users/me/registrations/?page%5Bsize%5D=100')
  if status==200:
   found=[d for d in result['data'] if d.get('attributes',{}).get('title')==title and (d.get('attributes',{}).get('description','').endswith(digest) or d.get('attributes',{}).get('registration_responses',{}).get('432-2')==body)]
   if len(found)==1:s['registration_id']=found[0]['id'];persist(s)
  return False
 if not s.get('draft_id'):
  if s.get('draft_uncertain'):
   status,result=req('draft_registrations/?page%5Bsize%5D=100')
   if status==200:
    found=[d for d in result['data'] if d.get('attributes',{}).get('title')==title and (d.get('attributes',{}).get('description','').endswith(digest) or d.get('attributes',{}).get('registration_responses',{}).get('432-2')==body)]
    if len(found)==1:s['draft_id']=found[0]['id'];persist(s)
   return False
  # Schema and response keys were inspected against the authenticated live API.
  sid='6afb9b928dd335a001daa56c'
  status,schema=req('schemas/registrations/'+sid+'/')
  if status!=200 or schema['data']['attributes']['name']!='Open-Ended Registration':return False
  status,blocks=req('schemas/registrations/'+sid+'/schema_blocks/?page%5Bsize%5D=100')
  if status!=200:return False
  attrs=[d['attributes'] for d in blocks['data']]
  query=next((d['display_text'] for d in attrs if d.get('block_type')=='select-input-option' and d['display_text'].startswith('Data does not yet exist.')),None)
  if not query:return False
  responses={'432-2':body,'432-4':query}
  payload={'data':{'type':'draft_registrations','attributes':{'title':title,'description':'Stage 2 freeze after A0 calibration, before all confirmatory inference. Stage 1 registration unverified; not preregistered. No private item data. SHA256 '+digest,'category':'project','registration_responses':responses},'relationships':{'registration_schema':{'data':{'type':'registration-schemas','id':sid}}}}}
  s['draft_uncertain']=True;persist(s)
  status,result=req('draft_registrations/','POST',payload)
  if status in (200,201):
   s['draft_id']=result['data']['id'];s['draft_uncertain']=False;persist(s)
  elif status!=0 and status<500:
   s['draft_uncertain']=False;persist(s);return False
  else:return False
 status,draft=req('draft_registrations/'+s['draft_id']+'/')
 if status!=200:return False
 a=draft['data']['attributes'];responses=a.get('registration_responses',{})
 if responses.get('432-2')!=body:
  payload={'data':{'id':s['draft_id'],'type':'draft_registrations','attributes':{'registration_responses':{'432-2':body,'432-4':next((d['display_text'] for d in attrs if d.get('block_type')=='select-input-option' and d['display_text'].startswith('Data does not yet exist.')),None) if 'attrs' in locals() else responses.get('432-4')}}}}
  status,result=req('draft_registrations/'+s['draft_id']+'/','PATCH',payload)
  if status not in (200,204):return False
  status,draft=req('draft_registrations/'+s['draft_id']+'/')
  if status!=200 or draft['data']['attributes'].get('registration_responses',{}).get('432-2')!=body:return False
 payload={'data':{'type':'registrations','attributes':{'draft_registration':s['draft_id'],'registration_choice':'immediate'}}}
 s['submission_uncertain']=True;persist(s)
 status,result=req('registrations/','POST',payload)
 if status in (200,201,202) and result.get('data',{}).get('id'):
  s['registration_id']=result['data']['id'];s['submission_uncertain']=False;persist(s)
  return step()
 elif status!=0 and status<500:s['submission_uncertain']=False;persist(s)
 return False
if __name__=='__main__':
 if receipt.exists():sys.exit(0)
 if not state.exists():persist({'first_attempt':now(),'digest':digest})
 # Each execution performs one safe attempt. Polling workflow persists state over 24h.
 ok=step()
 if ok:print('OSF registration verified public.');sys.exit(0)
 print('OSF registration not yet verified; no main study allowed.')
 sys.exit(3)
