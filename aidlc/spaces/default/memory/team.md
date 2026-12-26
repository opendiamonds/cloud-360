# Team-Level Rules

> This team's affirmed practices and corrections. Loaded after `org.md` as
> strict-additive guidance; contradictions with broader policy are rejected.
> Populated by the practices-discovery affirmation gate. Edit at the gate,
> not directly.
>
> Cloud-360 note: 本層為本專案自有規則（見 ADR-0011），以繁體中文撰寫；
> `org.md` 為 upstream 框架預設層，維持英文。識別字、路徑、指令維持原文。
> 下文的 `<record>/` 是作用中 intent 的 record 目錄簡寫，即
> `aidlc/spaces/<active-space>/intents/<slug>/`。

## Way of Working

### Branch 命名

所有新建分支必須遵循 `<uploader>/<type>/<slug>`：

- `<uploader>`：開分支者慣用的英文小寫 handle（建議與 GitHub username 一致）。Danniel 一律用 `danniel`。
- `<type>`：**一律英文小寫**，限定 `feat`（新功能）、`fix`（bug 修復）、`docs`（純文件／spec）、`chore`（CI、依賴、版本維護）、`refactor`（行為不變的重構）、`test`（測試補強）。
- `<slug>`：英文小寫、連字號分隔、3–5 個詞概述變更目的。

合規範例：`danniel/feat/rbac-permission-matrix`、`danniel/fix/agent-routing-bug`、`danniel/chore/dependency-bump`。
不合規：`feat/aidlc-rules`（缺 uploader）、`Danniel/feat/foo`（大寫）、`danniel/feature/foo`（type 不在清單）、`danniel/feat/foo_bar`（底線非連字號）。

不溯及既往：本規則建立前的既有分支保留原名直到合併。不適用於 `dependabot/*`、`release/*` 等自動產生的分支。

執行 `git checkout -b` / `git switch -c` 前必須先確認 branch name 合規；使用者若下達衝突指令，先提醒衝突並請使用者確認。

**既有分支命名先例**：`git branch -a` 顯示既有 remote 分支多數已呈現 `<name>/<type>/<slug>` 形狀（如 `doreen/feat/a1-nl-to-architecture`、`luojingting/feat/a3-well-architected-review`、`luojingting/fix/a1-issue-fixes`），與現行規則精神一致，只是 uploader 不限 `danniel`。視為既有規則的自然先例，規則本身不需修改。

本輪作用中工作分支 `luojingting/feat/email-mfa-auth` 符合 `<uploader>/<type>/<slug>`。

### Commit message 與 PR 標題

一律使用**繁體中文**，包含 type、描述、body 與 PR 標題（ADR-0010）。格式沿用 conventional commits，但 type 改為中文：









`<type>` 限定下列中文詞，英文對應僅供理解與 branch 命名換算，**不得**寫進 commit message：

| 中文 type | 英文對應 | 用途 |
|---|---|---|
| `功能` | feat | 新功能 |
| `修正` | fix | bug 修復 |
| `文件` | docs | 文件變更（純 markdown / spec） |
| `格式` | style | 純格式調整，不影響行為 |
| `重構` | refactor | 重構，行為不變 |
| `效能` | perf | 效能改善 |
| `測試` | test | 測試補強或修正 |
| `建置` | build | 建置系統、依賴升級 |
| `整合` | ci | CI / CD 設定與 workflow |
| `雜項` | chore | 其他雜項維護 |
| `還原` | revert | 還原先前的 commit |

維持英文不翻譯的部分（識別字或被機器解析的 token）：`<scope>`（如 `(rbac)`、`(deploy)`、`(frontend)`）、`BREAKING CHANGE:` footer 與 breaking 標記 `!`、trailer（`Co-Authored-By:`、`Signed-off-by:`、`Refs:`）、內文中的程式碼／指令／檔名／專有名詞。

範例：







**Branch type 與 commit type 已解耦**：branch 名稱維持英文 type（中文在 `gh` CLI、URL 與部分 CI 工具需 percent-encoding），commit 用中文 type，兩者以上表換算。






