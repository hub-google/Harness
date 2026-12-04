# Harness｜Colab 優先
[在 Google Colab 開啟控制台](https://colab.research.google.com/github/hub-google/Harness/blob/main/Harness_Colab.ipynb)

無須 Windows 安裝，不使用公開穿隧。實際 AI 自動執行仍須兩家服務各自允許的網頁端 runner；下列驗收不會連線到 GPT 或 Gemini。

### 不用憑證的驗收
1. 在未預先設定 runner 的 Colab 執行階段，只執行第一個程式格。應顯示 GPT、Gemini 和獨立驗證器均「未接入」。不要執行使用範例網址的 Gateway 程式格。
2. 按「流程模擬」。使用預設驗收條件時，第一輪退回、第二輪通過，任務明確標記「模擬」。這只能證明調度流程，不代表真實模型或專案已完成。
3. 如要驗證續跑，可先將 `HARNESS_DATA` 設為已掛載的私有持久化資料夾。使用同一路徑重新執行第一個程式格，確認原任務、狀態及輪次仍在。預設 Colab 暫存可能隨執行階段回收，匯出也不代表服務可常駐。

# Monster Harness — v0.1
獨立 GitHub 專案 hub-google/Harness 的本機任務調度器。無付費 AI API 金鑰、無自動擷取消費者網站、無登入憑證匯出。不依賴 LINE 或 ChatBot 專案。

## 啟動
Node.js 22.13+，無 npm 依賴。於此資料夾執行 `node server.cjs`，開啟 http://127.0.0.1:8765 。Windows 雙擊 `start.cmd` 即可啟動本機服務並開啟控制台；Colab 為可選，不是本機版的依賴。
測試：`node test.cjs`。按「執行模擬示範」可檢查第一輪失敗、退回、第二輪通過。模擬結果明確標示，不代表真實專案。
完成授權接入後才建立真實自動任務，填入 PRD 驗收項目並指定執行與監督角色。兩個角色使用獨立的會話 ID。

## 自動執行
本機工作機每秒尋找待執行任務；執行者 → 獨立驗證 → 監督者 → 不通過則自動退回。只有全部條件及驗證通過才能完成。連續三次相同缺失會要求改變做法，達輪次上限或執行狀態不明時則停止，不假裝完成。任務預設保存在 `.state/jobs.json`；重啟時未確定外部變更的執行標示為阻塞。控制台僅允許 localhost。
未配置獲服務授權的 runner 時，真實任務不會自動呼叫模型。獲授權的 runner 可透過本機設定檔接入；本系統不內建付費模型 API 或未授權的消費者網頁擷取。放置不會提交到 Git 的 `harness.local.json`，或設定環境變數 HARNESS_CONFIG 指向本機 JSON：
```json
{"providers":{"GPT":["/path/to/authorized-gpt-runner"],"Gemini":["/path/to/authorized-gemini-runner"]},"verify":["/path/to/project-verifier"],"cwd":"/path/to/workspace","timeoutMs":600000}
```
此為介面範例，非已存在的 runner。以 stdin 傳入一行 JSON（jobId,role,provider,sessionId,round,prompt,criteria,verification），stdout 回傳 JSON：work 為字串；verify 為 {"passed":true,"evidence":"真實測試日誌與 commit"}；review 為 {"pass":true,"checks":{"C1":true},"findings":""}。runner 路徑僅由本機使用者設定，不由模型生成；verify 應獨立執行測試並保存證據。手動驗證需使用者明確確認，並標示人工。
消費者網頁自動擷取受服務條款限制；未獲授權的自動網頁接入不提供。不規避限流、驗證或登入限制。不得把網頁捷徑或模擬當成真實無人監督驗收。

## 驗收狀態
已通過本機核心測試、HTTP 重啟及 SQLite 持久化測試，以及使用測試資料的 Chromium 操作驗收。[核心與持久化紀錄](https://github.com/hub-google/Harness/actions/runs/47272689563) · [Chromium 驗收](https://github.com/hub-google/Harness/actions/runs/47272689594)

尚未完成：實際兩家網頁版全自動授權接入、真實 Colab 帳號與 XTANK 端到端、跨機器分散式執行、工作區隔離及證據簽章。Colab 不保證常駐；CLI、付費模型 API 和模擬都不算真實網頁版驗收。


## 研究中心（v0.2）
在本機首頁開啟「多代理研究中心」，或瀏覽 http://127.0.0.1:8765/research 。支援 2–20 分支、每分支 1–500 輪、1–720 小時總預算、獨立方向、GPT/Gemini 交叉審查、分支成果共享、失敗退回、持久化、暫停、重啟恢復、JSON 匯出。配置 researchConcurrency（預設 4，上限 20）。只有獨立驗證器成功及全部固定條件通過，才能完成；時間或輪次耗盡不是完成。模擬永遠標示 DEMO。

研究 runner 是純研究、無外部副作用的本機授權執行器；既有 providers 設定沿用，輸入額外包含 laneId、goal、candidate，sessionId 依分支與角色隔離。explore 回傳 {"summary":"推導及下一步","candidate":null}（完整候選解才填字串）；review 回傳 {"pass":false,"checks":{"C1":false},"findings":"漏洞"}。researchVerify 須由使用者在本機配置可信的獨立命令，收到候選解、固定目標及條件，回傳 {"passed":true,"evidence":"真實驗證紀錄"}。不得以 AI 自評替代。缺少驗證器時不能手動填通過。數學研究建議以固定、經數學家確認的 Lean 定理聲明、固定工具鏈、禁止未證公理/ sorry、隔離執行的驗證程序作為 researchVerify；目前沒有內建 Lean 執行環境或完成此驗證器。未知 runner 錯誤阻塞分支，不重送可能已提交的外部請求。

測試：`node research-test.cjs`、`node research-store-test.cjs`。研究 UI 的本機 Chromium 操作已通過；仍待真實網頁授權 runner、完整 Lean/Mathlib 驗收、跨機器協調和實際 XTANK 驗收。


## Lean 4 獨立驗證器（v0.3）
使用 `lean-runner.cjs`，不信任 AI 的自評。先在自己控制的 Docker 映像預裝 Lean 4 / Mathlib，確認 `lean`、`/bin/sh` 可供非 root 使用者在唯讀、離線容器中執行。映像需固定 digest 或本機 image ID，不自動拉取。複製 `lean-verify.example.json` 為本機 `lean-verify.local.json`，填入經獨立確認的目標文字、固定定理聲明與條件（必須與控制台完全一致），以及映像 ID。於 HARNESS_CONFIG 的本機 JSON 設定 `"leanVerify":["node","/absolute/path/lean-runner.cjs","/absolute/path/lean-verify.local.json"]`，重啟後選擇 Lean 模式。候選解僅允許 proof term，不是完整 Lean 檔案；檢查退出碼及 `#print axioms` 白名單（propext、Classical.choice、Quot.sound）。禁止任意新增公理、sorry 及 native_decide；Docker 離線、唯讀、非 root、有限記憶體。這是防禦性驗證原型，字元檢查不是完整 Lean parser，不能視為可安全執行敵意程式的保證；仍須可信映像、人工確認題目形式化、依賴及安全審查。實際 Lean Docker 尚未在本次環境跑過。
測試命令：`node lean-test.cjs`（協定檢查），`node integration-test.cjs`（HTTP、重啟、拒絕偽造驗證、匯出）。


## 長時間研究的 SQLite 儲存
研究中心改用 Node.js 22.13+ 內建 SQLite（不需 npm 套件）。工作狀態與逐輪研究事件分表，使用 WAL、交易與增量寫入；記憶體只保留每分支最近 20 筆，完整歷史從 SQLite 匯出。既有 .state/research.json 會在首次啟動自動匯入，原檔保留作備份。原開發控制台的 jobs.json 仍沿用。
Lean 基礎映像：`docker build -f Dockerfile.lean -t harness-lean:4.19.0 .`；此映像只有 Lean 標準庫，Mathlib 需另備。真實驗證 workflow 與 SQLite 測試分開；SQLite 測試通過不代表已接入模型。


## 研究不中斷與限流處理
研究預算耗盡時保留全部資料，控制台可追加時間及輪次，不需重建任務。到期的執行中回覆失效，避免過期結果覆蓋新狀態。獲授權的純研究 runner 可回傳 `{"retry":{"safeToRetry":true,"afterSeconds":60,"reason":"provider cooldown"}}`，僅在確認未送出或未產生副作用時使用；控制台遵守同 provider 冷卻時間，最多五次連續重試，未知故障保持阻塞，避免不受控重複提交。這不是增加模型額度或規避限制的機制。

## 網頁版 API Gateway（目前為傳輸層）
Colab Notebook 可設定自建 HTTPS Gateway，Harness 統一傳送 GPT / Gemini 任務，不再提供 CLI 或模型 API key 接入。
`web_gateway.py` 提供本機 HTTP POST `/v1/harness/run`，分流到兩個**另行取得服務授權**的網頁端 adapter。每個 adapter 接收 JSON：requestId, provider, jobId, sessionId, role, round, prompt, criteria, verification；回覆 JSON 為 {"requestId":"原請求 ID","result": ...}。work result 為字串；review/explore 為約定 JSON。Gateway token 與 adapter token 是自建服務憑證，不是模型 API key。HTTP 僅允許 loopback，遠端必須 HTTPS；無重導向、無自動重試、每 provider 一個進行中請求。未知失敗阻塞而不是重送。

啟動 Gateway 需要設定 HARNESS_WEB_GATEWAY_TOKEN（至少 32 字元），以及兩個已授權 adapter 的真實 URL：
```sh
python web_gateway.py --gpt-endpoint https://your-gpt-adapter.example/run --gemini-endpoint https://your-gemini-adapter.example/run
```
此命令是自建 Gateway 伺服器，不是 AI CLI。Colab 如使用同一執行階段的 gateway 可填 http://127.0.0.1:8766/v1/harness/run；若不同機器需自己控制的 HTTPS gateway。上游範例網域不是可用服務。已有獲授權的 Gateway 時，可在私人 Notebook 的隱藏輸入欄輸入其 token；不要把 token、Cookie 或登入憑證放進程式格、Git、日誌或聊天。
**尚缺：** ChatGPT/Gemini 消費者網頁的實際授權 adapter、真實帳號端到端、長時間執行驗收。未取得授權不得擷取消費者網頁輸出或使用私人端點。測試 `python -m unittest web_gateway_test web_gateway_e2e_test` 使用兩個本機假網頁接入端點，驗證實際 Harness 工作機、Gateway 分流、GPT／Gemini 角色交換、會話隔離、獨立驗證器及不明失敗不重送；不包含真實 AI 帳號或網頁連線。

## 開發監督不中斷
到達設定的輪次上限後，可在 Colab 追加輪次並沿用完整進度。未知執行器錯誤、登入失效及外部副作用不明時仍阻塞，不自動重送。控制台顯示最近活動與策略切換數，並明確區分授權網頁 Gateway 模式與網頁人工交接。

## 本機設定與安全續跑
控制台顯示 GPT、Gemini 和獨立驗證器的「已設定／未設定」；這只檢查接入設定，不等於真實帳號或模型已連線。最多輪次可以在控制台追加，原任務與歷史不會被重建。換入已設定的 runner 後，先前從未開始的等待階段會在正常重啟後繼續；已送出與否不明的階段不會自行重送。

正常暫停後可以直接恢復。若上次請求是否已送出或是否改動外部資料不明，先核對舊請求和外部變更。確認可以安全重跑後，才使用本機對話框或 Colab 的獨立勾選欄恢復；人工驗證的勾選不等於同意重跑。開發工作暫時無法寫入進度時，只重試寫入，不會重送已執行的階段。
