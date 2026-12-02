"""Configure the Harness web-session HTTP gateway, not a model CLI."""
import json, pathlib, sys, os
from web_gateway_runner import endpoint
ROOT=pathlib.Path(__file__).resolve().parent
def configure(gateway_url, workspace, verify, destination):
    url=endpoint(gateway_url)
    w=pathlib.Path(workspace).resolve()
    if not w.is_dir() or w==ROOT or w==pathlib.Path("/"):raise ValueError("Choose a separate existing project workspace")
    if not isinstance(verify,list) or not verify or any(not isinstance(x,str) or not x for x in verify):raise ValueError("Provide a fixed independent verification argv list")
    cfg={"providerMode":"authorized-web-gateway","providers":{p:[sys.executable,str(ROOT/"web_gateway_runner.py"),p,url] for p in ("GPT","Gemini")},"verify":[sys.executable,str(ROOT/"project_verify.py"),str(w),*verify],"cwd":str(w),"timeoutMs":3600000,"researchConcurrency":1}
    path=pathlib.Path(destination).resolve()
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
    with os.fdopen(fd,"w",encoding="utf-8") as f:json.dump(cfg,f,indent=2)
    return str(path)
