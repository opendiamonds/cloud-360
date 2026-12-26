## Review

**Verdict:** NOT-READY
**Reviewer:** aidlc-product-lead-agent
**Date:** 2026-12-25T18:22:01Z
**Iteration:** 1

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Critical | aidlc/spaces/default/intents/261225-email-mfa-auth/inception/refined-mockups/mockups.md > S4 Google 補資料；interaction-spec.md > LoginCard States | Google 新帳號要不要選申請角色仍未定（「欄位預留……是否必填留待閘門後」），S4 沒有畫面圖，LoginCard 狀態表也沒有 Google 補資料這個狀態，username 撞名與格式錯誤同樣沒寫。現行註冊會同時建立授權申請單（`backend/services/user_router.py` 的 `register`），核准依申請單進行。若 S4 不收角色，Google 使用者會停在 pending，沒有申請單可核准（US1.2、FR5.3 走不通）。 | 請在閘門定案（建議 S4 與註冊一樣必填申請角色，並建立申請單），然後補 S4 畫面圖、狀態與轉換、username 撞名與格式錯誤文字。 | New |
| R-02 | Critical | aidlc/spaces/default/intents/261225-email-mfa-auth/inception/refined-mockups/mockups.md > S9 忘記密碼；interaction-spec.md > LoginCard States（forgot） | 忘記密碼只畫到「送出申請」。使用者點重設連結後輸入新密碼的畫面、密碼長度與不一致錯誤、連結過期或已使用、完成後回到哪裡，全部沒有。US5.1（AC5.1.2）是 Must Have，工程無從實作，QA 也寫不出重設成功案例。 | 補「設定新密碼」畫面與狀態（預設、載入、欄位錯誤、連結失效可重新申請、成功後回登入且仍須第二因子），並寫明連結落在哪個路徑。 | New |
| R-03 | Major | aidlc/spaces/default/intents/261225-email-mfa-auth/inception/refined-mockups/mockups.md > S3 請驗證信箱、S8 舊帳號綁定精靈；interaction-spec.md > LegacyBindWizard | 信箱驗證只畫了「等待」。點驗證連結後看到什麼、連結過期怎麼辦、怎麼重寄都沒有。S3 寫「可再試」但畫面只有「返回登入」。精靈第 2 步到第 3 步只寫「信箱已驗證」，沒說使用者在原分頁如何得知（按鈕、輪詢或重新登入）。打錯信箱時只能「看」已填信箱，沒說能否修改，舊帳號可能卡死。 | 補驗證連結落地畫面（成功、過期、已使用）、重寄按鈕與寄失敗狀態、第 2 步推進方式、第 2 步更換信箱的操作。 | New |
| R-04 | Major | aidlc/spaces/default/intents/261225-email-mfa-auth/inception/refined-mockups/mockups.md > 畫面清單；interaction-spec.md > 全域 | 沒有整體畫面轉換順序。驗證信箱後是回登入、綁驗證器，還是直接到 `/waiting-approval`；pending 帳號要先完成第二因子才看得到等待頁嗎（AC1.1.4 與 FR3.1 未收斂）。S5、S6、S7、S10 之間誰接誰，開發者只能猜。 | 加一份流程圖或轉換表，涵蓋信箱註冊、Google 新帳號、舊帳號綁定、日常登入四條路徑，每一步寫明成功、失敗後的下一個畫面。 | New |
| R-05 | Major | aidlc/spaces/default/intents/261225-email-mfa-auth/inception/refined-mockups/mockups.md > S6–S7、S8；interaction-spec.md > RecoveryCodesPanel、LegacyBindWizard | 中斷情況未定義。S7 勾選前重新整理或關閉分頁，若第二因子已啟用，恢復碼就永遠拿不回來，使用者不知道後果。舊帳號做到一半（信箱已驗證、驗證器未綁）下次要用 username 還是信箱登入、從哪一步接續，也沒寫（AC2.4.1 與 AC4.1.3 判準不同）。S6 沒有取消或返回。 | 定案「何時才算啟用第二因子」與 S7 中斷後的行為（例如下次登入重新產生一組碼）、舊帳號接續的登入識別字與步驟，並寫進狀態表。 | New |
| R-06 | Major | aidlc/spaces/default/intents/261225-email-mfa-auth/inception/refined-mockups/mockups.md > 畫面清單、S1、S2、S5 | 部分必做的失敗畫面缺漏。US2.3 停用帳號（403）在畫面清單與各步驟沒有訊息。US5.2 驗證器與恢復碼都不可用時，S5 沒有任何說明，AC5.2.1 只能讓使用者反覆試。S2 只寫信箱撞名，沒有 `username` 撞名（現行為「該帳號已被註冊使用」）、username 格式、密碼 6–30 與兩次密碼不一致的錯誤。S5 逾時回 S1 時也沒有說明文字（檢查表 A13 要求有）。 | 把 US2.3、US5.2 加進畫面清單，為上述每種情況寫出顯示位置與文字。 | New |
| R-07 | Minor | aidlc/spaces/default/intents/261225-email-mfa-auth/inception/refined-mockups/mockups.md > S1 登入 | 「改用帳號登入」展開後，信箱欄是隱藏還是並存、主按鈕送哪一組、如何收回都沒寫。現行本機的 Persona 測試帳號快速填入（`LoginPage.tsx`）填的是 username，去留未提。Google 按鈕夾在密碼欄與「登入系統」之間，容易誤點。 | 畫出舊帳號展開狀態，決定測試帳號面板去留，建議把 Google 按鈕放在主按鈕下方。 | New |
| R-08 | Minor | aidlc/spaces/default/intents/261225-email-mfa-auth/inception/refined-mockups/accessibility-checklist.md > A1 | 通過條件只要求看得到 `<label>`。現行 `LoginPage.tsx` 的 label 沒有用 `htmlFor`／`id` 連到輸入欄，照「沿用」實作會通過檢查表，但螢幕報讀器讀不到欄位名稱。 | A1 加上「label 與輸入以程式方式關聯」的通過條件。 | New |

### Summary

卡片換步、恢復碼勾選與不揭露帳號狀態的方向都忠於 Q1–Q6 的答案。但 Google 新帳號的角色申請未定、重設密碼的完成畫面缺漏，驗證信落地、整體轉換順序與中斷接續也沒寫，建議在閘門先定案再進設計。
