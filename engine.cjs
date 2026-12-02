function make(input){
 const goal=String(input.goal||"").trim(),criteria=Array.isArray(input.criteria)?input.criteria.map(x=>String(x).trim()).filter(Boolean):[];
 if(!goal||goal.length>10000||!criteria.length||criteria.length>100||criteria.some(c=>c.length>2000))throw Error("請提供目標與 1–100 項驗收條件");
 if(!["GPT","Gemini"].includes(input.worker)||!["GPT","Gemini"].includes(input.reviewer))throw Error("Invalid provider");
 const maxRounds=Number(input.maxRounds??20);if(!Number.isInteger(maxRounds)||maxRounds<1||maxRounds>200)throw Error("輪次上限 1–200");
 return {goal,criteria:criteria.map((label,i)=>({id:"C"+(i+1),label})),worker:input.worker,reviewer:input.reviewer,maxRounds,demo:input.demo===true,round:1,phase:"work",status:"queued",feedback:"",work:"",verification:null,history:[],stalls:0,lastFailure:""};
}

function step(job,phase,result){
 if(job.phase!==phase||!["queued","waiting","running"].includes(job.status))throw Error("Unexpected phase or state");
 const j=JSON.parse(JSON.stringify(job));j.history.push({at:new Date().toISOString(),round:j.round,phase,result});j.status="queued";
 if(phase==="work"){if(typeof result!=="string"||!result.trim())throw Error("Empty worker result");j.work=result;j.phase="verify";j.verification=null;}
 else if(phase==="verify"){if(typeof result?.passed!=="boolean"||typeof result.evidence!=="string"||!result.evidence.trim())throw Error("Verification requires result and evidence");j.verification=result;j.phase="review";}
 else if(phase==="review"){
  if(typeof result?.pass!=="boolean"||typeof result.checks!=="object"||result.checks===null||typeof result.findings!=="string")throw Error("Invalid review JSON");
  const complete=j.criteria.every(c=>result.checks[c.id]===true);
  if(result.pass&&complete&&j.verification?.passed===true&&j.verification.evidence.trim()){j.status="done";return j;}
  const failed=j.criteria.filter(c=>result.checks[c.id]!==true).map(c=>c.id+": "+c.label);
  j.feedback=[result.findings,...failed,j.verification?.passed?"":"實際驗證未通過："+j.verification?.evidence].filter(Boolean).join("\n")||"監督未通過";
  const key=j.feedback.trim().toLowerCase().replace(/\s+/g," ");j.stalls=key===j.lastFailure?j.stalls+1:1;j.lastFailure=key;
  if(j.round>=j.maxRounds){j.status="blocked";j.reason="達輪次上限，未完成";return j;}
  if(j.stalls>=3){j.strategyChanges=(j.strategyChanges||0)+1;j.stalls=0;j.feedback+="\n監督者已偵測重複停滯：本輪不得重複原方案。先定位根因，採用實質不同的方法，並執行獨立測試；仍未完成不得結案。";}
  j.round++;j.phase="work";
 }else throw Error("Unknown phase");
 return j;
}
function extend(job,extra){
 const n=Number(extra);if(!Number.isInteger(n)||n<1||n>200)throw Error("追加輪次 1–200");
 if(job.status==="done"||job.status==="running")throw Error("已完成或本輪執行中，不可追加");
 const j=JSON.parse(JSON.stringify(job));const wasLimit=j.status==="blocked"&&j.round>=j.maxRounds&&j.phase==="review"&&j.reason==="達輪次上限，未完成";
 j.maxRounds+=n;
 if(wasLimit){j.round++;j.phase="work";j.status="queued";delete j.reason;}
 return j;
}
module.exports={make,step,extend};
