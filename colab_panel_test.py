import unittest, tempfile, pathlib, os, time
from colab_panel import Runtime, submit_manual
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
