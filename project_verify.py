"""Independent project verifier; command must be explicitly configured by the user."""
import json, subprocess, sys, pathlib, os
# Independent verification needs executable lookup, locale, and temporary
# directories, not Gateway bearer tokens or inherited credential variables.
def clean_env():
    names = {"PATH", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC",
             "PATHEXT", "TEMP", "TMP", "TMPDIR", "LANG", "LANGUAGE"}
    return {key: value for key, value in os.environ.items()
            if key.upper() in names or key.upper().startswith("LC_")}

def main():
    workspace=pathlib.Path(sys.argv[1]).resolve()
    command=sys.argv[2:]
    if not workspace.is_dir() or not command:raise ValueError("Missing fixed verification command")
    json.load(sys.stdin)
    r=subprocess.run(command,cwd=workspace,env=clean_env(),capture_output=True,text=True,timeout=900)
    print(json.dumps({"passed":r.returncode==0,"evidence":("Fixed verification command exit "+str(r.returncode)+"\n"+r.stdout+"\n"+r.stderr)[-40000:]},ensure_ascii=False))
if __name__=="__main__":
    try:main()
    except Exception as e:
        print("Verifier blocked: "+type(e).__name__,file=sys.stderr);sys.exit(2)