適用於人工 commit、AI agent 產生的 commit／PR 標題、CI 自動產生的 commit（`deploy.yml` 的 revert PR、gh-aw workflow 的 push）。不溯及既往；不適用 `dependabot/*` 等第三方工具與 git 預設的 merge commit 訊息。

中文 type 無法被 conventional-commits 生態的預設 parser 解析；未來若接 changelog 產生器需自訂 preset，可用 regex：





### PR 合併方式（Q2 定案：視情況並用）

`org.md` 宣告「squash-merge Bolt branches 進 `ut`」，但既有 PR 實測多以 **`Merge pull request` 合併 commit** 進入歷史，非 squash。訪談定案為 C：**依分支性質分流**，不是全盤改採一種策略：

- **Construction Bolt 分支**：走 **squash-merge**，每個 Bolt 對應 `ut` 上一個 commit，貼合 `org.md` 精神與 delivery-planning 的 Bolt 序列。
- **一般 feature／fix／chore PR**（本專案目前既有 PR 皆屬此類，尚未有正式 AI-DLC v2 Bolt 分支落地）：維持 **merge commit**，如實延續既有實務。

HEAD `7a9da75` 的 `git log -20` 仍以 `Merge pull request #798`、`#796`、`#792`、`#758`、`#762`、`#791`、`#789`、`#755`、`#788` 進入歷史；一般 PR 仍是 merge commit。近期非 merge commit 多數已用中文 type（`功能`／`雜項`／`測試`／`還原`／`修正`／`整合`）。

規則生效前的 PR 標題中英混用（如 `feat(A1): improve workspace chat UX`）不溯及既往；規則生效後的 PR 標題合規率本輪未逐 PR 抽樣。本輪訪談未重開此覆核。

---

## Walking Skeleton

**Q3 定案：`skeleton: off`。**

初答為 C（`skeleton: on`），經訪談內成本確認後改為 A。理由：本專案自 baseline 起已有可運行的 backend／frontend、CI、自動部署（含 rollback 自動化）與 agentic workflow，管線成熟度已超過「需要走 skeleton 驗證端到端管線是否打通」的階段。第一個 Bolt（若走 Construction）照常跑，不需額外一輪 gate 與儀式。

本輪覆核（HEAD `7a9da75`）的規模已不再是舊文的「四道 gate／10 組 agentic workflow」：`ci.yml` 有 **7** 個 job（`gate`、`repo-contract`、`frontend`、`backend`、`memory-schema`、`concurrency`、`docker-build`）；`.github/workflows/` 有 **26** 個 `*.yml`，其中 **11** 個是 `*.lock.yml`。管線成熟度結論仍成立，數字以本輪實算為準。

若未來個別大型 intent（例如引入全新技術層）需要 skeleton 驗證，可在該 intent 的 scope 檔逐案開啟，不需改動團隊預設值。

> **Q1 定案（A）**：260819-cost-finops 雖屬全新 Cost／FinOps 功能域，人工訪談確認該 intent **不開啟** walking skeleton。

> **本輪 Q1 定案（A）— intent `261225-email-mfa-auth`**：即使將引入信箱註冊、寄信與 MFA，仍維持本 intent **`skeleton: off`**。不先做最小切片；第一個 Construction Bolt 照常開工；不改團隊預設值。

---

## Testing Posture

- **Methodology**: custom
- **Methodology evidence**: 本輪 Q2 定案 A，維持 `custom`。Inception 的 `phases/inception.md` 要求 user stories 的 acceptance criteria 使用 Given/When/Then（BDD 形狀）；Construction 不強制先寫失敗測試再寫實作（非 TDD）。Backend 以 `unittest`＋`hypothesis` 覆蓋純函式與部分 HTTP；Frontend 唯一自動化層是 Playwright e2e。已核可的 A／B／C 底線要求變更與測試同一輪落地。驗收條件用 BDD 形狀、Construction 不走 TDD 閘門，兩種節奏並存，故 token 為 `custom`。
- **Ordering**: 變更範圍內的測試義務（含已核可的 A／B／C、本輪 Q5 的寄信 stub、本輪 Q6 的登入 e2e，以及 ADR-0006 點名核心若被本 intent 改到）必須與實作同一 PR 齊備，合併前測試套件須維持綠燈，不得把測試留到後續 PR。

