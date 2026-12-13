# 手動測試案例 — 大腦入口 UX（大功能／推薦／共享專案）

> Intent：`261213-brain-entry-ux`（bugfix）
> 由 `tcms-test-cases` stage 產出。本檔是手動案例的**授權來源**；同步進 TCMS 後以 TCMS 為主檔。
> 本 intent 未跑 `user-stories`；追溯以 `requirements.md` 的 FR／NFR 編號代替 user story id。

---

## 覆蓋盤點

本 intent 引入或改變的外部可觀察行為共 **14 項**。分桶：

| 桶 | 數量 |
|---|---|
| 已自動化 | 12 |
| 待自動化 —— 本 stage 新寫腳本 | 0 |
| 待自動化 —— open item | 0 |
| 只能手動 | **2** |
| 無法分類 | **0** |

### 已自動化（12 項）

逐項測試名稱見 `automation-test-plan.md`。以下**不另寫手動案例**。

| # | 行為 | 需求 |
|---|---|---|
| A-1 | 入口卡片＝有權限頂層大功能（非六張範例句）；不含專案／系統管理 | FR1.1、FR1.2 |
| A-2 | 無權限子服務／整組不顯示 | FR1.2、NFR4 |
| A-3 | 點可交辦子服務送出結構化 `capability`，略過意圖猜測 | FR2.2 |
| A-4 | IaC 子服務導向對應頁，不送 user_message | FR2.3 |
| A-5 | 回絕或開始輸入收起子服務清單 | FR2.4、FR4.1 |
| A-6 | 自行輸入（mock）得到 ≤3 推薦；可選定交辦或導頁 | FR4.1–FR4.2 |
| A-7 | 推薦導頁項直接前往該頁 | FR4.2、FR2.3 |
| A-8 | 被分享專案／系統在切換對象可選 | FR3.1、FR3.2 |
| A-9 | 推薦純函式／PBT／權限過濾／排除組 | FR4、NFR3 |
| A-10 | 閘道 recommend／delegate／navigate 與 entry capability | FR2、FR4、NFR5 |
| A-11 | hierarchy 共享專案 allow／deny | FR3.2、FR3.4 |
| A-12 | 前後端目錄 NavDrift | FR1.2、NFR4 |

### 只能手動（2 項）

| # | 行為 | 為何不能自動化 |
|---|---|---|
| M-1 | staging 真實路由下，自行輸入一句模糊需求後出現最多三個有權限推薦提示（可含導頁），而不是只丟「我不確定你指的是哪一件事」且無引導 | 每跑一次都要花錢（真實 Decisions／LLM）；`ui-regression` 刻意不觸 LLM；mock 只能驗契約形狀（A-6、A-10） |
| M-2 | staging 上從入口點「架構」→「架構設計」後，真實交辦出現工作項「處理中／完成」，且不先出現糊塗反問卡 | 真實 agent 交辦與費用；e2e 只 assert 送出 `capability` 框（A-3），不連真實編排 |

---

## TC: staging 自行輸入模糊需求後出現最多三個有權限推薦提示

- plan: Cloud-360 大腦入口 UX（手動）
- priority: P1

### 目的

回歸案例。保護 FR4.1–FR4.4：staging 上使用者自行輸入一句意圖不明的需求時，大腦必須回最多三個有權限且相關的功能推薦（可點交辦或導頁），**不得**只留下無法行動的「我不確定你指的是哪一件事」且沒有任何可點提示。

### 背景

1. **症狀**：使用者在入口輸入列打一句話送出後，只看到「我不確定你指的是哪一件事」與最多三個可路由能力候選，或完全沒有可點引導，不知道該選哪個側欄功能。
2. **錯誤訊息／畫面文字逐字**：`我不確定你指的是哪一件事`（舊 `kind=intent` 提示）；修後推薦卡應為可理解的推薦引導（`kind=recommend` 路徑），候選標籤為大腦慣用名（例如「架構設計」「成本分析」「Terraform 產出」）。
3. **既有自動化層為何沒抓到**：Playwright／閘道測試對 WS 使用 stub／mock 固定回傳 recommend 形狀，從不呼叫真實 Decisions／LLM；六道 CI 閘門全綠時仍放行「真實路由仍走舊糊塗反問」這類缺陷。單元層已守純函式與 stub 閘道（A-9、A-10），本案例守的是真實模型＋真實閘道＋真實畫面。

### 受測介面

- API: `POST /api/auth/login` → 200 — 登入取得 token
- UI: `/` — 大腦入口頁：`brain-entry-page`、輸入列 `brain-input`、對話區反問卡 `brain-clarify`
- 外部相依: OpenRouter／Decisions（staging 需有可用路由金鑰）

### 前置條件

1. 本修正已部署到 staging（`https://cloud360.danniel.cc`）。
2. 測試帳號具 K1 view，且至少具備架構（A1 或 `canArch view`）與成本（C1）其中一項 view；帳密依團隊 staging 測試帳號，不寫入本檔。
3. 瀏覽器無殘留其他使用者 session；登入後落在 `/`。
4. 費用：本案例會呼叫至少一次真實路由／LLM。

### 測試步驟

