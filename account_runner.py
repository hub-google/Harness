"""Optional official account-based CLI adapter; never scrapes consumer chat pages."""
import argparse, json, os, pathlib, re, subprocess, sys, tempfile, shutil
ROOT=pathlib.Path(__file__).resolve().parent
def clean_env():
    env=os.environ.copy()
    for k in ("OPENAI_API_KEY","CODEX_API_KEY","GEMINI_API_KEY","GOOGLE_API_KEY","GOOGLE_APPLICATION_CREDENTIALS","GOOGLE_CLOUD_QUOTA_PROJECT","GOOGLE_CLOUD_PROJECT","GOOGLE_CLOUD_LOCATION","AGY_ADC_AUTH","GOOGLE_GEMINI_BASE_URL","OPENAI_BASE_URL"):
        env.pop(k,None)
    return env
def parse_response(role,text):
    if not isinstance(text,str) or not text.strip():raise ValueError("Empty provider output")
    text=text.strip()
    if role=="work":return text
    if text.startswith("```") and text.endswith("```"):
        text=re.sub(r"^\`\`\`(?:json)?\s*|\s*\`\`\`$","",text,flags=re.I)
    obj=json.loads(text)
    if not isinstance(obj,dict):raise ValueError("Expected JSON object from provider")
    return obj
def execute(provider, request, workspace, executable=None, timeout=1800):
    role=request.get("role")
    if role not in ("work","review","explore"):raise ValueError("Invalid AI role")
    workspace=pathlib.Path(workspace).resolve()
    if not workspace.is_dir() or workspace==ROOT or workspace==pathlib.Path("/"):raise ValueError("Choose a separate existing workspace")
    prompt=request["prompt"]+"\nOnly operate within the selected workspace. Never expose credentials, modify the harness, push, deploy, or bypass confirmation. "
    if role=="review":prompt+="Review only. Do not modify files. Return only the requested JSON object."
    if role=="explore":prompt+="Return only the requested JSON object. Do not modify project files."
    env=clean_env()
    if provider=="codex":
        exe=executable or shutil.which("codex")
        if not exe:raise RuntimeError("Codex CLI is not installed")
        status=subprocess.run([exe,"login","status"],env=env,capture_output=True,text=True,timeout=30)
        if status.returncode or "chatgpt" not in (status.stdout+status.stderr).lower():raise RuntimeError("Sign in with ChatGPT using the official Codex client first; API-key mode is not supported")
        with tempfile.TemporaryDirectory(prefix="harness-codex-") as tmp:
            output=pathlib.Path(tmp)/"answer.txt"
            cmd=[exe,"exec","--skip-git-repo-check","--sandbox","workspace-write" if role=="work" else "read-only","--output-last-message",str(output),"-"]
            r=subprocess.run(cmd,input=prompt,env=env,cwd=workspace,capture_output=True,text=True,timeout=timeout)
            if r.returncode or not output.exists():raise RuntimeError("Codex execution failed (exit "+str(r.returncode)+"); inspect official client/login and workspace before resuming")
            return parse_response(role,output.read_text(encoding="utf-8"))
    if provider=="antigravity":
        exe=executable or shutil.which("agy") or str(pathlib.Path.home()/".local/bin/agy")
        if not pathlib.Path(exe).exists() and not shutil.which(exe):raise RuntimeError("Antigravity CLI is not installed")
        settings=pathlib.Path.home()/".gemini/antigravity-cli/settings.json"
        if settings.exists():
            s=json.loads(settings.read_text(encoding="utf-8"))
            if s.get("modelProvider") or s.get("gcp"):raise RuntimeError("Use personal Google account sign-in, not API key or Cloud billing configuration")
        cmd=[exe,"-p",prompt,"--output-format","json","--mode","accept-edits" if role=="work" else "plan"]
        r=subprocess.run(cmd,env=env,cwd=workspace,capture_output=True,text=True,timeout=timeout)
        if r.returncode:raise RuntimeError("Antigravity execution failed (exit "+str(r.returncode)+"); inspect official login and permissions before resuming")
        obj=json.loads(r.stdout)
        if obj.get("status")!="SUCCESS":raise RuntimeError("Antigravity did not report SUCCESS")
        return parse_response(role,obj.get("response"))
    raise ValueError("Unknown provider")
def main():
    p=argparse.ArgumentParser();p.add_argument("provider",choices=["codex","antigravity"]);p.add_argument("workspace");args=p.parse_args()
    try:
        request=json.load(sys.stdin);result=execute(args.provider,request,args.workspace);print(json.dumps(result,ensure_ascii=False))
    except Exception as e:
        print("Account runner blocked: "+type(e).__name__+": "+str(e)[:500],file=sys.stderr);sys.exit(2)
if __name__=="__main__":main()
