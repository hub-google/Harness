import asyncio, json, sys, types, unittest, tempfile, pathlib, os, time
from unittest.mock import patch
from colab_panel import Runtime, panel, submit_manual
class TestColabRuntime(unittest.TestCase):
    def test_local_control(self):
        with tempfile.TemporaryDirectory() as tmp:
            rt=Runtime(data_dir=tmp)
            try:
                c=rt.client
                h=c.request("/health")
                self.assertEqual(h["providers"],{"GPT":False,"Gemini":False})
                j=c.request("/new",{"goal":"test","criteria":["test"],"worker":"GPT","reviewer":"Gemini","maxRounds":4,"demo":True})
                for _ in range(150):
                    state=next(x for x in c.request("/jobs") if x["id"]==j["id"])
                    if state["status"]=="done": break
                    time.sleep(.1)
                self.assertEqual(state["status"],"done")
                self.assertEqual(state["round"],2)
                self.assertTrue(state["demo"])
            finally: rt.close()
    def test_manual_stage_does_not_follow_latest_job_implicitly(self):
        with tempfile.TemporaryDirectory() as tmp:
            rt=Runtime(data_dir=tmp)
            try:
                c=rt.client
                j=c.request("/new",{"goal":"manual stage","criteria":["test"],"worker":"GPT","reviewer":"Gemini"})
                def waiting(phase):
                    for _ in range(100):
                        state=next(x for x in c.request("/jobs") if x["id"]==j["id"])
                        if state["status"]=="waiting" and state["phase"]==phase:
                            return state
                        time.sleep(.05)
                    self.fail("waiting stage was not reached")
                state=waiting("work")
                stage=(state["id"],state["revision"])
                result='{"passed":true,"evidence":"not a verification until expressly submitted"}'
                submit_manual(c,stage,result,True)
                state=waiting("verify")
                with self.assertRaisesRegex(RuntimeError,"舊階段"):
                    submit_manual(c,stage,result,True)
                submit_manual(c,(state["id"],state["revision"]),result,True)
                self.assertEqual(waiting("review")["revision"],2)
            finally: rt.close()
    def test_panel_explicit_recovery_with_actual_local_backend(self):
        class Widget:
            all=[]
            def __init__(self, value=None, **kwargs):
                self.value=value
                self.__dict__.update(kwargs)
                self.clicks=[]
                self.changes=[]
                Widget.all.append(self)
            def on_click(self,callback): self.clicks.append(callback)
            def observe(self,callback,**_): self.changes.append(callback)
            def click(self):
                for callback in self.clicks: callback(self)
            def select(self, value):
                self.value=value
                for callback in self.changes: callback()

        def module(name,**kwargs):
            m=types.ModuleType(name)
            m.__dict__.update(kwargs)
            return m

        mocked={
            "ipywidgets":module("ipywidgets",**{n:Widget for n in ("HTML","Textarea","Dropdown","BoundedIntText","Checkbox","Button","VBox","HBox","Layout")}),
            "IPython":module("IPython"),
            "IPython.display":module("IPython.display",display=lambda _:None),
            "google":module("google"),
            "google.colab":module("google.colab",output=types.SimpleNamespace(enable_custom_widget_manager=lambda:None)),
        }

        async def exercise():
            with tempfile.TemporaryDirectory() as tmp:
                initial=Runtime(data_dir=tmp)
                try:
                    def make(goal):
                        return initial.client.request("/new",{"goal":goal,"criteria":["test"],"worker":"GPT","reviewer":"Gemini"})["id"]
                    interrupted=make("Interrupted task")
                    other=make("Different task")
                finally:
                    initial.close()
                state=pathlib.Path(tmp)/"jobs.json"
                records=json.loads(state.read_text(encoding="utf-8"))
                next(j for j in records if j["id"]==interrupted)["status"]="running"
                state.write_text(json.dumps(records),encoding="utf-8")
                rt=Runtime(data_dir=tmp)
                try:
                    def get():
                        return next(j for j in rt.client.request("/jobs") if j["id"]==interrupted)
                    self.assertTrue(get()["resumeNeedsAck"])
                    with patch.dict(sys.modules,mocked):
                        panel(rt)
                        def widget(label):
                            return next(x for x in Widget.all if getattr(x,"description",None)==label)
                        selection=widget("任務")
                        selection.select(interrupted)
                        resume=widget("恢復")
                        resume.click()
                        self.assertEqual(get()["status"],"blocked")
                        manual=widget("已獨立查驗（人工驗證時必勾）")
                        manual.value=True
                        resume.click()
                        self.assertEqual(get()["status"],"blocked")
                        acknowledgement=next((w for w in Widget.all if getattr(w,"description",None)=="已核對上次請求與外部變更，可安全重新執行"),None)
                        self.assertIsNotNone(acknowledgement,"Colab has no distinct uncertainty acknowledgement")
                        self.assertFalse(acknowledgement.value)
                        acknowledgement.value=True
                        selection.select(other)
                        self.assertFalse(acknowledgement.value)
                        self.assertEqual(acknowledgement.layout.display,"none")
                        selection.select(interrupted)
                        acknowledgement.value=True
                        resume.click()
                        self.assertIn(get()["status"],("queued","waiting"))
                        self.assertNotIn("resumeNeedsAck",get())
                        self.assertFalse(acknowledgement.value)
                finally:
                    rt.close()

        asyncio.run(exercise())
    def test_autonomous_external_runner_contract(self):
        import json, sys
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp)
            runner=root/"fixture.py"
            runner.write_text("""import sys,json
x=json.load(sys.stdin)
if x['role']=='work': result='fixture work round '+str(x['round'])
elif x['role']=='verify': result={'passed':x['round']>1,'evidence':'FIXTURE verification'}
else: result={'pass':x['round']>1,'checks':{c['id']:x['round']>1 for c in x['criteria']},'findings':'FIXTURE first-round failure' if x['round']==1 else ''}
print(json.dumps(result))
""",encoding="utf-8")
            cmd=[sys.executable,str(runner)]
            config=root/"config.json"
            config.write_text(json.dumps({"providers":{"GPT":cmd,"Gemini":cmd},"verify":cmd}))
            rt=Runtime(data_dir=root/"state",config=config)
            try:
                c=rt.client
                self.assertTrue(c.request("/health")["verifier"])
                j=c.request("/new",{"goal":"FIXTURE ONLY: automatic runner transport","criteria":["test"],"worker":"GPT","reviewer":"Gemini","maxRounds":4,"demo":False})
                for _ in range(150):
                    state=next(x for x in c.request("/jobs") if x["id"]==j["id"])
                    if state["status"] in ("done","blocked"): break
                    time.sleep(.1)
                self.assertEqual(state["status"],"done",state)
                self.assertEqual(state["round"],2)
                self.assertEqual([h["phase"] for h in state["history"]],["work","verify","review"]*2)
                print("PASS external runner fixture automatic continuation; NOT actual GPT/Gemini")
            finally: rt.close()
if __name__=="__main__": unittest.main()
