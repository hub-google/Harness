"use strict";
(function storeCode(){
 const fs=require("node:fs"),path=require("node:path"),{DatabaseSync}=require("node:sqlite");
 const limit=20,clone=x=>JSON.parse(JSON.stringify(x));
 function open(dir){
   const db=new DatabaseSync(path.join(dir,"research.sqlite"));
   db.exec("PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL; PRAGMA foreign_keys=ON; PRAGMA busy_timeout=5000; CREATE TABLE IF NOT EXISTS project(id TEXT PRIMARY KEY, payload TEXT NOT NULL); CREATE TABLE IF NOT EXISTS lane(project_id TEXT NOT NULL, lane_id TEXT NOT NULL, ordinal INTEGER NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(project_id,lane_id), FOREIGN KEY(project_id) REFERENCES project(id)); CREATE TABLE IF NOT EXISTS event(project_id TEXT NOT NULL, lane_id TEXT NOT NULL, seq INTEGER NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(project_id,lane_id,seq), FOREIGN KEY(project_id,lane_id) REFERENCES lane(project_id,lane_id));");
   const stm={
     projects:db.prepare("SELECT id,payload FROM project ORDER BY rowid"),
     lanes:db.prepare("SELECT lane_id,ordinal,payload FROM lane WHERE project_id=? ORDER BY ordinal"),
     tail:db.prepare("SELECT seq,payload FROM event WHERE project_id=? AND lane_id=? ORDER BY seq DESC LIMIT ?"),
     all:db.prepare("SELECT seq,payload FROM event WHERE project_id=? AND lane_id=? ORDER BY seq"),
     upP:db.prepare("INSERT INTO project(id,payload) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload"),
     upL:db.prepare("INSERT INTO lane(project_id,lane_id,ordinal,payload) VALUES(?,?,?,?) ON CONFLICT(project_id,lane_id) DO UPDATE SET ordinal=excluded.ordinal,payload=excluded.payload"),
     add:db.prepare("INSERT INTO event(project_id,lane_id,seq,payload) VALUES(?,?,?,?)")
   };
   const pm=new Map(),lm=new Map(),counts=new Map();
   const key=(p,l)=>p+"\u0000"+l;
   function load(){
     return stm.projects.all().map(row=>{
       const p=JSON.parse(row.payload);pm.set(p.id,row.payload);
       p.lanes=stm.lanes.all(p.id).map(r=>{
         const l=JSON.parse(r.payload),k=key(p.id,l.id),tail=stm.tail.all(p.id,l.id,limit).reverse();
         lm.set(k,r.ordinal+"\u0000"+r.payload);counts.set(k,tail.length?tail.at(-1).seq+1:0);
         l.historyBase=tail.length?tail[0].seq:0;l.history=tail.map(x=>JSON.parse(x.payload));return l;
       });return p;
     });
   }
   function save(projects){
     const nextP=new Map(pm),nextL=new Map(lm),nextN=new Map(counts);
     db.exec("BEGIN IMMEDIATE");
     try{
       for(const p of projects){
         const {lanes,...meta}=p,pp=JSON.stringify(meta);
         if(nextP.get(p.id)!==pp){stm.upP.run(p.id,pp);nextP.set(p.id,pp)}
         for(const [i,l] of lanes.entries()){
           const {history,historyBase=0,...rest}=l,k=key(p.id,l.id),payload=JSON.stringify(rest),cache=i+"\u0000"+payload;
           if(nextL.get(k)!==cache){stm.upL.run(p.id,l.id,i,payload);nextL.set(k,cache)}
           const prior=nextN.get(k)||0,end=historyBase+history.length;
           if(historyBase>prior||end<prior)throw Error("Research history sequence mismatch");
           for(let n=prior;n<end;n++)stm.add.run(p.id,l.id,n,JSON.stringify(history[n-historyBase]));
           nextN.set(k,end);
         }
       }
       db.exec("COMMIT");
     }catch(e){db.exec("ROLLBACK");throw e}
     for(const [k,v] of nextP)pm.set(k,v);for(const [k,v] of nextL)lm.set(k,v);for(const [k,v] of nextN)counts.set(k,v);
     for(const p of projects)for(const l of p.lanes)if(l.history.length>limit){const drop=l.history.length-limit;l.history=l.history.slice(-limit);l.historyBase=(l.historyBase||0)+drop;}
   }
   function exportProject(p){
     const full=clone(p);for(const l of full.lanes){l.history=stm.all.all(p.id,l.id).map(x=>JSON.parse(x.payload));delete l.historyBase;}return full;
   }
   let projects=load();
   const legacy=path.join(dir,"research.json");
   if(!projects.length&&fs.existsSync(legacy)){
     const imported=JSON.parse(fs.readFileSync(legacy,"utf8"));
     if(!Array.isArray(imported))throw Error("Invalid legacy research data");
     save(imported);projects=imported;
   }
   return {projects,save,exportProject,close:()=>db.close()};
 }
 module.exports={open};
})();
