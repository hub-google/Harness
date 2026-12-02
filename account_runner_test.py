import unittest, tempfile, pathlib, subprocess, sys, json, os
from unittest.mock import patch
from account_runner import parse_response, execute, clean_env
from account_config import configure
class TestAccountAdapters(unittest.TestCase):
    def test_roles(self):
        self.assertEqual(parse_response("work","done"),"done")
        self.assertEqual(parse_response("review","```json\n{\"pass\":false}\n```"),{"pass":False})
        with self.assertRaises(ValueError):parse_response("review","done")
    def test_no_key(self):
        with patch.dict(os.environ,{"OPENAI_API_KEY":"fixture","GEMINI_API_KEY":"fixture"}):
            self.assertNotIn("OPENAI_API_KEY",clean_env());self.assertNotIn("GEMINI_API_KEY",clean_env())
    def test_codex_transport(self):
        with tempfile.TemporaryDirectory() as d:
            def fake(cmd,**kwargs):
                if cmd[1:]==["login","status"]:return subprocess.CompletedProcess(cmd,0,"Logged in using ChatGPT","")
                pathlib.Path(cmd[cmd.index("--output-last-message")+1]).write_text('{"pass":false}')
                self.assertIn("read-only",cmd);self.assertNotIn("OPENAI_API_KEY",kwargs["env"])
                return subprocess.CompletedProcess(cmd,0,"","")
            with patch("account_runner.subprocess.run",side_effect=fake):
                self.assertEqual(execute("codex",{"role":"review","prompt":"review"},d,executable="codex"),{"pass":False})
    def test_antigravity_transport(self):
        with tempfile.TemporaryDirectory() as d:
            exe=pathlib.Path(d)/"agy";exe.touch()
            with patch("account_runner.subprocess.run",return_value=subprocess.CompletedProcess([],0,json.dumps({"status":"SUCCESS","response":"actual work report"}),"")):
                self.assertEqual(execute("antigravity",{"role":"work","prompt":"work"},d,str(exe)),"actual work report")
    def test_config_and_verifier(self):
        with tempfile.TemporaryDirectory() as d:
            f=pathlib.Path(d)/"config.json";configure(d,[sys.executable,"-c","print('test passed')"],f)
            c=json.loads(f.read_text());self.assertEqual(c["providerMode"],"official-account-clients")
            r=subprocess.run(c["verify"],input="{}",capture_output=True,text=True,check=True)
            self.assertTrue(json.loads(r.stdout)["passed"])
if __name__=="__main__":unittest.main()
