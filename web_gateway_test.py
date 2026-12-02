import json, os, pathlib, tempfile, threading, unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from web_gateway import make_server
from web_gateway_runner import send, endpoint
from web_gateway_config import configure
class TestGateway(unittest.TestCase):
    def test_contract(self):
        seen=[]
        class Fixture(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_POST(self):
                req=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                seen.append(req)
                result="fixture report" if req["role"]=="work" else {"pass":False,"checks":{"C1":False},"findings":"fixture"}
                data=json.dumps({"requestId":req["requestId"],"result":result}).encode()
                self.send_response(200);self.end_headers();self.wfile.write(data)
        fixture=ThreadingHTTPServer(("127.0.0.1",0),Fixture)
        url="http://127.0.0.1:"+str(fixture.server_port)+"/fixture"
        secret="x"*32
        gateway=make_server(0,{"GPT":url,"Gemini":url},secret)
        for srv in (fixture,gateway):threading.Thread(target=srv.serve_forever,daemon=True).start()
        try:
            url="http://127.0.0.1:"+str(gateway.server_port)+"/v1/harness/run"
            req={"jobId":"j","sessionId":"j:work","provider":"GPT","role":"work","round":1,"prompt":"fixture"}
            self.assertEqual(send(url,req,secret),"fixture report")
            self.assertEqual(send(url,{**req,"provider":"Gemini","role":"review","sessionId":"j:review"},secret)["pass"],False)
            self.assertEqual([x["provider"] for x in seen],["GPT","Gemini"])
            self.assertEqual(seen[0]["sessionId"],"j:work")
            with self.assertRaises(Exception):send(url,req,"wrong")
            self.assertEqual(len(seen),2)
            with tempfile.TemporaryDirectory() as tmp:
                path=configure(url,tmp,["true"],pathlib.Path(tmp)/"cfg.json")
                cfg=json.loads(pathlib.Path(path).read_text())
                self.assertEqual(cfg["providerMode"],"authorized-web-gateway")
                self.assertIn("web_gateway_runner.py",cfg["providers"]["GPT"][1])
        finally:
            for srv in (gateway,fixture):srv.shutdown();srv.server_close()
    def test_reject(self):
        for url in ("http://example.com/x","https://u:p@example.com/x","https://example.com/x?token=secret"):
            with self.assertRaises(ValueError):endpoint(url)
if __name__=="__main__":unittest.main()
