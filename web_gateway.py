"""Loopback HTTP API gateway. Requires separately authorized web-session adapters.
No consumer website requests are performed by this service itself.
"""
import argparse, hmac, json, os, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from web_gateway_runner import endpoint, send, validate, MAX_BYTES, PROVIDERS

def make_server(port, upstreams, token, upstream_tokens=None):
    if not token or len(token)<32: raise ValueError("Set a random gateway token of at least 32 characters")
    urls={p:endpoint(upstreams[p]) for p in PROVIDERS}
    if any(urls[p].startswith(("http://127.0.0.1:"+str(port)+"/","http://localhost:"+str(port)+"/")) for p in PROVIDERS):
        raise ValueError("Gateway cannot forward to itself")
    upstream_tokens=upstream_tokens or {}
    locks={p:threading.Lock() for p in PROVIDERS}
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def respond(self,status,payload):
            data=json.dumps(payload,ensure_ascii=False).encode()
            self.send_response(status);self.send_header("Content-Type","application/json");self.send_header("Cache-Control","no-store");self.send_header("Content-Length",str(len(data)));self.end_headers();self.wfile.write(data)
        def do_POST(self):
            if self.path!="/v1/harness/run": return self.respond(404,{"error":"Not found"})
            if not hmac.compare_digest(self.headers.get("Authorization",""),"Bearer "+token):return self.respond(401,{"error":"Unauthorized"})
            try:
                length=int(self.headers.get("Content-Length","0"))
                if not 0<length<=MAX_BYTES:raise ValueError("Invalid content length")
                request=json.loads(self.rfile.read(length));validate(request)
                rid=request.get("requestId")
                if not isinstance(rid,str) or not rid:raise ValueError("requestId required")
            except Exception:return self.respond(400,{"error":"Invalid request"})
            provider=request["provider"]
            if not locks[provider].acquire(blocking=False):return self.respond(409,{"error":"Provider busy; inspect previous request before resuming"})
            try:
                result=send(urls[provider],request,upstream_tokens.get(provider))
                self.respond(200,{"requestId":rid,"result":result})
            except Exception:
                self.respond(502,{"error":"Authorized adapter failed; inspect request state before resuming"})
            finally:locks[provider].release()
    return ThreadingHTTPServer(("127.0.0.1",port),Handler)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--port",type=int,default=8766)
    p.add_argument("--gpt-endpoint",required=True)
    p.add_argument("--gemini-endpoint",required=True)
    args=p.parse_args()
    with make_server(args.port,{"GPT":args.gpt_endpoint,"Gemini":args.gemini_endpoint},os.environ.get("HARNESS_WEB_GATEWAY_TOKEN"),{p:os.environ.get("HARNESS_"+p.upper()+"_ADAPTER_TOKEN") for p in PROVIDERS}) as server:
        print("Harness gateway on loopback",flush=True);server.serve_forever()
if __name__=="__main__":main()
