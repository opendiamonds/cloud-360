## Review

**Verdict:** NOT-READY
**Reviewer:** aidlc-product-lead-agent
**Date:** 2026-12-25T18:06:14Z
**Iteration:** 1

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Critical | aidlc/spaces/default/intents/261225-email-mfa-auth/inception/requirements-analysis/requirements.md > FR7、FR9.1 | 恢復碼（FR7，F9=A）與「身分整套交給 Supabase Auth」（FR9.1，F2=A）可能無法同時成立。FR9.1 列出的 Supabase 職責不含恢復碼。官方 auth-js／openapi 資料把 MFA recovery codes 標為實驗性功能，須在 Auth 伺服器端啟用（https://github.com/supabase/auth/blob/master/openapi.yaml 、https://github.com/supabase/supabase-py/pull/2221）；本專案將用的託管專案能否啟用尚未確認。若改由 Cloud-360 自建恢復碼，該次登入沒有通過 Supabase 的 MFA 挑戰，與 FR9.1「只接受已完成其登入與 MFA 挑戰的狀態」矛盾。 | 在閘門請使用者三選一並寫進 FR7／FR9：(a) 依賴 Supabase 實驗性恢復碼，並以「目標專案可啟用」為前提條件，附不可用時的退路；(b) Cloud-360 自管恢復碼，並在 FR9.1、FR9.2 明列此例外可取得完整登入狀態；(c) 改用其他恢復方式（管理員重設或備援 TOTP 裝置），同步改 FR7.3 與範圍外。 | New |
| R-02 | Major | aidlc/spaces/default/intents/261225-email-mfa-auth/inception/requirements-analysis/requirements.md > FR1.4、FR9.3、A1、範圍外 | 本系統帳號與 Supabase 身分的生命週期沒有規定。現行拒絕申請與刪除使用者會硬刪本地列（`user_router.py`），需求沒說 Supabase 使用者是否一併刪除：不刪，同信箱可能永遠無法重新註冊，或下次 Google 登入依 FR5.1 又建出一筆 pending；刪除失敗時的行為也沒有。FR1.3 規定驗證信箱後才建帳號，但驗證期間 `username` 與申請角色存在哪裡、被他人搶走同一 `username` 時如何處理、Supabase 已有身分而本地列建立失敗時怎麼辦，都未定。FR9.3「對應失敗即拒絕」與 FR5.1「無對應即建立」也沒有分界。 | 補驗收條件：拒絕／刪除後 Supabase 身分的處置與失敗時的結果（同信箱能否重新註冊）；驗證完成前 `username` 是否保留、撞名時的結果；半建立帳號再次登入時的行為；哪種「無對應」可建帳、哪種必須拒絕。 | New |
| R-03 | Major | aidlc/spaces/default/intents/261225-email-mfa-auth/inception/requirements-analysis/requirements.md > FR5.1、FR1.4、FR10.2 | Google 新帳號只要求補 `username`，沒有要求申請角色。現行註冊必帶 `requested_role` 並寫入授權申請，管理員靠這筆申請核准；照現有文字，Google 使用者可能以 pending 停住且不出現在授權申請清單。 | 在 FR5.1 明定 Google 首次登入須同時收集 `username` 與申請角色並建立授權申請；補上「使用者在補資料畫面中途離開，下次登入回到同一畫面」的條件。 | New |
| R-04 | Major | aidlc/spaces/default/intents/261225-email-mfa-auth/inception/requirements-analysis/requirements.md > FR3.3、NFR1–NFR3、FR10.4 | CI 與本機的登入測試路徑沒有定義。CI 只 stub「寄信埠」，但依 FR9.1 寄信、密碼、TOTP 都在 Supabase 內部，應用程式沒有可 stub 的寄信埠；`ui-regression` 的短生命週期 stack（`APP_ENV=test`，只種 `admin`）與既有需登入的 e2e 要如何通過登入與第二因子，需求沒說。FR3.3 的「本機環境」是否包含 `test`／CI 也不明（程式中 admin 固定密碼與 demo persona 是兩個不同開關，判定範圍不同），且豁免帳號是否仍須做 FR4.2 的信箱綁定、是否需要 Supabase 身分皆未定。QA 無法寫出可執行的通過條件。 | 明定：CI 與單元測試以什麼取代 Supabase 身分服務（不只寄信）；`ui-regression` 走豁免帳號、假身分服務或真實測試專案三者何者；FR3.3 以哪個 `APP_ENV` 值與哪個開關判定；豁免帳號是否一併豁免信箱綁定。保持符合 practices Q5、Q6。 | New |
| R-05 | Major | aidlc/spaces/default/intents/261225-email-mfa-auth/inception/requirements-analysis/requirements.md > FR3.5、ADR-0006 四面向表（IAM、Audit logging） | 安全底線有兩個缺口。TOTP 與恢復碼只寫「拒絕並允許重試」，沒有嘗試次數上限、鎖定或限速，寄驗證信與重設信也沒有頻率限制。稽核要求記錄登入與 MFA 失敗，但依 FR9.1 這些動作發生在 Supabase，需求沒說事件由誰記錄、在哪裡查得到；若瀏覽器直連 Supabase，Cloud-360 看不到失敗事件。 | 加入可測的限速／鎖定要求（次數與時間窗，或明寫採用 Supabase 預設值並列出數值）；在稽核列指定事件紀錄來源（Supabase 稽核日誌或 Cloud-360 稽核）與 QA 查核方式。 | New |
| R-06 | Major | aidlc/spaces/default/intents/261225-email-mfa-auth/inception/requirements-analysis/requirements.md > FR4、FR9.2 | 切換時點與過渡中間狀態未定。上線前已發出的單因子 JWT（預設 8 小時）是否立即失效沒有規定，照現文可在上線後繼續呼叫業務 API 與大腦 WS。FR4 中「信箱已驗證但 TOTP 尚未綁定就離開」的帳號：FR4.3 已停用 `username` 登入，而下次能否用信箱登入並接續綁定沒有說；若當初尚未在 Supabase 建立可用密碼，會鎖死。 | 補條件：上線時舊 token 一律失效（或明列接受的寬限期）；綁定流程每個中斷點下次用什麼識別字登入、從哪一步接續。 | New |
| R-07 | Minor | aidlc/spaces/default/intents/261225-email-mfa-auth/inception/requirements-analysis/requirements.md > A2、FR1.2、FR5.1 | A2 只處理既有帳號。以信箱＋密碼註冊的新帳號改按 Google（同信箱）時是併入原帳號還是拒絕，沒有寫；Supabase 預設會自動連結同信箱身分（https://supabase.com/docs/guides/auth/auth-identity-linking）。另 Supabase 對已存在信箱的註冊會回遮蔽回應以防枚舉，與 FR1.2「錯誤須指出信箱已被使用」及 FR6.4 的不揭露原則相左。 | 請使用者在閘門確認 A2，並擴及所有帳號；決定註冊時是否揭露「信箱已被使用」，據以改寫 FR1.2 或保留並註明要自行查核。 | New |
| R-08 | Minor | aidlc/spaces/default/intents/261225-email-mfa-auth/inception/requirements-analysis/requirements.md > NFR8、NFR9、FR3.5、FR2.4 | 部分句子無法判定通過與否。NFR8「不得長過『未完成 MFA 卻能打業務 API』」語意不通，中間狀態也沒有時效數值；FR3.5「清掉已通過的第一因子以外的業務資料」看不出要驗什麼；NFR9 時窗無數值（Supabase TOTP 為 30 秒一格、前後容許一格，不由本系統決定）。 | NFR8 改為具體分鐘數與逾時後的回應；FR3.5 改為「錯誤碼後仍停在挑戰畫面，不需重輸第一因子」；NFR9 直接引用 Supabase 的時窗行為。 | New |

### Summary

訪談定案大多有忠實落到需求，信箱、兩條登入路、pending、username 顯示與 practices Q3–Q8 的追溯清楚。主要問題是恢復碼與 Supabase Auth 的組合尚未確認可行，且帳號生命週期、Google 申請角色、CI 登入路徑、限速與稽核、切換中間狀態仍需使用者在閘門拍板。
