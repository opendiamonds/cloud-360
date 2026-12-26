## Review

**Verdict:** NOT-READY
**Reviewer:** aidlc-product-lead-agent
**Date:** 2026-12-25T18:15:41Z
**Iteration:** 1

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Critical | aidlc/spaces/default/intents/261225-email-mfa-auth/inception/user-stories/stories.md > US1.2（AC1.2.2、AC1.2.4） | Google 新帳號只補 `username`，沒有選申請角色，也沒有建立授權申請。現行程式的核准是依授權申請單進行（`/authorization-requests/{request_id}/approve`），待授權帳號也不能在使用者管理直接改角色（`backend/services/user_router.py`）。照故事實作，Google 使用者會永遠停在 pending，無人能核准。`personas.md` 自己點名了「新帳號沒進申請清單就無法核准」，但沒有任何驗收條件守住它。上游 FR5 也沒寫角色。 | 決定 Google 新帳號是否在補 `username` 時一併選申請角色（建議與信箱註冊相同），並在 US1.1、US1.2 各加一條驗收：帳號成為 pending 時，授權申請清單出現該筆申請與申請角色。這是使用者側行為，不違反「不另寫管理員故事」。同時確認 FR5 是否需要補上。 | New |
| R-02 | Major | aidlc/spaces/default/intents/261225-email-mfa-auth/inception/user-stories/stories.md > US1.1、US3.1 | 「pending」與「第二因子」誰先誰後沒有定。AC1.1.4 驗證信箱後就進等待核准頁；FR3.1 又規定完成 TOTP 前不得發完整登入狀態，而等待頁需要登入（可改申請角色）。AC3.1.1、AC3.1.4 只說「進入產品前」。開發者不知道待核准者要先綁驗證器才看得到等待頁，還是核准後才綁；QA 寫不出註冊到等待頁的端到端案例。 | 寫明完整順序（例如：註冊、驗證信箱、登入、綁定 TOTP、等待頁），並加一條 Given 為 pending 帳號的驗收，說明是否必須完成第二因子才能看到等待頁。 | New |
| R-03 | Major | aidlc/spaces/default/intents/261225-email-mfa-auth/inception/user-stories/stories.md > US1.1、US1.2 | 註冊的失敗與中斷情況大多缺漏：沒有 `username` 已被使用的拒絕（現行系統有）與轉小寫規則，Google 補 `username` 撞名也沒寫；驗證前的暫存註冊是否占用 `username` 與信箱；驗證連結過期、重寄、寄信失敗時使用者看到什麼；Google 登入後未補 `username` 就離開，下次如何處理。 | 在 US1.1、US1.2 補上撞名、大小寫、驗證逾期與重寄、寄信失敗、中途離開後再進入的 Given／When／Then。需要產品決定的項目（例如暫存註冊是否保留名稱）請在閘門上定案。 | New |
| R-04 | Major | aidlc/spaces/default/intents/261225-email-mfa-auth/inception/user-stories/stories.md > US2.4、US4.1（AC2.4.1、AC2.4.3、AC4.1.3） | 既有帳號「綁到一半」的狀態沒有定義。信箱已驗證、TOTP 未綁時，下次要用 `username` 還是信箱登入？AC2.4.1 以「尚無已驗證信箱」為準，AC4.1.3 以「綁定已完成」為準，兩者對這個狀態給出相反結果，使用者可能被鎖在門外，而這正是 `personas.md` 列出的痛點。AC2.4.1 另外要求登入頁依帳號狀態顯示 `username` 欄，但登入前系統不知道是哪個帳號，QA 無法驗。 | 指定一個單一判準（何時起停用 `username` 登入），加一條「中斷後重新登入可接續綁定」的驗收，並把 AC2.4.1 改成可觀察的登入頁行為。 | New |
| R-05 | Major | aidlc/spaces/default/intents/261225-email-mfa-auth/inception/user-stories/stories.md > US3.3、US4.1 | 豁免帳號（bootstrap `admin`、demo persona）只說可免第二因子，沒說是否也免除強制綁定信箱。照 AC4.1.1，它們沒有信箱，登入後會被擋在綁定畫面，本機與自動化登入因此失效。「本機環境」是否包含 UI 回歸用的 `APP_ENV=test`（`deploy/docker-compose.test.yml` 以此建立 `admin`）也沒寫，而現行程式把 local 與 test 視為同類。 | 在 US3.3 寫明豁免是否涵蓋信箱綁定，並逐一列出適用的 `APP_ENV` 值與開關；若 `test` 不豁免，寫明自動化如何完成第二因子。 | New |
| R-06 | Major | aidlc/spaces/default/intents/261225-email-mfa-auth/inception/user-stories/stories.md > 各故事的「相依」欄 | 相依關係成環：US2.1 依賴 US3.2，US3.2 又依賴 US2.1 或 US2.2；US2.4 依賴 US4.1，US4.1 又依賴 US2.4。後續無法排出實作與驗收順序，故事也無法獨立交付。 | 改成單向相依（例如 US2.1、US2.2、US2.4 不依賴下游故事，由 US3.x、US4.1 依賴它們），或把成環的故事合併。 | New |
| R-07 | Major | aidlc/spaces/default/intents/261225-email-mfa-auth/inception/user-stories/stories.md > 全部驗收條件 | 已核可需求的安全基線要求稽核紀錄（註冊、驗證信、登入與第二因子成敗、密碼重設、恢復碼使用、綁定信箱，且日誌不得含密碼或驗證碼），這是硬性約束。它沒有 FR／NFR 編號，所以沒有任何故事、驗收或延後項目接手，追溯表顯示全覆蓋也看不出漏掉。 | 在相關故事加上稽核事件與「日誌不含秘密」的驗收，或明確標示延後到哪個後續階段處理。 | New |
| R-08 | Minor | aidlc/spaces/default/intents/261225-email-mfa-auth/inception/user-stories/stories.md > US5.1（AC5.1.3） | 未綁定信箱的帳號無法用提交信箱的方式被辨識，「不被允許」又要與 AC5.1.4 的不揭露回應並存，沒有可觀察的預期結果；這類帳號忘記密碼時實際上沒有任何路徑。只用 Google 的帳號申請重設會發生什麼也沒寫。 | 改寫為可觀察結果（回應與其他信箱相同、不寄信），寫明未綁定且忘記密碼者本輪沒有自助路徑，並定義 Google 帳號申請重設的行為。 | New |
| R-09 | Minor | aidlc/spaces/default/intents/261225-email-mfa-auth/inception/user-stories/stories.md > US2.2（AC2.2.1） | 「Google 信箱已對應本系統帳號」沒說如何對應。需求的假設 A2（綁定後同信箱可走 Google）要求若否決須在閘門提出，故事沒有把它寫成可測的驗收，信箱註冊者改用 Google 登入的情況因此不明。 | 加一條驗收：已用信箱註冊或完成綁定的帳號以同一信箱走 Google 登入時，進入同一帳號的第二因子挑戰，不建立第二筆帳號；或明確否決 A2。 | New |

### Summary

故事的分組、優先序與不做清單忠於訪談答案，需求編號追溯表的目標也都存在；但 Google 新帳號沒有可被核准的路徑，工程照做會產出走不通的流程。其次，待核准與第二因子的順序、註冊與綁定的中斷狀態、相依成環，建議在閘門一併定案。
