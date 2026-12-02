import unittest, tempfile, pathlib, os, time
from colab_panel import Runtime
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
if __name__=="__main__": unittest.main()
