"""Write an explicit, optional official account configuration. Never installs or signs in automatically."""
import json, pathlib, sys, os
ROOT=pathlib.Path(__file__).resolve().parent
def configure(workspace, verify, destination):
    w=pathlib.Path(workspace).resolve()
    if not w.is_dir() or w==ROOT or w==pathlib.Path("/"):raise ValueError("Choose a separate existing project workspace")
    if not isinstance(verify,list) or not verify or any(not isinstance(x,str) or not x for x in verify):raise ValueError("Provide a fixed independent verification argv list")
    cfg={"providerMode":"official-account-clients","providers":{"GPT":[sys.executable,str(ROOT/"account_runner.py"),"codex",str(w)],"Gemini":[sys.executable,str(ROOT/"account_runner.py"),"antigravity",str(w)]},"verify":[sys.executable,str(ROOT/"project_verify.py"),str(w),*verify],"cwd":str(w),"timeoutMs":3600000,"researchConcurrency":1}
    path=pathlib.Path(destination).resolve()
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
    with os.fdopen(fd,"w",encoding="utf-8") as f:json.dump(cfg,f,indent=2)
    return str(path)