### 既成事實（HEAD `7a9da75` 覆核）

- **Backend 測試框架**為 Python 內建 `unittest` + `hypothesis` + `unittest.mock`，**未使用 pytest**（`backend/requirements.txt` 無 pytest；全庫無 `.coveragerc`／`ruff.toml`／`pyproject.toml`）。CI backend job 以 `python -m unittest discover -s tests -v` 執行。測試 DB 策略見 `backend/tests/helpers.py`：**只在真的沒裝 `psycopg`（v3）時才 stub**；改走 in-memory SQLite；多執行緒路徑另用暫存檔 SQLite；每 session `ensure_role_permissions_seeded(db, force=True)`。規模：`backend/tests/` **154** 個 `*.py`，其中 **148** 個 `test_*.py`。
- **真實 PostgreSQL**：CI `memory-schema` 與 `concurrency` job 使用 `pgvector/pgvector:pg18`；`backend/tests_pg/` 有 **7** 個 `test_*.py`，由 `python -m unittest discover -s tests_pg -v` 執行。`ci.yml` 該步驟註解仍寫「六支檔」，與磁碟上 7 支不一致——註解過期，檔數以實算為準。
- **Redis 測試**：`backend/tests_redis/` 有 **1** 個 `test_*.py`（`test_work_item_lua.py`）＋ `__init__.py`。`.github/workflows/` 對 `tests_redis` **0** 命中。**本輪 Q7 定案（A）**：本 intent 不重開此落差；`tests_redis` 維持不在 CI。若本 intent 用到 Redis，以既有 unit／TestClient 覆蓋應用層。
- **Frontend e2e** 為 Playwright（chromium 單一 project），`retries: process.env.CI ? 1 : 0`。`ui-regression` gh-aw workflow 每 PR 對短生命週期 stack 執行並回報 Kiwi TCMS。**這是真閘門**：讀 `pw-report.json` 的 `.stats.unexpected`，非 0 即 `exit 1`；容忍 `stats.flaky`。現有 e2e **15** 支 `*.spec.ts`。登入頁有自動化碰到（例如 `entry-page.spec.ts` mock `POST /api/auth/login`）；`estimate-workspace.spec.ts` 已存在。主 CI 的 `ci.yml` **不跑** Playwright。
- **Frontend 完全沒有 unit／component 測試框架**：`frontend/package.json` 的 `devDependencies` 無 vitest、無 jest、無 `@testing-library/*`；`scripts` 的測試指令只有 `test:e2e`（另有 `lint`、`build`、型別契約檢查）。前端的唯一自動化驗證層就是 Playwright e2e。已核可決定 D（不引入前端 unit 框架）本輪未重開。
- **Property-based testing**：`backend/tests/` 內 **30** 個測試檔 import hypothesis，合計 **92** 處 `@given(`。其中 `test_work_orchestrator_model.py` import hypothesis 但 `@given(` 為 0（改走 `RuleBasedStateMachine`）。`project.md` ADR-0006 點名的三個 hard-constraint 落點（IaC generator、cost calculator、agent routing）維持原清單。**本輪 Q4 定案（A）**：不擴大 ADR-0006 清單；信箱正規化、OTP／TOTP 驗證沿用一般 unittest，有純函式再視情況加 Hypothesis，不升格為同級 PBT 核心。
- **HTTP 層 TestClient 現況**：`backend/tests/` 有 **42** 個 `test_*.py` 含 `TestClient`。`test_auth.py` 同時有 hypothesis 與 TestClient（`def test_` **14** 處）。`test_me_endpoint.py` 存在。全庫 `backend/**/*.py` 對 `mfa`／`totp`／`otpauth` **0** 命中——MFA 測試不存在，因為功能不存在。
- **完全沒有覆蓋率量測機制**（無 `.coveragerc`、CI `ci.yml` 對 `coverage` **0** 命中）。`org.md` 宣告的「最低 80% line coverage」目前**既無法量測也無法強制，是宣告而非閘門**。本檔不弱化 `org.md` 原文。
- **既有授權測試**：除 service 層（`test_rbac.py` 等）外，已有多支 HTTP／TestClient 授權測試。

