"""Colab-native Harness frontend. No public server or tunnel required."""
import os, re, json, time, shutil, socket, subprocess, tempfile, pathlib, urllib.request
from urllib.error import HTTPError

ROOT = pathlib.Path(__file__).resolve().parent

def find_node():
    candidates = [shutil.which("node"), str(pathlib.Path.home()/".harness-node/node_modules/node/bin/node")]
    for p in candidates:
        if p and pathlib.Path(p).exists():
            r = subprocess.run([p, "--version"], capture_output=True, text=True, check=True)
            m = re.match(r"v(\d+)\.(\d+)", r.stdout)
            if m and tuple(map(int,m.groups())) >= (22,13):
                return p
    if not shutil.which("npm"):
        raise RuntimeError("此執行環境沒有 npm，無法安裝 Node.js 22。")
    prefix = pathlib.Path.home()/".harness-node"
    subprocess.run(["npm","install","--prefix",str(prefix),"--no-save","--no-package-lock","node@22"],check=True)
    return str(prefix/"node_modules/node/bin/node")

class Client:
    def __init__(self, base, token):
        self.base, self.token = base, token
    def request(self, path, data=None):
        req=urllib.request.Request(self.base+path,
            data=None if data is None else json.dumps(data).encode(),
            headers={"Content-Type":"application/json","X-Harness-Token":self.token,"Origin":self.base},
            method="GET" if data is None else "POST")
        try:
            with urllib.request.urlopen(req,timeout=10) as r:
                return json.load(r)
        except HTTPError as e:
            try: msg=json.loads(e.read()).get("error",str(e))
            except Exception: msg=str(e)
            raise RuntimeError(msg) from e

def submit_manual(client, stage, result, confirmed):
    if stage is None:
        raise RuntimeError("沒有可提交人工回覆的階段")
    job_id, revision = stage
    return client.request("/submit", {"id": job_id, "revision": revision, "result": result, "confirm": confirmed})

def recovery_context(job):
    if not job or job["status"]!="blocked" or job.get("resumeNeedsAck") is not True:
        return None
    return (job["id"],job["revision"],job.get("startedAt"),job.get("lastActivityAt"),job.get("reason"))

class Runtime:
    def __init__(self, data_dir=None, config=None, node=None):
        self.data=pathlib.Path(data_dir or ROOT/".state").resolve()
        self.data.mkdir(parents=True,exist_ok=True)
        with socket.socket() as s:
            s.bind(("127.0.0.1",0)); port=s.getsockname()[1]
        self.base=f"http://127.0.0.1:{port}"
        env={**os.environ,"HARNESS_PORT":str(port),"HARNESS_DATA":str(self.data),"HARNESS_CONFIG":str(config or "")}
        self.log=tempfile.TemporaryFile(mode="w+b")
        self.proc=subprocess.Popen([node or find_node(),str(ROOT/"server.cjs")],cwd=ROOT,env=env,stdout=self.log,stderr=subprocess.STDOUT)
        try:
            for _ in range(150):
                if self.proc.poll() is not None: break
                try:
                    with urllib.request.urlopen(self.base,timeout=1) as r: html=r.read().decode()
                    m=re.search(r'const token="([0-9a-f]+)"',html)
                    if m:
                        self.client=Client(self.base,m.group(1)); self.client.request("/health"); return
                except (OSError,RuntimeError): pass
                time.sleep(.1)
            self.log.seek(0); raise RuntimeError("Harness 啟動失敗： "+self.log.read().decode(errors="replace")[-2000:])
        except BaseException:
            self.close(); raise
    def close(self):
        task=getattr(self,"panel_task",None)
        if task is not None: task.cancel()
        if self.proc.poll() is None:
            self.proc.terminate()
            try: self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired: self.proc.kill(); self.proc.wait()
        if not self.log.closed: self.log.close()

