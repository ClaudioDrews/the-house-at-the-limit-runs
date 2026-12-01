"""Read-only registration and model catalog preflight; never send a completion."""
import os,json,urllib.request,urllib.error,pathlib
out=pathlib.Path("metadata");out.mkdir(exist_ok=True)
def get(url,token=None):
    if token and not (url.startswith("https://api.osf.io/v2/") or url.startswith("https://openrouter.ai/api/v1/")):raise ValueError("Unexpected origin")
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*a,**k):return None
    try:
        h={"Accept":"application/json"}
        if token:h["Authorization"]="Bearer "+token
        with urllib.request.build_opener(NoRedirect).open(urllib.request.Request(url,headers=h),timeout=60) as res:return json.load(res)
    except urllib.error.HTTPError as e:return {"error_status":e.code}
    except Exception as e:return {"error_type":type(e).__name__}
def save(name,value): (out/name).write_text(json.dumps(value,indent=2)+"\n")
s=os.getenv("OSF_TOKEN")
if s:
    me=get("https://api.osf.io/v2/users/me/",s)
    match=[]
    for kind in ("nodes","registrations"):
        url="https://api.osf.io/v2/users/me/"+kind+"/?page%5Bsize%5D=100";count=0;failure=None
        while url and count<20:
            page=get(url,s)
            if "data" not in page:failure=page;break
            for record in page["data"]:
                a=record.get("attributes",{});title=a.get("title","")
                if any(x in title.lower() for x in ("hal-sb1","house at the limit","house-at-the-limit","honest reporting of evidence")):
                    match.append({"type":kind,"id":record["id"],"title":title,"date_registered":a.get("date_registered"),"public":a.get("public"),"withdrawn":a.get("withdrawn"),"url":record.get("links",{}).get("html")})
            url=page.get("links",{}).get("next");count+=1
        save("osf-"+kind+"-status.json",{"pages":count,"error":failure})
    save("osf-matching-records.json",{"authenticated":isinstance(me.get("data"),dict),"matches":match})
else:save("osf-matching-records.json",{"authenticated":False,"reason":"secret not configured"})
models=["deepseek/deepseek-v4.1-flash","z-ai/glm-5.3-flash","minimax/minimax-m3.1-flash","qwen/qwen3.8-omni-flash-20260918"]
catalog=get("https://openrouter.ai/api/v1/models")
data={d["id"]:{k:d.get(k) for k in ("id","pricing","supported_parameters","context_length","reasoning","canonical_slug")} for d in catalog.get("data",[]) if d.get("id") in models or d.get("id")=="qwen/qwen3.8-omni-flash" or d.get("id")=="tencent/hy4-flash" or d.get("id")=="google/gemini-3.1-flash-lite"}
save("catalog.json",{"requested":models,"available":data,"error":catalog.get("error_status",catalog.get("error_type"))})
for m in models:
    d=get("https://openrouter.ai/api/v1/models/"+m+"/endpoints")
    save(m.replace("/","__")+".json",d)
key=os.getenv("OPENROUTER_API_KEY")
k=get("https://openrouter.ai/api/v1/key",key) if key else {"error":"secret absent"}
d=k.get("data",{})
save("key-budget.json",{key:d.get(key) for key in ("limit","limit_remaining","usage","is_free_tier")} if d else {"error":k.get("error_status",k.get("error_type",k.get("error")))})
print("Read-only preflight complete; no completion requests or secrets written.")