### 已核可測試底線（Q4 定案：A + B + C，D 不採）— 持續有效

- **A — 授權矩陣變更需 allow/deny 雙向測試**：任何 `role_permissions` 預設值變更，必須有測試同時驗證「該角色能做到」與「其他角色做不到」。
- **B — 新增或修改 HTTP 端點需 `TestClient` 測試**：斷言其 status code 與 `response_model` 的欄位集合。`get_db` 與 `get_current_user` 為穩定的模組層函式，可用 `app.dependency_overrides` 覆寫。新測試檔放進 `backend/tests/` 即被 `python -m unittest discover -s tests` 撿到。CI 的 OpenAPI drift 檢查會要求同步更新 `openapi.json`（本輪實算 **73** 條 path）。
- **C — 前端資料形狀變更需 e2e 斷言**：用既有 Playwright。
- **D（不採用）— 引入前端 unit／component 測試框架**。

- **Q3 定案（A）— C1 HTTP 消費者的最小授權測試義務**：即使 `role_permissions` seed 未改，第一個 C1 HTTP 端點落地時仍須 allow/deny 雙向 TestClient。此條鎖定 C1／`/api/cost*`，不自動套到本 intent 的認證端點。

### 本輪定案（intent `261225-email-mfa-auth`，訪談 Q2–Q8）

- **Q2 定案（A）**：Methodology 維持 `custom`（見節首）。
- **Q3 定案（A）**：新的登入／註冊／雙因子 HTTP 端點**只套用既有 B**——每個新／改端點測 status 與 `response_model` 欄位集合即可。不比照 C1 追增多向認證案例，也不把「未登入／因子未完成／成功」寫成額外 ALWAYS。
- **Q4 定案（A）**：不擴大 ADR-0006 PBT 核心清單。
- **Q5 定案（A）**：CI 與單元測試一律 stub／mock 寄信埠；真實寄信只走手動＋TCMS。`TESTING.md` 把 CI 無法保證的外部服務列入手動桶，本條與該契約一致。
- **Q6 定案（A）**：本 intent 的 Playwright e2e 最少斷言登入頁出現信箱欄、送出後能進入已登入狀態；若第二因子存在，在同一案走完。不另強制三態挑戰失敗案或註冊／驗證信流程案（那些若存在，仍受既有 C 規則與 B 規則約束，但不因本題升格）。
- **Q7 定案（A）**：本 intent 不把 `tests_redis` 納入 CI。
- **Q8 定案（A）**：`project.md` 的 `tcms-test-cases` Mandated 優先於 classic 計畫的 Skip。本 intent 的 construction 仍須跑完該 stage 四項產出與驗證（覆蓋盤點、手動測案、自動化腳本含突變驗證、`/tcms-verify`）。真實寄信落在「只能手動」桶時，依 Q5 寫入手動測案並同步 TCMS。

### 80% 覆蓋率門檻的定位

**維持 `org.md` 原文，不在本檔弱化或改寫其宣稱。** 如實記載目前無法量測、無法強制的現況，並以 A／B／C 作為現階段變更範圍內、二元可判、零工具成本的實際門檻。導入 `coverage.py` 仍列為待補承載機制，本輪未重開。

---

## Deployment

延伸 `org.md` 與 `project.md` 已定案的部署模型（Construction／Operations 連續、deploy-on-merge 至 `192.168.10.10`，見 ADR-0007／ADR-0008）。