def panel(runtime):
    import html, asyncio, ipywidgets as w
    from IPython.display import display
    from google.colab import output
    output.enable_custom_widget_manager()
    client=runtime.client
    status=w.HTML()
    goal=w.Textarea(description="任務目標",placeholder="例如：完成專案全部 PRD 項目",layout=w.Layout(width="100%",height="100px"))
    criteria=w.Textarea(description="驗收條件",placeholder="每行一項，不得自稱完成",layout=w.Layout(width="100%",height="100px"))
    worker=w.Dropdown(options=["GPT","Gemini"],value="GPT",description="執行者")
    reviewer=w.Dropdown(options=["Gemini","GPT"],value="Gemini",description="監督者")
    rounds=w.BoundedIntText(value=100,min=1,max=200,description="最大輪次")
    extra=w.BoundedIntText(value=50,min=1,max=200,description="追加輪次")
    jobs=w.Dropdown(options=[],description="任務",layout=w.Layout(width="100%"))
    result=w.HTML()
    manual=w.Textarea(description="手動回覆",layout=w.Layout(width="100%",height="120px"))
    confirm=w.Checkbox(description="已獨立查驗（人工驗證時必勾）")
    resume_confirm=w.Checkbox(value=False,description="已核對上次請求與外部變更，可安全重新執行",layout=w.Layout(width="100%",display="none"))
    msg=w.HTML()
    def esc(x):return html.escape(str(x))
    def notice(x): msg.value=esc(x)
    updating=False
    manual_stage=None
    resume_stage=None
    def show(*_):
        nonlocal updating, manual_stage, resume_stage
        if updating: return
        updating=True
        try:
            health=client.request("/health"); records=client.request("/jobs")
            status.value="<b>模式：</b> "+esc("授權網頁版 API Gateway（未驗證登入）" if health["mode"]=="authorized-web-gateway" else "授權執行器／人工網頁交接")+"<br><b>AI 執行器：</b> "+ " ｜ ".join(esc(k)+(" 已配置（未驗證實際接入）" if v else " 未接入") for k,v in health["providers"].items())+" ｜ 獨立驗證器："+("已配置" if health["verifier"] else "未接入")+("<br><b>任務進度暫時無法寫入，正在重試。</b>" if health.get("checkpointPending") else "")
            selected=jobs.value; options=[(("【模擬】" if j["demo"] else "")+j["goal"][:60]+" / "+j["status"],j["id"]) for j in reversed(records)]
            if list(jobs.options)!=options: jobs.options=options
            if selected in [j["id"] for j in records]: jobs.value=selected
            j=next((x for x in records if x["id"]==jobs.value),None)
            stage=(j["id"], j["revision"]) if j and j["status"]=="waiting" else None
            if stage != manual_stage:
                manual.value=""
                confirm.value=False
                manual_stage=stage
            manual.disabled=confirm.disabled=stage is None
            next_resume=recovery_context(j)
            if next_resume != resume_stage:
                resume_confirm.value=False
                resume_stage=next_resume
            resume_confirm.layout.display="" if next_resume is not None else "none"
            if not j: result.value="尚無任務";return
            details={"狀態":j["status"],"輪次":str(j["round"])+"/"+str(j["maxRounds"]),"階段":j["phase"],"原因":j.get("reason",""),"缺失":j.get("feedback",""),"策略切換":j.get("strategyChanges",0),"最近活動":j.get("lastActivityAt",j.get("startedAt",""))}
            result.value="<h3>"+esc(("【模擬】" if j["demo"] else "")+j["goal"])+"</h3>"+ "".join("<div><b>"+esc(k)+"：</b>"+esc(v)+"</div>" for k,v in details.items())+"<details><summary>本輪指令</summary><pre style='white-space:pre-wrap'>"+esc(j.get("prompt",""))+"</pre></details>"
            if j["status"]=="waiting" and j["phase"]!="verify":
                result.value+= '<a target="_blank" rel="noopener noreferrer" href="'+esc(j["web"])+'">開啟原生 AI 網頁（人工交接）</a>'
        except Exception as e: notice(e)
        finally: updating=False
    def create(demo=False):
        health=client.request("/health")
        if not demo and (not health["providers"][worker.value] or not health["providers"][reviewer.value] or not health["verifier"]):
            notice("真實任務的自動執行器或驗證器未接入；不會假裝自動運作。可使用明確標記的模擬驗收。");return
        j=client.request("/new",{"goal":goal.value.strip() or ("流程模擬" if demo else ""),"criteria":[x.strip() for x in criteria.value.splitlines() if x.strip()] or (["第一項","第二項"] if demo else []),"worker":worker.value,"reviewer":reviewer.value,"maxRounds":rounds.value,"demo":demo})
        show();jobs.value=j["id"];show()
    def action(route, extra=None):
        if not jobs.value: raise RuntimeError("請選擇任務")
        client.request(route,{"id":jobs.value,**(extra or {})});show()
    def resume():
        if not jobs.value: raise RuntimeError("請選擇任務")
        j=next((item for item in client.request("/jobs") if item["id"]==jobs.value),None)
        current=recovery_context(j)
        if current != resume_stage:
            show()
            raise RuntimeError("任務狀態已變更，請重新查看再恢復。")
        if current is None:
            return action("/resume")
        if resume_confirm.value is not True:
            raise RuntimeError("先核對上次請求與外部變更，確定可安全重新執行，再勾選確認。")
        client.request("/resume",{"id":current[0],"confirm":True})
        resume_confirm.value=False
        show()
    def submit():
        submit_manual(client, manual_stage, manual.value, confirm.value)
        show()
    def button(label, fn,style=""):
        b=w.Button(description=label,button_style=style,layout=w.Layout(width="auto"))
        def run(_):
            try: fn()
            except Exception as e: notice(e)
        b.on_click(run);return b
    jobs.observe(show,names="value")
    display(w.VBox([w.HTML("<h2>Harness｜Colab 持續執行控制台</h2><p>在 Notebook 中操作，不需本機安裝。執行器未接入時不會自動發送 AI 任務。</p>"),status,goal,criteria,w.HBox([worker,reviewer,rounds],layout=w.Layout(flex_flow="row wrap")),w.HBox([button("開始自動任務",lambda:create(False),"primary"),button("流程模擬",lambda:create(True)),button("更新狀態",show)]),jobs,result,resume_confirm,w.HBox([button("暫停",lambda:action("/pause")),button("恢復",resume),button("匯出狀態",lambda:export())]),w.HBox([extra,button("追加輪次並接續",lambda:action("/extend",{"rounds":extra.value}))]),manual,confirm,button("提交人工回覆",submit),msg]))
    def export():
        from google.colab import files
        p=pathlib.Path("/content/harness-jobs-export.json")
        p.write_text(json.dumps(client.request("/jobs"),ensure_ascii=False,indent=2),encoding="utf-8")
        files.download(str(p))
    show()
    async def auto_refresh():
        while runtime.proc.poll() is None:
            await asyncio.sleep(2)
            show()
    runtime.panel_task=asyncio.get_running_loop().create_task(auto_refresh())
    return runtime
