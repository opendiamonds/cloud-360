# 查證證據（Evidence）

> practices-discovery 產物｜intent `261225-email-mfa-auth`｜HEAD `7a9da75`（`7a9da7599a3743e2c21e6f102f7794ddcd5e9242`）｜整合 2026-12-25T17:38:32Z
>
> Collaborators 關閉，無 contribution 檔。本檔記錄查閱、漂移、訪談定案與仍未解的不確定項。
> 數字皆來自 lead 草稿輪實際執行的命令或讀檔；整合輪未重跑計數。

---

## 1. 本輪查閱

### 規則與 stage

| 來源 | 深度 |
|---|---|
| `aidlc/spaces/default/memory/org.md` | 讀 Way of Working／Walking Skeleton／Testing／Deployment／Code Style |
| `aidlc/spaces/default/memory/team.md` | 五節全文＋Mandated／Forbidden，作為 re-run 基線；整合輪補讀 C1／ADR-0017／ADR-0018 兩段以免 promote 漏寫 |
| `aidlc/spaces/default/memory/project.md` | Testing／Deployment／Mandated／Forbidden／Decided；`tcms-test-cases` Mandated 全文 |
| `aidlc/spaces/default/memory/phases/inception.md` | 全文 |
| `.claude/aidlc-common/stages/inception/practices-discovery.md` | Step 1–2（草稿）與 Step 5（整合） |
| `<record>/aidlc-state.md` | Brownfield、classic、collaborators off |
| RE handoff `inception/reverse-engineering/developer-scan.md` | 登入現況、測試目錄、CI job 清單 |
| codekb `cloud_brain/{code-structure,technology-stack,dependencies,code-quality-assessment,architecture,business-overview}.md` | 各讀開頭與本 intent 相關段 |
| 訪談檔 `practices-discovery-questions.md` | Q1–Q8 皆 `[Answer]: A` |

知識預載：`.claude/knowledge/aidlc-shared/` 9 份、`.claude/knowledge/aidlc-pipeline-deploy-agent/` 3 份已讀。space 下對應 knowledge 目錄為空。

未讀、未改：`<record>/inception/practices-discovery/memory.md`（orchestrator 日記）。

### 工作區與管線

| 來源 | 本輪動作 |
|---|---|
| `git rev-parse HEAD`／`git branch --show-current` | HEAD `7a9da7599a3743e2c21e6f102f7794ddcd5e9242`；分支 `luojingting/feat/email-mfa-auth` |
| `git log -20 --oneline` | 近期皆為 merge commit 進歷史＋中文 type 功能 commit |
| `.github/workflows/ci.yml` | 讀 job 清單與關鍵 step；7 個 job id |
| `.github/workflows/deploy.yml` | 讀觸發、concurrency、secrets 步驟、rollback、`rm -f deploy/.env` |
| `.github/workflows/ui-regression.lock.yml` | 只核對 `stats.unexpected` 閘門；其餘 lock 檔未深讀 |
| `backend/requirements.txt` | 全文；24 套件、7 個 `==` |
| `frontend/package.json` | scripts 與是否含 vitest／jest／testing-library |
| `frontend/eslint.config.js` | 讀規則區塊 |
| `frontend/playwright.config.ts` | retries、chromium |
| `backend/tests/helpers.py` | 全文策略段 |
| `TESTING.md` | 讀必要欄位表頭與 required-sections 標記 |
| `scripts/validate_repo_contract.py` | REQUIRED_FILES 計數、secret 掃描雙軌 |
| `npm --prefix frontend run lint` | 實跑；0 errors, 3 warnings |

### 本輪實算一覽