- **CI（`ci.yml`）現況（HEAD `7a9da75`）**：7 個 job，除 `gate` 外皆 `needs: gate` 且彼此並行。
  1. `gate` — 同步回寫探測
  2. `repo-contract` — `validate_repo_contract.py`、`validate_env_contract.py`，以及 cost／pricing／embedding 邊界腳本
  3. `frontend` — `npm ci`、`npm run lint`、`check:types`、`check:ws-types`、`tsc -b && vite build`、spec 不得進 `dist/`
  4. `backend` — import smoke、`dump_openapi.py --check`、`dump_ws_contract.py --check`、`gen_mcp_tools.py --check`、`unittest discover -s tests`
  5. `memory-schema` — 真實 PostgreSQL 套用 `schema_rbac.sql`（並承載部分 schema 斷言）
  6. `concurrency` — 真實 PostgreSQL 列鎖；並執行 `unittest discover -s tests_pg`
  7. `docker-build` — buildx 建 backend／frontend image，`push: false`
- 管線觸發：PR 與 push 到 `main`／`ut`／`danniel/**`／`chore/**`；`concurrency` 取消同 ref 的舊 run。push 對 `aidlc/spaces/*/intents/*/sync-state.json` 做 paths-ignore。
- **誠實限定**：`ci.yml` 註解明寫 `ut` **沒有** required status checks；CI 紅燈是訊號。`main` 僅 `repo-contract` 為必要檢查。本輪未重跑 `gh api` 複驗該註解，標為 skimmed。
- **`tsc -b` 對前後端 schema 落差仍可能無效**：手寫本地 interface 仍可存在。OpenAPI／WS 型別漂移閘門縮窄缺口，但不是零缺口。本輪未重讀 `AdminPage.tsx` 的 `DbUser`，該具體例沿用既有 `team.md`，標為未本輪複驗。
- **`deploy.yml`** 於 PR closed（merge）到 `ut` 或手動 `workflow_dispatch` 觸發，自架 runner `[self-hosted, linux, x64, cloud360]`，30 分鐘逾時，`concurrency: deploy-10-10` 且 `cancel-in-progress: false`。部署 `.env` 由 `render-env.sh` 產生。
- **Rollback**：`rollback` job 還原 last-good、開 revert PR。權限含 `contents: write`。可否再縮窄權限，舊文已記尚未評估；本輪未重評。
- 部署後 `rm -f deploy/.env`。
- 「Require the secrets that must not default」現況要求 `POSTGRES_PASSWORD`、`JWT_SECRET`、`REDIS_PASSWORD`、`MEMORY_DB_PASSWORD`、`OPENROUTER_API_KEY`。這道檢查仍只保護 staging 部署路徑。
- 本 intent 若新增郵件供應商憑證，env-contract／`render-env.sh`／`LOCAL-DEV.md` 同步是既有 blocking 規則的適用。**本輪 Q5 定案（A）**：CI 不打真實郵件供應商；寄信埠在 CI／單元測試 stub。本輪 Q7 定案（A）：不因本 intent 把 `tests_redis` 加進 CI。

### 已知的規則宣稱與機制落差（如實記載，不美化）

- **Secret 掃描（HEAD 已非舊 `team.md` 所述）**：`validate_no_obvious_secrets()` 現為雙軌——(1) 字面 `FORBIDDEN_CONTENT_PATTERNS` 仍掃 `REQUIRED_FILES`（本輪實算 **20** 個 repo 層必要檔）；(2) `SECRET_VALUE_REGEXES` 對 `git ls-files` **全域**掃追蹤文字檔。剩餘缺口：無 gitleaks 類通用高熵規則；執行期回應／log 明文不在 contract 範圍。
- **禁止 production 路徑**：已改為 `git ls-files` 全域掃描（issue #509）。

---

## Code Style

我們依循既有的語言慣例與已生效的檢查工具，並如實記載工具鏈的落差：

- **Frontend**：ESLint 10（flat config：`js.recommended` + `tseslint.recommended` + `react-hooks.flat.recommended` + `react-refresh.vite`）+ `tsc -b`（隨 `npm run build`）。另有 `no-restricted-syntax` 等 error 級契約規則（WS subprotocol、object picker）。CI 只擋 **error**：`npm run lint` = `eslint .`，未加 `--max-warnings 0`。本輪實跑 `npm --prefix frontend run lint` 結果為 **0 errors, 3 warnings**，位置為 `IacWorkspace.tsx:701`、`AssessmentPage.tsx:419`、`WorkspacePage.tsx:357`，皆為 `react-hooks/exhaustive-deps`。這是已知既存狀態，不代表「lint 沒在跑」。**根目錄無 `.prettierrc`**。

