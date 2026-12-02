"use strict";
const assert=require("node:assert/strict"),fs=require("node:fs"),os=require("node:os"),path=require("node:path"),{spawnSync}=require("node:child_process");
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),"harness-lean-smoke-"));
const image=process.env.HARNESS_LEAN_IMAGE;
if(!image)throw Error("Set HARNESS_LEAN_IMAGE to the trusted local image ID");
const cfg=path.join(tmp,"config.json"),config={goal:"Prove 1+1=2",statement:"(1 : Nat) + 1 = 2",criteria:["Exact proof"],imports:["Init"],image,timeoutMs:120000};
const input={goal:config.goal,candidateFormat:"lean",criteria:[{id:"C1",label:"Exact proof"}]};
function verify(candidate,overrides={}){
 const r=spawnSync(process.execPath,[path.join(__dirname,"lean-runner.cjs"),cfg],{input:JSON.stringify({...input,candidate,...overrides}),encoding:"utf8",timeout:180000});
 if(r.error)throw r.error;return r;
}
try{
 fs.writeFileSync(cfg,JSON.stringify(config));
 let r=verify("by decide");assert.equal(r.status,0,r.stderr);let j=JSON.parse(r.stdout);assert.equal(j.passed,true,j.evidence);console.log("PASS actual Lean theorem:",j.evidence);
 r=verify("by exact False.elim (by decide : False)");assert.equal(r.status,0,r.stderr);j=JSON.parse(r.stdout);assert.equal(j.passed,false,j.evidence);console.log("PASS actual Lean invalid proof rejected");
 r=verify("by sorry");assert.equal(r.status,0,r.stderr);assert.equal(JSON.parse(r.stdout).passed,false);console.log("PASS sorry rejected");
 r=verify("by decide",{goal:"different"});assert.notEqual(r.status,0);console.log("PASS target mismatch blocks verifier");
 fs.writeFileSync(cfg,JSON.stringify({...config,image:"sha256:"+"f".repeat(64)}));r=verify("by decide");assert.notEqual(r.status,0);console.log("PASS missing image blocks infrastructure, not proof failure");
}finally{fs.rmSync(tmp,{recursive:true,force:true})}
