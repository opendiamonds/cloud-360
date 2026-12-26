# 建置與測試摘要

單元 `email-mfa-auth`。策略 Standard。Step 9 已執行完畢。

## 總覽

- 建置：成功。CI 對等指令結束碼 0。
- 測試：本機自動化成功。全量 unittest 1827 則、Playwright 259 則、PG 約束 2 則皆通過。
- 階段結果：建置與本機自動化成功。NFR6.1 已由後續 `tcms-test-cases` 補齊產出與同步。NFR2.2 staging 真實寄信、NFR9.1 真實 TOTP 時窗仍待手動案例在真實環境執行。
- 上游：`construction/email-mfa-auth/code-generation/{code-generation-plan,unit-test-instructions,code-summary}.md`

## 測試類型清冊

| 類型 | 本階段 |
|---|---|
| Unit／TestClient | `integration-test-instructions.md` |
| 真實 PostgreSQL 約束 | 同上 |
| E2E Playwright | 同上 |
| Performance | `performance-test-instructions.md` |
| Security | `security-test-instructions.md` |

## 覆蓋期望

與 `unit-test-instructions.md` 相同：認證端點 TestClient、並行約束、登入 e2e、既有 suite 綠燈。本 repo 無 coverage.py；classic 範圍不以 80% 行覆蓋率作為本階段閘門。

## Target Verification Matrix

