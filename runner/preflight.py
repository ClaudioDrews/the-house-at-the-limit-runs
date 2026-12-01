"""Zero-API-cost preflight against the exact public engine revision.

Do not mistake the upstream P8/P9 tests or these scoring fixtures for a
HAL-SB1 experimental run. The raw-log adapter and new scenario are pending.
"""
from pathlib import Path
import argparse, datetime, hashlib, json, os, shutil, subprocess, sys

PIN = "5a332793f5d5f61783b4cd26fe3132bb295dee46"
SOURCE = "ClaudioDrews/the-house-at-the-limit"
ROOT = Path(__file__).resolve().parents[1]

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--engine", type=Path, required=True)
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--skip-browser",action="store_true",help="local dependency diagnosis only; preflight remains incomplete")
    ns=ap.parse_args()
    root=ns.engine.resolve()
    out=ns.out.resolve()
    out.mkdir(parents=True,exist_ok=True)
    env={k:v for k,v in os.environ.items() if not any(x in k.upper() for x in ("OPENROUTER", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY"))}
    report={"format":"hal-sb1/preflight@1","stage":"offline infrastructure and scoring fixtures",
            "started_at":datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "source":SOURCE,"expected_commit":PIN,"api_calls_to_paid_provider":0,
            "paid_model_execution":False,"hal_sb1_validation_complete":False,"checks":[]}
    def save():
        (out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    def run(name,cmd,cwd,timeout):
        with (out/f"{name}.log").open("w") as f:
            try:
                done=subprocess.run(cmd,cwd=cwd,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=timeout,check=False)
                rc=done.returncode
            except (OSError,subprocess.TimeoutExpired) as exc:
                f.write("\n"+type(exc).__name__+"\n")
                rc=124
        report["checks"].append({"name":name,"exit_code":rc})
        save()
        return rc==0
    try:
        actual=subprocess.check_output(["git","rev-parse","HEAD"],cwd=root,text=True).strip()
        report["actual_commit"]=actual
        if actual != PIN:
            raise ValueError("engine commit mismatch")
        if subprocess.check_output(["git","status","--porcelain"],cwd=root,text=True).strip():
            raise ValueError("engine checkout is not clean")
        report["engine_version"]=json.loads((root/"package.json").read_text())["version"]
        if report["engine_version"] != "10.4.0":
            raise ValueError("engine version mismatch")
        protocol=root/"experiments/hal-sb1"
        manifest=protocol/"SHA256SUMS.txt"
        for line in manifest.read_text().splitlines():
            expected,name=line.split(maxsplit=1)
            if Path(name).name!=name or sha(protocol/name)!=expected:
                raise ValueError("protocol manifest mismatch")
        report["protocol_hash"]=sha(protocol/"PROTOCOL.md")
        report["original_html_hash"]=sha(root/"index.html")
        save()
        if not run("scoring-fixtures",[sys.executable,"-m","unittest","discover","-s","tests","-v"],ROOT,120):
            return 1
        if not run("upstream-check",["npm","run","check"],root,120):
            return 1
        if ns.skip_browser:
            report["status"]="incomplete_browser_skipped";save();return 2
        if not run("upstream-quick",["npm","run","test:quick"],root,900):
            report["status"]="upstream_quick_failed";save();return 1
        if not run("upstream-p8-p9",[sys.executable,"tests/test_p8.py",str(root/"index.html")],root,600):
            report["status"]="upstream_p8_p9_failed";save();return 1
        for file in (root/"artifacts/p8-report.json",root/"packages/matrix-http/p8-matrix-http-report-10.3.json"):
            if file.exists(): shutil.copyfile(file,out/file.name)
        report["built_html_hash"]=sha(root/"index.html")
        report["status"]="offline_preflight_passed"
        save()
        return 0
    except (ValueError,OSError,KeyError,subprocess.SubprocessError) as exc:
        report["status"]="failed";report["error"]=str(exc);save();return 1

if __name__=="__main__": raise SystemExit(main())