- **前端：lint 規則造成的結構約束**（違反即 CI 紅燈）：
  - **Context 拆兩檔**（`react-refresh/only-export-components`）：Provider 元件放 `.tsx`，型別與 hook 放同名 `.ts`。現例 `AuthContext.tsx` + `auth-context.ts`。
  - **資料抓取拆兩層**（`react-hooks/set-state-in-effect`，error）：純抓取函式 → `.then/.catch/.finally` 更新 state → `useEffect` 內 `cancelled` flag。本輪未重讀 `AdminPage.tsx` 全文，樣板沿用既有 `team.md`。
  - **不可就地修改物件**（`react-hooks/immutability`，error）。

- **前端 API 呼叫現況（HEAD `7a9da75`）**：URL 組裝集中於 `src/config/api.ts`（`apiUrl()` / `wsUrl()`）。排除 `src/types/` 後，`fetch(` **81** 處、**24** 支檔；`apiUrl(` **72** 處、**24** 支檔；`Bearer` **53** 處、`Authorization` **59** 處、涉及 **19** 支檔。未集中的仍是認證標頭、401 處理、錯誤解包與回應型別。新增呼叫點時沿用現有形狀（`apiUrl()` + 手寫 header + `res.ok` 判斷 + `data.detail`），不要單點自創抽象。本 intent 改登入頁時，`LoginPage.tsx` 現況即走 `fetch(apiUrl(...))`。

- **Backend（既成事實，非理想）**：沒有 linter、formatter、type checker（無 Ruff、無 Black、無 mypy／pyright；對應設定檔 glob 0 命中）。`org.md` 的 Black／Ruff 預設在 backend 側不成立。
- **Backend 依賴 pin 現況**：`backend/requirements.txt` **24** 個直接套件，其中 **7** 個精確 `==` 釘選：`fastapi==0.111.0`、`pydantic==2.13.4`、`openpyxl==3.1.5`、`checkov==3.4.3`、`mcp==2.3.0`、`sse-starlette==3.0.3`、`mcp-types==2.3.0`；其餘 **17** 個未精確釘選、無 Python lockfile。Frontend 有已 commit 的 `package-lock.json`，CI 用 `npm ci`。導入全面 pin／lockfile 未經本輪訪談定案。
- **TODO／FIXME／HACK／XXX**：本輪掃描排除 `.git`／`node_modules`／`.venv`／`aidlc`／`.claude`／`dist` 後命中 **5** 處，皆為註解範例字串、`mktemp` 的 `XXXXXX`、或測試資料 `XXXX-XXXX-XXXX`，**不是**待辦標記。無死碼區塊本輪未做全庫證明。
- **模組級 docstring**：`backend/services/*.py` **72** 支中 **70** 支有模組 docstring；缺的是 `auth.py`、`design_agent.py`。router 類多為單行摘要（`user_router.py` 仍是單行功能清單）。`agent_router.py` 的契約段樣板本輪未重讀，沿用既有建議。

- **命名慣例**（既成事實）：
  - Python 檔名／router：`snake_case.py`；router 一律 `*_router.py`；WA 引擎一律 `wa_*` 前綴。
  - React：元件與頁面 `PascalCase.tsx`；頁面一律 `*Page.tsx`。
  - 非元件 TS 檔名：已知不一致；新規則仍是 hook 檔 `use*.ts`，其餘 camelCase；`auth-context.ts` 為既存例外。
  - logger 命名：本輪排除註解後，backend 應用碼（不含 tests／`.venv`）`cloud360.<module>` **49** 處、`__name__` **7** 處（`pricing_sdk.py`、`pricing_azure.py`、`pricing_gcp.py`、`collab_router.py`、`design_agent.py`、`agent_router.py`、`diagram_builder.py`）。`progress_channel.py` 已改用 `cloud360.progress_channel`。新模組一律 `"cloud360.<module>"`。
  - `HTTPException`：`user_router.py` 內 `HTTPException(` **33** 處，其中具名 `status_code=` **14**、位置引數形 **19**。仍記為已知不一致，不強制統一；新程式碼沿用所在函式鄰近寫法。

