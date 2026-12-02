"""Harness HTTP transport for explicitly authorized web-session gateways.
No model-provider API keys, CLI clients, cookies or scraping. Never retries a POST.
"""
import argparse, json, os, sys, uuid, urllib.request, urllib.parse, ipaddress
MAX_BYTES = 1_000_000
PROVIDERS = ("GPT", "Gemini")
ROLES = ("work", "review", "explore")

def endpoint(url):
    p=urllib.parse.urlsplit(url)
    if p.username or p.password or p.fragment or p.query or not p.hostname:
        raise ValueError("Gateway URL must not contain credentials, query or fragment")
    if p.scheme=="https":
        return url
    if p.scheme=="http":
        try:
            if ipaddress.ip_address(p.hostname).is_loopback:
                return url
        except ValueError:
            if p.hostname=="localhost": return url
    raise ValueError("Use HTTPS or an HTTP loopback endpoint")

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise RuntimeError("Gateway redirect refused")

def validate(request):
    if request.get("provider") not in PROVIDERS or request.get("role") not in ROLES:
        raise ValueError("Invalid provider or role")
    for field in ("jobId","sessionId","prompt"):
        if not isinstance(request.get(field),str) or not request[field].strip():
            raise ValueError("Missing "+field)
    if not isinstance(request.get("round"),int) or request["round"]<1:
        raise ValueError("Invalid round")

def validate_result(role, result):
    if role=="work":
        if not isinstance(result,str) or not result.strip(): raise ValueError("Expected nonempty work report")
    elif role=="review":
        if not isinstance(result,dict) or type(result.get("pass")) is not bool or not isinstance(result.get("checks"),dict) or not isinstance(result.get("findings"),str):
            raise ValueError("Invalid review result")
        if any(type(v) is not bool for v in result["checks"].values()): raise ValueError("Invalid review check")
    elif role=="explore":
        if not isinstance(result,dict) or not isinstance(result.get("summary"),str) or (result.get("candidate") is not None and not isinstance(result["candidate"],str)):
            raise ValueError("Invalid research result")
    return result

def send(url, request, token=None, timeout=1800):
    validate(request)
    rid=request.get("requestId") or str(uuid.uuid4())
    payload=json.dumps({**request,"requestId":rid},ensure_ascii=False).encode()
    if len(payload)>MAX_BYTES: raise ValueError("Request too large")
    headers={"Content-Type":"application/json","Accept":"application/json"}
    if token: headers["Authorization"]="Bearer "+token
    req=urllib.request.Request(endpoint(url),data=payload,headers=headers,method="POST")
    opener=urllib.request.build_opener(NoRedirect())
    with opener.open(req,timeout=timeout) as response:
        raw=response.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES: raise ValueError("Response too large")
    data=json.loads(raw)
    if not isinstance(data,dict) or data.get("requestId")!=rid:
        raise ValueError("Gateway response requestId mismatch")
    if "result" not in data: raise ValueError("Gateway did not return a result")
    return validate_result(request["role"],data["result"])

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("provider",choices=PROVIDERS)
    parser.add_argument("url")
    args=parser.parse_args()
    try:
        request=json.load(sys.stdin)
        if request.get("provider")!=args.provider: raise ValueError("Provider mismatch")
        print(json.dumps(send(args.url,request,os.environ.get("HARNESS_WEB_GATEWAY_TOKEN")),ensure_ascii=False))
    except Exception as exc:
        print("Web gateway blocked ("+type(exc).__name__+"); check authorized endpoint and request state before resuming.",file=sys.stderr)
        sys.exit(2)
if __name__=="__main__": main()
