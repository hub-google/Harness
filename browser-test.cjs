"use strict";
const {chromium}=require("playwright"),assert=require("node:assert/strict"),fs=require("node:fs"),os=require("node:os"),path=require("node:path"),net=require("node:net"),{spawn}=require("node:child_process");
async function main(){
 const tmp=fs.mkdtempSync(path.join(os.tmpdir(),"harness-ui-")),socket=net.createServer();
 await new Promise(r=>socket.listen(0,"127.0.0.1",r));const port=socket.address().port;await new Promise(r=>socket.close(r));
 const base="http://127.0.0.1:"+port,child=spawn(process.execPath,[path.join(__dirname,"server.cjs")],{env:{...process.env,HARNESS_PORT:String(port),HARNESS_DATA:tmp,HARNESS_CONFIG:""},stdio:"ignore"});
 let browser;
 try{
  const end=Date.now()+10000;while(Date.now()<end){try{if((await fetch(base)).ok)break}catch{}await new Promise(r=>setTimeout(r,100));}
  browser=await chromium.launch({headless:true});const context=await browser.newContext({viewport:{width:1440,height:1000},acceptDownloads:true});const page=await context.newPage();
  const errors=[];page.on("pageerror",e=>errors.push(e.message));
  await page.goto(base);await page.getByText("GPT：未設定｜Gemini：未設定｜獨立驗證器：未設定",{exact:true}).waitFor();
  await page.locator("#goal").fill("UI 驗收：追加開發輪次");await page.locator("#rounds").fill("1");await page.locator("#demo").click();
  const job=page.locator("#jobs > section").filter({has:page.getByRole("heading",{name:"[模擬] UI 驗收：追加開發輪次",exact:true})});
  await job.getByText("達輪次上限，未完成",{exact:true}).waitFor({timeout:15000});
  page.once("dialog",dialog=>dialog.accept("1"));
  await job.getByRole("button",{name:"追加輪次",exact:true}).click();
  await job.getByText("第 2 輪 / 2 · done · review",{exact:true}).waitFor({timeout:15000});
  await page.getByRole("link",{name:"開啟多代理研究中心 →"}).click();await page.waitForURL("**/research");
  await page.locator("#goal").fill("UI 驗收：研究工作流程示範");await page.locator("#criteria").fill("完整證明\n獨立驗證");await page.locator("#lanes").fill("4");
  await page.locator("#demo").click();await page.getByText("驗證完成分支：",{exact:false}).waitFor({timeout:15000});
  assert.equal(await page.locator("#projects article").count(),4);assert.ok(await page.getByText("[模擬] UI 驗收：研究工作流程示範",{exact:true}).isVisible());
  fs.mkdirSync("ui-evidence",{recursive:true});await page.screenshot({path:"ui-evidence/research-demo.png",fullPage:true});
  const downloadPromise=page.waitForEvent("download");await page.getByRole("button",{name:"匯出研究紀錄",exact:true}).click();const download=await downloadPromise;const p=path.join(tmp,"export.json");await download.saveAs(p);const data=JSON.parse(fs.readFileSync(p,"utf8"));assert.equal(data.demo,true);assert.equal(data.status,"done");assert.ok(data.lanes.some(l=>l.history.length>3));
  await page.locator("#goal").fill("UI 驗收：真實任務未接入");await page.locator("#lanes").fill("2");await page.locator("#create").click();await page.getByText("等待接入",{exact:false}).first().waitFor({timeout:15000});
  const project=page.locator("#projects > section").filter({has:page.getByRole("heading",{name:"UI 驗收：真實任務未接入",exact:true})});await project.getByRole("button",{name:"暫停",exact:true}).click();await project.getByText("暫停",{exact:true}).first().waitFor();
  await project.getByRole("button",{name:"恢復／重新調度阻塞分支"}).click();await project.getByText("等待接入",{exact:false}).first().waitFor({timeout:15000});
  await page.screenshot({path:"ui-evidence/research-waiting.png",fullPage:true});
  assert.deepEqual(errors,[]);console.log("PASS Chromium navigation, project creation, simulation, export, real waiting, pause/resume and screenshot");
 }finally{if(browser)await browser.close();if(child.exitCode===null){const done=new Promise(r=>child.once("exit",r));child.kill();await done}fs.rmSync(tmp,{recursive:true,force:true})}
}
main().catch(e=>{console.error(e);process.exitCode=1});
