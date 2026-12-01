"""Reconcile first calibration generation without making any completion request."""
import os,urllib.request,urllib.error,json,pathlib
p=pathlib.Path("reconcile");p.mkdir(exist_ok=True)
token=os.environ["OPENROUTER_API_KEY"]
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*a,**k):return None
ids=["gen-1796100890-8OBjM1LqsDtidUUbMjH1"]
for name,path in [("generation","generation?id="+ids[0]),("key","key")]:
 req=urllib.request.Request("https://openrouter.ai/api/v1/"+path,headers={"Authorization":"Bearer "+token,"Accept":"application/json"})
 try:
  with urllib.request.build_opener(NoRedirect()).open(req,timeout=60) as r:d={"status":r.status,"data":json.load(r)}
 except urllib.error.HTTPError as e:
  try:body=json.load(e)
  except:body={}
  d={"status":e.code,"data":body}
 if name=="key":
  d={"status":d["status"],"data":{x:d.get("data",{}).get("data",{}).get(x) for x in ["limit","limit_remaining","usage"]}}
 (p/(name+".json")).write_text(json.dumps(d,indent=2)+"\n")
 print(name,"HTTP",d["status"])
