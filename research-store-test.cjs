"use strict";
const {open}=require("./research-store.cjs"),assert=require("node:assert/strict"),fs=require("node:fs"),os=require("node:os"),path=require("node:path");
const dir=fs.mkdtempSync(path.join(os.tmpdir(),"harness-sqlite-"));let st;
try{
 const history=Array.from({length:31},(_,i)=>({round:i+1,phase:"explore",result:{summary:"record "+i}}));
 fs.writeFileSync(path.join(dir,"research.json"),JSON.stringify([{id:"P",goal:"test",lanes:[{id:"L1",status:"queued",history}]}]));
 st=open(dir);let p=st.projects[0],l=p.lanes[0];assert.equal(l.history.length,20);assert.equal(l.historyBase,11);assert.equal(st.exportProject(p).lanes[0].history.length,31);
 l.history.push({round:32,phase:"review",result:"new"});l.status="running";st.save(st.projects);st.save(st.projects);assert.equal(l.historyBase,12);assert.equal(st.exportProject(p).lanes[0].history.length,32);
 st.close();st=null;st=open(dir);p=st.projects[0];assert.equal(p.lanes[0].status,"running");assert.equal(p.lanes[0].historyBase,12);assert.deepEqual(st.exportProject(p).lanes[0].history.slice(0,31),history);
 assert.ok(fs.existsSync(path.join(dir,"research.json")));console.log("PASS SQLite migration, append-only history, bounded memory, restart, export");
}finally{if(st)st.close();fs.rmSync(dir,{recursive:true,force:true})}