| 項目 | 結果 | 命令性質 |
|---|---|---|
| `backend/tests/*.py` | 154 | pathlib 計數 |
| `backend/tests/test_*.py` | 148 | pathlib 計數 |
| hypothesis import 檔／`@given(` | 30／92 | 只掃 `backend/tests`、`tests_pg`、`tests_redis` |
| TestClient 出現的 `test_*.py` | 42 | 讀檔計數 |
| `test_auth.py` 的 `def test_` | 14 | grep count |
| `tests_pg/test_*.py` | 7 | glob |
| `tests_redis/test_*.py` | 1 | glob |
| e2e `*.spec.ts` | 15 | glob |
| workflows `*.yml`／`*.lock.yml` | 26／11 | glob |
| CI jobs | 7 | 讀 `ci.yml` job id |
| `openapi.json` paths | 73 | json 計數 |
| requirements 直接套件／`==` pin／未 pin | 24／7／17 | 讀檔 |
| frontend `fetch(`／檔數（排除 types） | 81／24 | regex 計數 |
| frontend `apiUrl(`／檔數 | 72／24 | 計數 |
| frontend `Bearer`／`Authorization`／檔數 | 53／59／19 | 計數 |
| logger `cloud360.`／`__name__` | 49／7 | 排除註解後計數 |
| `user_router.py` 行數／`collab_router.py`／`brain_gateway.py` | 1459／754／2602 | 行數 |
| `user_router.py` `HTTPException(`／具名／位置形 | 33／14／19 | regex |
| `user_router.py` `try:`／`except` | 5／8 | 計數 |
| `backend/services/*.py` docstring | 70／72 | 計數 |
| REQUIRED_FILES | 20 | import 腳本 |
| lint | 0 errors, 3 warnings | `npm --prefix frontend run lint` |
| TODO 類掃描命中 | 5（皆非待辦） | 排除生成／AIDLC 目錄 |
| backend `mfa`／`totp`／`otpauth` | 0 | grep |
| `.github/workflows` 的 `tests_redis` | 0 | grep |
| `ci.yml` 的 `coverage` | 0 | grep |
| ruff／prettier／coveragerc／pyproject glob | 0 | glob |

`aidlc engine now` 本環境不可用（command not found）；時間戳改用 `date -u`。

---

## 2. 從 `team.md` 沿用

沿用、不重開的已核可決定：

- Branch `<uploader>/<type>/<slug>`；commit／PR 中文 type（ADR-0010）；一般 PR merge commit、Bolt squash-merge。
- 團隊預設 Walking Skeleton `skeleton: off`；本 intent Q1＝A 維持此預設。
- Testing：unittest＋hypothesis、無 pytest、無前端 unit 框架、Playwright＋ui-regression 真閘門、A／B／C 底線、D 不採用、C1 Q3 allow／deny、不弱化 org 80% 宣稱。
- Deployment：deploy-on-merge 至 `192.168.10.10`、rollback 路徑、staging secrets 檢查只覆蓋部署路徑。
- Code Style：ESLint error 閘門、無 Prettier、backend 無 linter、Context 拆檔、資料抓取兩層、新模組三層、改 `user_router`／`collab_router` 不夾帶抽層、logger 新模組用 `cloud360.`、單一真實來源、C1／ADR-0017／ADR-0018 計價邊界（整合稿已把這兩段寫回 Code Style，避免 promote 漏段）。

草稿輪已刷新、整合輪沿用的過期錨點校正：HEAD `c3de2c8`、21 個測試檔、7 檔 13 處 `@given`、唯一 TestClient 例、CI 五步串列、lint 三個舊行號、fetch 52／10、Bearer 40、fastapi 0.141.1、其餘 10 個未 pin、logger 11／5、user_router 831 LOC、collab 527 LOC、HTTPException 12／17、try/except 0、docstring 16/18、skeleton 理由中的「四道 gate／10 組 workflow」、helpers 無條件 stub `psycopg2`、secret 掃描只看 contract 檔。

---

## 3. 相對 HEAD `7a9da75` 的漂移

1. **測試規模**：21 → 148 個 `test_*.py`；PBT 7／13 → 30／92；TestClient 1 例 → 42 檔。
2. **helpers.py**：不再無條件 MagicMock `psycopg2`；改為缺 `psycopg` v3 才 stub。
3. **CI 形狀**：五步串列 → 7 job 並行。`ut` 註解稱無 required checks。
4. **Playwright**：主 CI 仍不跑 e2e；ui-regression 仍以 `stats.unexpected != 0` 失敗。
5. **Lint 警告**：仍 0e／3w，位置為 `IacWorkspace.tsx:701`、`AssessmentPage.tsx:419`、`WorkspacePage.tsx:357`。
6. **依賴 pin**：`fastapi==0.111.0`；精確 pin 7 個，未 pin 17 個。
7. **前端呼叫面**：fetch 81／24；Bearer 53。
8. **大檔**：`user_router.py` 1459、`collab_router.py` 754。
9. **錯誤處理**：`user_router.py` 已有 5 個 `try:`。
10. **Secret 掃描**：現行腳本已是雙軌。
11. **部署 secrets**：必填清單已含 Redis／MEMORY_DB／OpenRouter。
12. **`tests_redis`**：存在但不在任何 workflow；Q7＝A 維持此落差。
13. **`tests_pg`**：磁碟 7 支；`ci.yml` 註解仍寫六支。
14. **登入產品**：仍為 username＋password；無 email／MFA／郵件供應商。