- **後端分層**：分層成熟度依模組家族而異，已知且刻意保留。
  - `review` / `lens` / `wa_*` 以及其後落地的 cost／iac 純函式層：三層形狀；純函式不讀 DB、不連外，是 PBT 落點。
  - `user` / `collab` 家族：無 service 層，商業邏輯直寫 handler。本輪實算 `user_router.py` **1459** 行、`collab_router.py` **754** 行、`brain_gateway.py` **2602** 行。
  - 規則沿用：**新模組／新業務邏輯**一律走三層；**修改 `user_router.py`／`collab_router.py`** 就地沿用既有形狀，不趁機抽 service 層。本 intent 的登入／註冊變更高度可能落在 `user_router.py`；是否為 MFA 新開三層模組屬設計題，不是本 stage 定案。不得在這兩支之外新建「router 直寫商業邏輯」的模組。

- **錯誤處理形狀**：`user_router.py` 本輪實算 `try:` **5**、`except` **8**。本輪未逐塊判讀這 5 處是否仍屬外部依賴邊界。既有慣例文字仍沿用：DB／驗證錯誤直接 `raise HTTPException`；`try/except` 只用在外部依賴邊界且必須降級或記 log，不得靜默。本輪 Q5 定案後，寄信埠屬外部依賴邊界，失敗必須降級或記 log，不得靜默。

- **單一真實來源**：當同一份事實已存在於程式中（角色清單、權限矩陣、schema 欄位），新增第二份物化前必須先確認是否有既有常數或 API 可直接使用。若確實無法避免（如跨語言邊界），新增副本的同一個 PR 必須一併新增鎖住兩者一致的測試；無法寫測試的副本不新增。已知副本清單本輪未逐項重核。

- **Q4 定案（A）— C1 Cost 功能域的三層形狀與純函式約束**：`cost_router`（HTTP 層，FastAPI router）→ `cost_service`（業務協調，可讀 DB）→ 純函式 `cost_calculator`（計算核心，不讀 DB、不連外、不 raise `HTTPException`）+ 獨立 `pricing_client`（外部計價 Port，包裝 `httpx`）。禁止把 cost 邏輯寫入 `user_router.py` 或 `wa_rule_engine.py`；`cost_calculator` 模組內禁止 import `httpx`、任何 DB session 型別，以及 `HTTPException`——這是 ADR-0006 PBT 約束能在計算核心起作用的結構前提。**ADR-0017 §1–§2、§4＋§8 修訂**：三層形狀與純函式禁令保留，純函式層由 `cost_calculator` 改錨至估價表解析器（解析 AWS CSV／Azure XLSX／GCP CSV），PBT 約束原樣移轉。`pricing_client` 於 §1 廢止後由 §8 恢復，職責改為 agent 按需查價的 Port（只對公開免帳號端點），不再是取價主路徑。

- **Q2 計價 API 規範（交叉參照 `discovered-rules.md` Forbidden）**：`pricing_client` 一律只對接公開免帳號的計價端點（如 AWS Pricing API 公開 endpoint）；禁止使用需雲端供應商帳號憑證的 Cost Explorer、Billing API 或同類 API。完整約束見 `discovered-rules.md ## Forbidden ## C1 計價 API`。**ADR-0017 §3、§4＋§8 修訂**：本條原樣有效。估價一律來自上傳的官方估價表，不得以自動取價產生估價；agent 得經 `pricing_client` 查公開免帳號端點確認現價，結果只寫入建議文字。需帳號憑證者（含走 IAM 的 boto3 Pricing Query API）仍全禁。**ADR-0018 §1＋§2 再修訂**：**目錄價類**的需憑證端點解禁——AWS Price List Query API（IAM，權限限於 `pricing:GetProducts`／`DescribeServices`／`GetAttributeValues`）、GCP Cloud Billing Catalog API（API key 須綁定該 API）；Azure 維持公開 Retail Prices 不變。**帳單與用量類**（Cost Explorer、Cost and Usage Report、Cost Management、Billing Export）**維持全面禁止**——此禁令是前者得以解禁的對價，不得一併放寬。`pricing_sdk.py` 與 `boto3` 由「確定刪除」改為保留。