| Target ID | Source | Expected | Actual | Evidence | Owning Stage | Verdict |
|---|---|---|---|---|---|---|
| TC-BUILD | build-instructions.md | CI 對等建置指令結束碼 0 | 全數結束碼 0 | `/tmp/c360-bt/{repo-contract,env-contract,lint,types,build,import,openapi,ws,mcp}.log` | build-and-test | Met |
| TC-SUITE | Testing Contract／Construction Verification Command | 全量 unittest 結束碼 0 | 1827 則 OK | `/tmp/c360-bt/discover.log` | build-and-test | Met |
| TC-UNIT-MFA | unit-test-instructions.md | `test_email_mfa_*.py` 結束碼 0 | 55 則 OK | `/tmp/c360-bt/mfa-unit.log` | build-and-test | Met |
| TC-PG | unit-test-instructions.md | `test_email_mfa_constraints.py` 結束碼 0 | 2 則 OK | `/tmp/c360-bt/pg.log` | build-and-test | Met |
| TC-E2E | practices Q6／NFR3.1 | 登入 e2e 結束碼 0，信箱欄且已登入 | 全量 259 通過，含登入案 | `/tmp/c360-bt/e2e-fixed.log` | build-and-test | Met |
| TC-CONTRACT | repo／env contract | 驗證腳本通過 | 兩支腳本通過 | `/tmp/c360-bt/{repo-contract,env-contract}.log` | build-and-test | Met |
| NFR1.1 | security-requirements.md | 認證端點 TestClient | 55 則 MFA TestClient 通過 | `/tmp/c360-bt/mfa-unit.log` | build-and-test | Met |
| NFR2.1 | security-requirements.md | CI／單元測試 stub 寄信 | `AUTH_MAIL_STUB=1` | `deploy/docker-compose.test.yml` | build-and-test | Met |
| NFR2.2 | reliability-requirements.md | 本機可驗證有寄出或寄失敗；staging 真實寄信 | 本機 stub 已驗證；staging 真實寄信未跑 | `/tmp/c360-bt/nfr-probes.log` | build-and-test | Unverified |
| NFR3.1 | security-requirements.md | 登入 e2e 信箱欄與已登入 | 登入案通過 | `/tmp/c360-bt/e2e-fixed.log` | build-and-test | Met |
| NFR3.2 | performance-requirements.md | 登入卡預設／載入／錯誤文字可區分 | 三種文字不同 | `LoginPage.tsx`、錯誤密碼 e2e | build-and-test | Met |
| NFR3.3 | performance-requirements.md | 拒絕用文字說明 | 錯誤與重設拒絕有文字 | `/tmp/c360-bt/keyboard-nfr.log` | build-and-test | Met |
| NFR3.4 | performance-requirements.md | 主要步驟可用鍵盤完成 | 鍵盤完成登入與第二因子 | `/tmp/c360-bt/keyboard-nfr.log` | build-and-test | Met |
| NFR4.1 | security-requirements.md | 不擴大 PBT 清單；既有核心 PBT 綠燈 | 核心 PBT 綠燈 | `/tmp/c360-bt/{pbt-iac,pbt-routing,pbt-cost}.log` | build-and-test | Met |
| NFR5.1 | security-requirements.md | 挑戰不放 Redis；CI 不跑 tests_redis | 挑戰在資料庫；CI 無 tests_redis | `backend/models.py` | build-and-test | Met |
| NFR6.1 | security-requirements.md | tcms-test-cases 四項產出與驗證 | 覆蓋盤點、7 則手動案例、突變驗證、`/tcms-verify` 通過；手動案例已同步 TC-353～359 | `construction/tcms-test-cases/` | tcms-test-cases | Met |
| NFR7.1 | security-requirements.md | 秘密不進版控、日誌、前端錯誤原文 | 抽查未見實值金鑰 | `/tmp/c360-bt/security-grep.log` | build-and-test | Met |
| NFR7.2 | security-requirements.md | 非 local 缺鍵啟動失敗且含鍵名 | 缺鍵測試通過 | `test_email_mfa_identity.py` | build-and-test | Met |
| NFR7.3 | security-requirements.md | 密碼／TOTP／恢復碼／重設憑證不明文入庫或入日誌 | 恢復碼雜湊；日誌無原文 | 測試庫、recovery 測試 | build-and-test | Met |
| NFR7.4 | security-requirements.md | 瀏覽器不持有管理金鑰、不直連外部身分 | 前端無直連 | `/tmp/c360-bt/security-grep.log` | build-and-test | Met |
| NFR7.5 | security-requirements.md | 回呼列入允許清單；staging 走 HTTPS | 回呼固定原點；staging HTTPS 200 | `deploy/.env.example`、HTTPS curl | build-and-test | Met |
| NFR7.6 | security-requirements.md | 稽核事件可區分且不含秘密 | 事件可區分且信箱遮罩 | 測試庫 `auth_audit_events` | build-and-test | Met |
| NFR7.7 | observability-requirements.md | 稽核可依動作與時間讀回 | 可查 | 測試庫查詢 | build-and-test | Met |
| NFR7.8 | observability-requirements.md | 成功與失敗是不同動作 | 成功失敗動作分開 | 測試庫查詢 | build-and-test | Met |
| NFR8.1 | security-requirements.md | 未完成第二因子不得發完整登入 | 挑戰不能當業務憑證 | MFA unit、探測 | build-and-test | Met |
| NFR8.2 | security-requirements.md | 挑戰 5 分鐘失效；舊 JWT 失效 | 過期與舊 iat 測試通過 | session gate／challenge 測試 | build-and-test | Met |
| NFR8.3 | performance-requirements.md | p95 ≤ 300 ms（20 併發） | `/me` 45.2 ms；拒絕 5.4 ms | `/tmp/c360-bt/perf-concurrent.log` | build-and-test | Met |
| NFR8.4 | performance-requirements.md | 外部路徑 p95 ≤ 3 s 或明確失敗 | stub 登入 p95 578.0 ms | `/tmp/c360-bt/perf-concurrent.log` | build-and-test | Met |
| NFR8.5 | security-requirements.md | 次數上限生效 | 上限測試通過 | MFA unit | build-and-test | Met |
| NFR8.6 | scalability-requirements.md | 20 併發仍守住 NFR8.3 | 重疊探測 `/me` p95 89.5 ms | `/tmp/c360-bt/perf-overlap.log` | build-and-test | Met |
| NFR8.7 | scalability-requirements.md | 同一信箱同時註冊只留一筆 | PG 測試通過 | `/tmp/c360-bt/pg.log` | build-and-test | Met |
| NFR8.8 | scalability-requirements.md | 只承認最新挑戰 | 新登入作廢舊挑戰 | challenge 測試 | build-and-test | Met |
| NFR8.9 | scalability-requirements.md | 同一恢復碼只成功一次 | PG 測試通過 | `/tmp/c360-bt/pg.log` | build-and-test | Met |
| NFR8.10 | reliability-requirements.md | 驗證前不建立可登入 pending 帳號 | 註冊不發完整登入 | register 測試 | build-and-test | Met |
| NFR8.11 | reliability-requirements.md | 綁定失敗則 MFA 仍未啟用 | 失敗後仍 `enroll` | `/tmp/c360-bt/nfr-probes.log` | build-and-test | Met |
| NFR8.12 | reliability-requirements.md | 寄信失敗不假裝已寄出 | 失敗測試通過 | register 測試 | build-and-test | Met |
| NFR8.13 | reliability-requirements.md | 身分對不到唯一使用者則拒絕 | 對應失敗拒絕 | session gate 測試 | build-and-test | Met |
| NFR8.14 | reliability-requirements.md | 外部呼叫 5 秒失敗且不自動重試 | 逾時 5 秒測試通過 | identity 測試 | build-and-test | Met |
| NFR9.1 | security-requirements.md | TOTP 時窗前後各 1 步 | stub 無真實時窗可量 | identity stub 測試 | build-and-test | Unverified |
| NFR10.1 | reliability-requirements.md | schema_rbac.sql、DEPLOY.md、LOCAL-DEV.md 已同步 | 三份都已寫 MFA | 檔案抽查 | build-and-test | Met |
| NFR11.1 | reliability-requirements.md | 新環境變數進範本且環境不混用 | env contract 通過 | `/tmp/c360-bt/env-contract.log` | build-and-test | Met |

## 就緒評估

- 建置就緒：是。
- 本機測試就緒：是。
- 部署就緒：否。TCMS 產出已完成；staging 真實寄信與真實 TOTP 時窗仍待手動案例執行。
- 本階段：自動化與契約目標已 Met。NFR2.2、NFR9.1 仍 `Unverified`，改由手動案例承接。

## 已知限制

- 真實 Google／Supabase／寄信不在本機 stub 環境執行。
- 付費方案未開通。
- `tcms-test-cases` 即使 classic 計畫列 Skip，Mandated 仍要求做完；本 record 已補齊該 stage 產出。
- 測試 stack 必須用 `http://localhost:8090`，且不可繼承本機 Redis 連線字串。