261105 的 practices-discovery 定案沒有寫進現行 `team.md` 五節。本輪不以 261105 訪談答案覆寫基線。

---

## 4. 訪談定案紀錄

來源：`practices-discovery-questions.md`，八題皆 A。

| 問題 | 答案 | 定案內容 | 寫入位置 |
|---|---|---|---|
| Q1 Walking skeleton | A | 本 intent 維持團隊預設 `skeleton: off`；不先做最小切片 | `team-practices.md ## Walking Skeleton` |
| Q2 Methodology | A | 維持 `custom`（BDD 形狀驗收＋變更與測試同一 PR；不強制 TDD） | `team-practices.md ## Testing Posture` 節首 |
| Q3 認證 HTTP 測試 | A | 只套用既有 B（status＋`response_model` 欄位）；不比照 C1 加多向認證義務 | `team-practices.md` Testing；`discovered-rules.md` 不新增認證多向 ALWAYS |
| Q4 PBT 核心 | A | 不擴大 ADR-0006 清單；信箱正規化／第二因子驗證沿用一般 unittest | `team-practices.md` Testing；`discovered-rules.md` 維持原三核心 |
| Q5 寄信分桶 | A | CI／單元測試 stub／mock 寄信埠；真實寄信只走手動＋TCMS | `team-practices.md` Testing／Deployment；`discovered-rules.md` ALWAYS／NEVER |
| Q6 登入 e2e | A | 斷言登入頁出現信箱欄、送出後進入已登入；第二因子若存在則同案走完 | `team-practices.md` Testing；`discovered-rules.md` ALWAYS |
| Q7 `tests_redis` | A | 本 intent 不重開；維持不在 CI | `team-practices.md` Testing／Deployment |
| Q8 tcms vs Skip | A | Mandated 優先；construction 仍須跑完 `tcms-test-cases` 四項產出與驗證 | `team-practices.md` Testing；`discovered-rules.md` ALWAYS／NEVER |

---

## 5. 仍未解的不確定項

訪談已收斂 Q1–Q8。下列項目本輪未問、或證據仍不足：

1. **PR 標題中文 type 合規率**：只看了 `git log -20` 的 commit subject，沒有逐 PR 標題抽樣。
2. **是否導入 backend linter／coverage.py／Python lockfile**：列為待補承載機制，本輪未重開。
3. **deploy rollback job 權限能否縮窄**：舊文已標尚未評估。
4. **`ut` required checks**：`ci.yml` 註解稱沒有；未用 `gh api` 複驗。
5. **`user_router.py` 五處 `try:`** 是否仍屬外部依賴邊界：未逐塊分類。寄信埠在 Q5 之後屬外部依賴，失敗須降級或記 log。
6. **郵件供應商選型、憑證變數名、失敗降級策略**：屬後續 requirements／design，不是本 stage 實踐題。Q5 只定測試分桶。
7. **classic 計畫 state 仍列 Skip `3.8`**：實踐層已由 Q8＝A 裁定 Mandated 優先；計畫檔與 state 是否回寫不在本 lead 權限內，留給 orchestrator／後續 construction。
8. **`AdminPage.tsx` 手寫 `DbUser`、角色清單副本漂移**：沿用舊記載，本輪未重讀。

---

## 6. 本輪未深讀（誠實記載）

- `backend/tests/` 148 支只做計數與關鍵 grep，未逐檔讀。
- 11 個 `*.lock.yml` 除 `ui-regression` 閘門外未深讀。
- `gh api` 查 branch protection：未跑。
- codekb 六檔：讀了與實踐相關的開頭／登入／測試段，不是逐行重掃。
- `.github/workflows/` 其餘 aidlc-sync／digest／health-watch：只計入 26 這個總數。
- 整合輪未重跑 lint 與各項計數；沿用草稿輪實算。
