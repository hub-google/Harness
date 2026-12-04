"use strict";
const assert=require("node:assert/strict"),fs=require("node:fs"),os=require("node:os"),path=require("node:path"),net=require("node:net"),{spawn}=require("node:child_process");
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
async function until(f,ms=15000){const end=Date.now()+ms;while(Date.now()<end){try{const v=await f();if(v)return v}catch{}await sleep(100)}throw Error("Timed out")}
async function main(){
 const tmp=fs.mkdtempSync(path.join(os.tmpdir(),"harness-test-"));const socket=net.createServer();await new Promise(r=>socket.listen(0,"127.0.0.1",r));const port=socket.address().port;await new Promise(r=>socket.close(r));const base="http://127.0.0.1:"+port;let child,token;
 async function start(dataDir=tmp,config=""){child=spawn(process.execPath,[path.join(__dirname,"server.cjs")],{env:{...process.env,HARNESS_PORT:String(port),HARNESS_DATA:dataDir,HARNESS_CONFIG:config},stdio:"ignore"});token=await until(async()=>{const r=await fetch(base+"/research");if(!r.ok)return null;return (await r.text()).match(/const token="([a-f0-9]+)"/)?.[1]})}
 async function stop(){if(!child||child.exitCode!==null)return;const done=new Promise(r=>child.once("exit",r));child.kill();await done;}
 async function req(route,data,expected=200){const r=await fetch(base+route,{method:data?"POST":"GET",headers:{"X-Harness-Token":token,"Content-Type":"application/json","Origin":base},body:data?JSON.stringify(data):undefined});const j=await r.json();assert.equal(r.status,expected,JSON.stringify(j));return j}
 const list=()=>req("/research/jobs");const find=async id=>(await list()).find(x=>x.id===id);
 try{
  await start();assert.equal((await fetch(base+"/research/jobs")).status,403);
  assert.deepEqual((await req("/health")).providers,{GPT:false,Gemini:false});
  const job=await req("/new",{goal:"interruption test",criteria:["test"],worker:"GPT",reviewer:"Gemini"},201);
  await until(async()=>(await req("/jobs")).find(j=>j.id===job.id&&j.status==="waiting"));

  // A valid work result may itself be JSON with verification-shaped fields.
  const manual=await req("/new",{goal:"manual stage replay",criteria:["test"],worker:"GPT",reviewer:"Gemini"},201);
  const development=async()=> (await req("/jobs")).find(j=>j.id===manual.id);
  const waiting=phase=>until(async()=>{const j=await development();return j.status==="waiting"&&j.phase===phase&&j});
  const work=await waiting("work");
  const submit={id:manual.id,revision:work.revision,confirm:true,result:'{"passed":true,"evidence":"work text is not verification"}'};
  assert.equal(work.revision,0);
  await req("/submit",submit);
  const verify=await waiting("verify");
  assert.equal(verify.revision,1);
  await stop();await start();
  assert.equal((await waiting("verify")).revision,verify.revision);
  await req("/submit",submit,409);
  await req("/submit",{id:manual.id,confirm:true,result:submit.result},409);
  let m=await development();
  assert.equal(m.phase,"verify");assert.equal(m.verification,null);assert.equal(m.history.length,1);
  const verified=JSON.stringify({passed:true,evidence:"intentional manual test"});
  await req("/submit",{id:manual.id,revision:verify.revision,confirm:true,result:verified});
  const review=await waiting("review");
  assert.equal(review.revision,2);
  await req("/submit",{id:manual.id,revision:review.revision,result:JSON.stringify({pass:false,checks:{C1:false},findings:"retry"})});
  m=await waiting("work");
  assert.equal(m.round,2);assert.equal(m.revision,3);
  await req("/submit",submit,409);
  assert.equal((await development()).history.length,3);
  console.log("PASS development HTTP rejects stale stage/round submissions after restart without changing the job");
  const baseInput={goal:"test theorem",criteria:["C"],lanes:3,rounds:3,hours:1};
  const demo=await req("/research/new",{...baseInput,demo:true},201);
  const done=await until(async()=>{const p=await find(demo.id);return p.status==="done"&&p});assert.equal(done.demo,true);assert.ok(done.winner);assert.equal(done.lanes.find(l=>l.id===done.winner).round,2);
  const real=await req("/research/new",baseInput,201);
  let p=await until(async()=>{const p=await find(real.id);return p.lanes.every(l=>l.status==="waiting")&&p});
  const lane=p.lanes[0];
  await req("/research/submit",{id:p.id,laneId:lane.id,revision:lane.revision+1,result:{summary:"stale",candidate:null}},400);
  await req("/research/submit",{id:p.id,laneId:lane.id,revision:lane.revision,result:{summary:"candidate",candidate:"proof"}});
  p=await until(async()=>{const p=await find(real.id);return p.lanes[0].status==="waiting"&&p.lanes[0].phase==="review"&&p});
  await req("/research/submit",{id:p.id,laneId:lane.id,revision:p.lanes[0].revision,result:{pass:true,checks:{C1:true},findings:""}});
  p=await until(async()=>{const p=await find(real.id);return p.lanes[0].status==="waiting"&&p.lanes[0].phase==="verify"&&p});
  await req("/research/submit",{id:p.id,laneId:lane.id,revision:p.lanes[0].revision,result:{passed:true,evidence:"fake"}},400);
  await stop();
  const jobFile=path.join(tmp,"jobs.json");
  const savedJobs=JSON.parse(fs.readFileSync(jobFile,"utf8"));
  savedJobs.find(j=>j.id===job.id).status="running";
  fs.writeFileSync(jobFile,JSON.stringify(savedJobs));
  const store=require("./research-store.cjs").open(tmp);
  const interrupted=store.projects.find(p=>p.id===real.id);
  interrupted.lanes[1].status="running";
  store.save(store.projects);
  await start();p=await find(real.id);assert.equal(p.lanes[0].phase,"verify");assert.notEqual(p.status,"done");
  assert.equal(p.lanes[1].status,"blocked");
  assert.equal(p.lanes[1].resumeNeedsAck,true);
  await req("/research/resume",{id:real.id},400);
  const restoredJob=(await req("/jobs")).find(j=>j.id===job.id);
  assert.equal(restoredJob.status,"blocked");assert.equal(restoredJob.resumeNeedsAck,true);
  await req("/resume",{id:job.id},400);
  await req("/resume",{id:job.id,confirm:true});
  await req("/research/resume",{id:real.id,confirm:true});
  console.log("PASS restart blocks uncertain requests; recovery requires explicit acknowledgement");
  const full=await req("/research/export",{id:p.id});assert.equal(full.lanes[0].history.length,2);
  console.log("PASS research HTTP demo, stale result, manual verifier rejection, persistence, export");

  // Pause during an actual subprocess, not the synchronous demo fixture.
  await stop();
  const config=path.join(tmp,"pause-config.json"),runner=path.join(tmp,"pause-runner.cjs"),gate=path.join(tmp,"let-work-finish");
  fs.writeFileSync(runner,`
    const fs=require("node:fs");
    const r=JSON.parse(fs.readFileSync(0,"utf8"));
    function send(value){process.stdout.write(JSON.stringify(value))}
    if(r.role==="work"){
      const timer=setInterval(()=>{if(fs.existsSync(process.argv[2])){clearInterval(timer);send("local work fixture")}},30);
    }else if(r.role==="verify"){send({passed:true,evidence:"local verifier fixture"})}
    else{send({pass:true,checks:{C1:true},findings:""})}
  `);
  const cmd=[process.execPath,runner,gate];
  fs.writeFileSync(config,JSON.stringify({providers:{GPT:cmd,Gemini:cmd},verify:cmd,timeoutMs:10000}));
  const pauseDir=path.join(tmp,"pause-state");
  await start(pauseDir,config);
  const pausedJob=await req("/new",{goal:"one pause and resume",criteria:["test"],worker:"GPT",reviewer:"Gemini"},201);
  const check=async()=> (await req("/jobs")).find(x=>x.id===pausedJob.id);
  await until(async()=>{const j=await check();return j.phase==="work"&&j.status==="running"&&j});
  assert.equal((await req("/pause",{id:pausedJob.id})).pauseRequested,true);
  fs.writeFileSync(gate,"ready");
  const pause=await until(async()=>{const j=await check();return j.phase==="verify"&&j.status==="paused"&&j});
  assert.deepEqual(pause.history.map(x=>x.phase),["work"]);
  assert.equal(pause.resumeNeedsAck,undefined);
  await stop();await start(pauseDir,config);
  assert.equal((await check()).status,"paused");
  await req("/resume",{id:pausedJob.id});
  const resumed=await until(async()=>{const j=await check();return ["done","paused","blocked"].includes(j.status)&&j});
  assert.equal(resumed.status,"done", `after a single resume, stopped at ${resumed.phase} with status ${resumed.status}`);
  assert.equal(resumed.pauseRequested,undefined);
  assert.deepEqual(resumed.history.map(x=>x.phase),["work","verify","review"]);
  console.log("PASS pause after in-flight runner, restart while paused, then one resume finishes without replay");
 }finally{await stop();fs.rmSync(tmp,{recursive:true,force:true})}
}
main().catch(e=>{console.error(e);process.exitCode=1});