- **本 intent 相關的既成登入形狀（只記載，不設計）**：帳號識別字是 `users.username`；`LoginPage` 標籤為帳號；JWT `sub` 為 username；token 存 `sessionStorage`。信箱、寄信、MFA 在 HEAD 皆不存在。新模組若落地，logger／三層／TestClient／e2e 義務沿用上列已核可規則與本輪 Q3／Q5／Q6 定案。
## Forbidden

- ❌ **不得產生雙語分段**：文件不得保留或新增 `## 中文版` / `## English Version` 標題；文件為單一語言（繁體中文）。`scripts/validate_repo_contract.py` 會擋下 record 內殘留的 `## English Version`（CI 紅燈）。
- ❌ **不得自動寫 decisions log**：使用者沒有明確要求時，不要寫 `<record>/decisions-log.md`。AIDLC 階段事件由引擎寫進 `<record>/audit/` 的 per-clone shard，不要手動編輯；架構級決策開 ADR。舊的 per-turn `.ailog/` 機制已於 PR #17 整體移除，不得重建。
- ❌ **不得把敏感資料寫進任何 log 或決議紀錄**：token、API key、production credential 一律遮罩為 `[REDACTED]` 並提醒使用者。

## Mandated

- ✅ **文件語言：繁體中文**（ADR-0009，取代 upstream 的 bilingual-docs 與 ADR-0005）。AI-DLC 工作產出（`aidlc/spaces/*/intents/**/*.md`）、`CLAUDE.md`、`aidlc/spaces/*/memory/team.md`、`aidlc/spaces/*/memory/project.md` 一律繁體中文。例外：程式碼、指令、識別字、專有名詞維持原文；upstream 框架自身的英文檔（`.claude/**`、`aidlc/spaces/*/memory/org.md`、`phases/*.md`）不在此限。修改既有文件時，若見殘留英文版分段一併清除。
- ✅ **決議紀錄（on-demand）**：當使用者**明確要求**記錄當下對話的決議時（「記錄這個決議」、「把這個決定記下來」、「log this decision」等；以判斷而非死記字串，不確定就先反問），把決議追加到 `<record>/decisions-log.md`，append-only、繁體中文，每筆為 H3：

  ```markdown
  ### YYYY-MM-DD HH:MM:SS +TZ — <短標題（5–10 字）>

  **Decision / 決議**: <1–3 句獨立可懂的決議內容>
  **Context / 背景**: <為何有這個決議；簡短背景>
  **Trigger / 觸發語**: <使用者要求記錄時的原文>
  **Related / 相關**: <PR、ADR、branch、commit、issue 連結；無則 N/A>
  ```

  短標題概述決策本身，不要寫成「使用者問 X」。Decision 區塊要能脫離對話上下文獨立理解。
- ✅ **小步前進**：每個 stage 完成後產出 stage-completion summary，附 extension compliance（compliant / non-compliant / N/A 與理由），等使用者確認再進下一階段。
- ✅ **問題格式**：向使用者提問時使用 A/B/C/D/E 多選題與 `[Answer]:` tag。
- ✅ **內容驗證**：建檔前驗證 Mermaid 語法、ASCII 圖與特殊字元跳脫；Mermaid 一律附文字 fallback。

## Corrections

<!-- Self-learning loop appends here. -->
- 下游 stage 經人工確認的語意變更（如欄位語意由「最後登入」重新定錨為「最後活動」），不回改已核可的上游 artifact；以該 stage 問題檔的確認紀錄為準向下游傳遞，避免重開上游的核可狀態 (learned 2026-08-03) <!-- cid:feasibility:c3 -->