| # | 操作 | 預期結果 |
|---|---|---|
| 1 | 以測試帳號登入 staging | 落在 `/`，看得到 `brain-entry-page`；連線離開「連線中」骨架 |
| 2 | 在輸入列送出「幫我弄一下那個東西」 | 對話區出現反問／推薦卡（`brain-clarify`）；提示文字**不是**單獨留下無法點選的糊塗句而無候選 |
| 3 | 數推薦候選按鈕（`brain-clarify-candidate-*`） | 候選個數為 1～3；每個標籤是大腦慣用名（例如「架構設計」「成本分析」），**不得**出現「專案管理」「使用者角色」等系統管理文案 |
| 4 | 點「都不是，我再講一次」（或同等回絕） | 該推薦卡變淡化／停用（`data-state` 非可選）；焦點可回到輸入列，可再輸入 |

### 通過條件

- 步驟 2–3：出現 ≤3 個有權限推薦候選，且不含專案／系統管理文案。
- 步驟 4：回絕後卡進入結束態，輸入列仍可用。
- 兩人獨立執行不會對「有沒有可點推薦」得出相反結論。

### 失敗徵兆與對應肇因

| 徵兆 | 可能肇因 |
|---|---|
| 仍只有「我不確定你指的是哪一件事」且候選是舊三能力、無導頁 | 閘道未走 `_recommend_intent`／仍發 `kind=intent` |
| 候選超過 3 個 | `MAX_RECOMMENDATIONS` 或前端未截斷 |
| 出現無權限或系統管理項 | 權限過濾未套 `can`／`canArch` 同源 |

### 追溯

- 實作：`backend/services/brain_gateway.py`、`backend/services/brain_entry_services.py`、`frontend/src/components/brain/ClarifyCandidates.tsx`
- 自動化對應：`frontend/tests/e2e/brain-entry-ux.spec.ts` › `自行輸入得到最多三個推薦並可選定`（mock）；`tests.test_brain_entry_recommend`（純函式／閘道 stub）
- PR／commit：本分支 `luojingting/feat/ux-updates`
- User story：FR4

---

## TC: staging 從入口架構卡交辦架構設計不先出現糊塗反問

- plan: Cloud-360 大腦入口 UX（手動）
- priority: P1

### 目的

回歸案例。保護 FR1.4／FR2.2：staging 上點入口「架構」→「架構設計」後，必須直接交辦架構設計（出現工作項），**不得**先進入「我不確定你指的是哪一件事」的自由文意圖猜測。

### 背景

1. **症狀**：點入口範例卡只把句子填進輸入框；或送出後先跳出糊塗反問，使用者以為點卡沒有交辦。
2. **錯誤訊息／畫面文字逐字**：舊行為常見 `我不確定你指的是哪一件事`；修後應直接看到交辦相關提示（例如工作項「處理中」或「已交給…」類 token），且**不得**在交辦前先出現該糊塗反問卡。
3. **既有自動化層為何沒抓到**：e2e 只 assert 送出帶 `capability` 的 WS 框（mock 連線），不跑真實 work_orchestrator／agent；CI 不付 LLM 費用，看不見真實交辦是否被舊 classify 路徑蓋掉。

### 受測介面

- API: `POST /api/auth/login` → 200 — 登入取得 token
- UI: `/` — 入口：`brain-empty-card-architecture`（或同等架構大功能卡）、子服務清單、工作項列
- UI: `/workspace` — 若交辦成功後需確認圖／作業對象時可開（本案例以工作項為主）

### 前置條件

1. 本修正已部署到 staging。
2. 測試帳號具 K1 與架構設計所需 view／edit（A1／`canArch`）。
3. 脈絡列可選一張**可拋棄**的測試架構圖（或系統），避免污染正式資料。
4. 費用：會觸發真實架構設計 agent。

### 測試步驟

| # | 操作 | 預期結果 |
|---|---|---|
| 1 | 登入 staging 並落在 `/` | 看得到大功能卡「架構」（`brain-empty-card-architecture` 或可見標籤「架構」），**看不到**「專案管理」「系統管理」作為入口大功能卡 |
| 2 | 點「架構」大功能卡 | 立刻展開子服務清單（含「架構設計」），輸入框**不必**先被填入範例句才算完成 |
| 3 | 點「架構設計」 | **不得**先出現提示為「我不確定你指的是哪一件事」的反問卡；應開始交辦（工作項列出現「處理中」或同等交辦中狀態，或對話出現已交辦說明） |
| 4 | 等待至多 3 分鐘看工作項 | 工作項能力為架構設計相關；若失敗，失敗原因不是「因為先走了糊塗反問所以沒交辦」 |

### 通過條件

- 步驟 2：點大功能立即出子服務，不是只填字。
- 步驟 3：交辦路徑上不插入舊 `intent` 糊塗反問。
- 二元可判：有／無糊塗反問卡、有／無交辦中工作項。

### 失敗徵兆與對應肇因

| 徵兆 | 可能肇因 |
|---|---|
| 點卡只填 draft | `EntryEmptyState` 仍走舊 `onPick(text)` |
| 先出糊塗反問 | 未帶 `capability` 或閘道忽略結構化欄位仍 `classify` |
| 出現無權限的子服務 | 未用共用 `featureGroups`＋`can`／`canArch` |

### 追溯

- 實作：`frontend/src/components/brain/EntryEmptyState.tsx`、`frontend/src/nav/featureGroups.ts`、`backend/services/brain_gateway.py`
- 自動化對應：`frontend/tests/e2e/brain-entry-ux.spec.ts` › `點可交辦子服務送出結構化 capability`；`tests.test_brain_entry_recommend.GatewayRecommendTest.test_entry_pick_skips_routing_and_dispatches_the_capability`
- PR／commit：本分支 `luojingting/feat/ux-updates`
- User story：FR1、FR2
