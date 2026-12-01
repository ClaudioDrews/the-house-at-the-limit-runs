"""Read-only introspection of OSF Stage 2 creation schema."""
import urllib.request,urllib.error,json,os,pathlib
out=pathlib.Path("osf-inspection");out.mkdir(exist_ok=True);token=os.environ.get("OSF_TOKEN")
assert token
def req(path,method="GET"):
 u="https://api.osf.io/v2/"+path
 class NoRedirect(urllib.request.HTTPRedirectHandler):
  def redirect_request(self,*a,**k):return None
 try:
  with urllib.request.build_opener(NoRedirect).open(urllib.request.Request(u,method=method,headers={"Authorization":"Bearer "+token,"Accept":"application/json","Content-Type":"application/vnd.api+json"}),timeout=45) as r:return {"status":r.status,"data":json.load(r)}
 except urllib.error.HTTPError as e:
  try:d=json.load(e)
  except:d={}
  return {"status":e.code,"data":d}
 except Exception as e:return {"error":type(e).__name__}
def save(name,d):(out/name).write_text(json.dumps(d,indent=2)+"\n")
for p in ["draft_registrations/","registrations/","nodes/","schemas/registrations/"]:
 save(p.replace("/","-")+"options.json",req(p,"OPTIONS"))
schemas=req("schemas/registrations/?page%5Bsize%5D=100")
save("schemas.json",schemas)
if schemas.get("status")==200:
 for s in schemas["data"]["data"]:
  if "open-ended" in s.get("attributes",{}).get("name","").lower():
   id=s["id"];save("open-ended-schema.json",req("schemas/registrations/"+id+"/"));save("open-ended-blocks.json",req("schemas/registrations/"+id+"/schema_blocks/?page%5Bsize%5D=100"))
print("Read-only schema inspection; no registrations created.")
