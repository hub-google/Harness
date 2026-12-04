"use strict";
const http=require("node:http"),fs=require("node:fs"),path=require("node:path"),crypto=require("node:crypto"),{spawn}=require("node:child_process");
const {make,step,extend}=require("./engine.cjs");
const host="127.0.0.1",port=Number(process.env.HARNESS_PORT||8765);
const dir=path.resolve(process.env.HARNESS_DATA||path.join(__dirname,".state"));fs.mkdirSync(dir,{recursive:true,mode:0o700});
const db=path.join(dir,"jobs.json"), lock=path.join(dir,"lock");
try{fs.writeFileSync(lock,String(process.pid),{flag:"wx",mode:0o600});}catch(e){throw Error("已有工作機或上次異常退出；確認舊程序已停止後刪除 "+lock);}
function unlock(){try{fs.unlinkSync(lock)}catch{}}
process.on("exit",unlock);process.on("SIGINT",()=>process.exit(0));process.on("SIGTERM",()=>process.exit(0));
let jobs=fs.existsSync(db)?JSON.parse(fs.readFileSync(db,"utf8")):[];
const configPath=process.env.HARNESS_CONFIG||path.join(__dirname,"harness.local.json");
const cfg=(process.env.HARNESS_CONFIG||fs.existsSync(configPath))?JSON.parse(fs.readFileSync(configPath,"utf8")):{};
const validRunner=cmd=>Array.isArray(cmd)&&cmd.length>0&&cmd.every(a=>typeof a==="string"&&a.trim());
function save(snapshot=jobs){const tmp=db+".tmp";fs.writeFileSync(tmp,JSON.stringify(snapshot,null,2),{mode:0o600});fs.renameSync(tmp,db);}
for(const j of jobs){if(j.status==="running"){j.status="blocked";j.reason="上次執行中斷，先核對外部變更再恢復。";j.resumeNeedsAck=true;}else if(j.status==="waiting"&&command(j)){j.status="queued";delete j.reason;}}save();
const token=crypto.randomBytes(24).toString("hex");
const providers={GPT:"https://chatgpt.com/",Gemini:"https://gemini.google.com/app"};
function command(j){const runner=j.phase==="verify"?cfg.verify:cfg.providers?.[j.phase==="work"?j.worker:j.reviewer];return validRunner(runner)?runner:null;}
function prompt(j){
 const requirements=j.criteria.map(c=>c.id+" "+c.label).join("\n");
 const base="目標："+j.goal+"\n固定驗收標準：\n"+requirements+"\n第 "+j.round+" 輪。\n";
 if(j.phase==="work")return base+"你是執行者，實際開發並提交變更及證據。不可自行結案。\n上一輪缺失："+j.feedback+"\n前次工作摘要："+j.work.slice(-12000);
 if(j.phase==="verify")return base+"執行已配置的獨立驗證程序。工作報告僅供參考，不是證據。\n"+j.work;
 return base+"你是獨立監督者，核對實際成果及驗收證據，不接受執行者自稱完成。以純 JSON 回覆：{\"pass\":false,\"checks\":{\"C1\":false},\"findings\":\"具體缺失\"}。checks 必須列出每項 ID；通過時 findings 可空白。\n工作報告："+j.work+"\n獨立驗證："+JSON.stringify(j.verification);
}
function demo(j){if(j.phase==="work")return j.round===1?"示範：執行者宣告完成":"示範：第二輪修正";if(j.phase==="verify")return {passed:j.round>1,evidence:j.round>1?"DEMO: simulated pass":"DEMO: simulated failure"};return {pass:j.round>1,checks:Object.fromEntries(j.criteria.map(c=>[c.id,j.round>1])),findings:j.round===1?"示範：測試未通過，退回修正":""}}
function runCommand(args,input){return new Promise((resolve,reject)=>{
 if(!Array.isArray(args)||!args.length||args.some(x=>typeof x!=="string"))return reject(Error("Invalid local runner configuration"));
 const child=spawn(args[0],args.slice(1),{shell:false,windowsHide:true,stdio:["pipe","pipe","pipe"],cwd:cfg.cwd||process.cwd()});let out="",err="",overflow=false;
 // Decode each pipe as a stream; a single UTF-8 character can span multiple chunks.
 child.stdout.setEncoding("utf8");child.stderr.setEncoding("utf8");
 const timer=setTimeout(()=>{child.kill();reject(Error("Runner timeout; verify side effects before resume"));},Math.min(3600000,Math.max(1000,Number(cfg.timeoutMs)||600000)));
 child.stdout.on("data",d=>{if(overflow)return;out+=d;if(out.length>1000000){overflow=true;child.kill();}});child.stderr.on("data",d=>{err=(err+d).slice(-3000)});
 child.on("error",e=>{clearTimeout(timer);reject(e)});child.on("close",code=>{clearTimeout(timer);if(overflow)reject(Error("Runner response exceeded 1000000 characters; verify side effects before resume"));else if(code!==0)reject(Error("Runner failed: "+code+" "+err));else{try{resolve(JSON.parse(out))}catch{reject(Error("Runner must return JSON"))}}});child.stdin.on("error",()=>{});child.stdin.end(JSON.stringify(input));
});}
let active=false,checkpointPending=false;
function saveCheckpoint(snapshot=jobs){
 try{save(snapshot);checkpointPending=false;return true}
 catch(e){if(!checkpointPending)console.error("Development checkpoint unavailable:",e.code||e.message);checkpointPending=true;return false}
}
async function tick(){
 // Retry the live snapshot only, never a rejected request or an already launched runner.
 if(checkpointPending&&!saveCheckpoint())return;
 if(active)return;
 const j=jobs.find(x=>x.status==="queued");if(!j)return;
 if(!j.demo&&!command(j)){j.status="waiting";j.reason=j.phase==="verify"?"未設定獨立驗證器；自動工作暫停。":"本輪模型未設定授權網頁連線；自動工作暫停。";saveCheckpoint();return;}
 const previousStartedAt=j.startedAt,previousReason=j.reason;
 delete j.reason;
 j.status="running";j.startedAt=new Date().toISOString();
 if(!saveCheckpoint()){
  // Nothing was launched. Restore the queue entry and retry after storage recovers.
  j.status="queued";
  if(previousStartedAt===undefined)delete j.startedAt;else j.startedAt=previousStartedAt;
  if(previousReason!==undefined)j.reason=previousReason;
  return;
 }
 active=true;
 try{
  const result=j.demo?demo(j):await runCommand(command(j),{jobId:j.id,role:j.phase,provider:j.phase==="work"?j.worker:j.phase==="review"?j.reviewer:null,sessionId:j.id+":"+j.phase,round:j.round,prompt:prompt(j),criteria:j.criteria,verification:j.verification});
  const next=step(j,j.phase,result);if(j.pauseRequested&&next.status==="queued")next.status="paused";Object.assign(j,next);
 }catch(e){j.status="blocked";j.reason=String(e.message).slice(0,3000);if(!j.demo)j.resumeNeedsAck=true;}
 finally{delete j.pauseRequested;j.lastActivityAt=new Date().toISOString();saveCheckpoint();active=false;}
}
setInterval(()=>{tick().catch(e=>console.error(e))},1000);
const html=fs.readFileSync(path.join(__dirname,"index.html"),"utf8").replace("__TOKEN__",token);
const research=require("./research-server.cjs")({dir,cfg,runCommand,validRunner,token,html:fs.readFileSync(path.join(__dirname,"research.html"),"utf8"),crypto,fs,path,json});
function storageUnavailable(res){return json(res,503,{error:"任務狀態暫時無法寫入，這個操作未儲存；請待恢復後重試。"})}
function json(res,code,obj){res.writeHead(code,{"Content-Type":"application/json; charset=utf-8","Cache-Control":"no-store"});res.end(JSON.stringify(obj))}
async function body(req){let s="";for await(const c of req){s+=c;if(s.length>1000000)throw Error("Request too large")}return JSON.parse(s||"{}")}
http.createServer(async(req,res)=>{try{
 if(req.headers.host!==host+":"+port){return json(res,403,{error:"Invalid Host"})}
 if(req.method==="GET"&&req.url==="/"){res.writeHead(200,{"Content-Type":"text/html; charset=utf-8","Cache-Control":"no-store","X-Frame-Options":"DENY","Referrer-Policy":"no-referrer"});return res.end(html)}
 if(req.method==="GET"&&req.url==="/research")return research(req,res);
 if(req.headers["x-harness-token"]!==token)return json(res,403,{error:"Unauthorized"});
 if(req.method==="GET"&&req.url==="/research/jobs")return research(req,res);
 if(req.method==="GET"&&req.url==="/health")return json(res,200,{providers:Object.fromEntries(Object.keys(providers).map(p=>[p,validRunner(cfg.providers?.[p])])),verifier:validRunner(cfg.verify),mode:cfg.providerMode||"authorized-external-or-manual",active,checkpointPending});
 if(req.method==="GET"&&req.url==="/jobs")return json(res,200,jobs.map(j=>({...j,revision:j.history.length,prompt:prompt(j),web:providers[j.phase==="work"?j.worker:j.reviewer]})));
 if(req.method!=="POST"||req.headers.origin!=="http://"+host+":"+port)return json(res,403,{error:"Invalid origin"});
 const b=await body(req);
 if(req.url.startsWith("/research/"))return research(req,res,b);
 if(checkpointPending)return storageUnavailable(res);
 if(req.url==="/new"){
  const j={...make(b),id:crypto.randomUUID()};
  if(!saveCheckpoint([...jobs,j]))return storageUnavailable(res);
  jobs.push(j);return json(res,201,j);
 }
 const current=jobs.find(x=>x.id===b.id);if(!current)return json(res,404,{error:"Not found"});
 // Build the change off the live object. An in-flight runner still holds current.
 const j={...current};
 if(req.url==="/pause"){if(j.status==="running")j.pauseRequested=true;else if(["queued","waiting"].includes(j.status))j.status="paused";}
 else if(req.url==="/extend"){Object.assign(j,extend(j,b.rounds));if(j.status==="queued")delete j.reason;}
 else if(req.url==="/resume"){if(["paused","blocked","waiting"].includes(j.status)){if(j.reason==="達輪次上限，未完成")throw Error("已達上限，請追加輪次");if(j.resumeNeedsAck&&b.confirm!==true)throw Error("先確認上一輪未送出，或已核對外部變更且可安全重跑");j.status="queued";delete j.reason;delete j.resumeNeedsAck;delete j.pauseRequested;}}
 else if(req.url==="/submit"){if(j.status!=="waiting"||j.demo||command(j))throw Error("Only manual waiting stage can submit");if(b.revision!==j.history.length)return json(res,409,{error:"此結果屬於舊階段或輪次，請更新後再提交。"});const r=j.phase==="work"?String(b.result):JSON.parse(b.result);if(j.phase==="verify"){if(b.confirm!==true)throw Error("人工驗證需明確確認");r.evidence="人工確認（非自動測試）: "+r.evidence;r.manual=true}const next=step(j,j.phase,r);delete next.reason;delete j.reason;Object.assign(j,next)}
 else return json(res,404,{error:"Unknown action"});
 if(!saveCheckpoint(jobs.map(x=>x===current?j:x)))return storageUnavailable(res);
 for(const key of Object.keys(current))if(!Object.hasOwn(j,key))delete current[key];
 Object.assign(current,j);return json(res,200,current);
 }catch(e){json(res,400,{error:String(e.message)})}
}).listen(port,host,()=>{
 const url="http://"+host+":"+port;
 console.log("Monster Harness: "+url);
 if(process.argv.includes("--open-browser")&&process.platform==="win32"){
  const browser=spawn("explorer.exe",[url],{shell:false,detached:true,stdio:"ignore"});
  browser.on("error",()=>console.warn("請手動開啟 "+url));browser.unref();
 }
});
