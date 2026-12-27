# Requirements Analysis 訪談問題

> intent `261225-email-mfa-auth`｜HEAD `7a9da75`｜深度 Standard
> 權威請求（`project-description.json`）：把登入做成以信箱註冊並使用mfa雙因子驗證
> 每題最後選項為 `X. Other (please specify)`。
> 因本 harness 每題最多 4 個選項，各題收斂為 A／B／C 與 X；合併方式寫在各題前言。

## 已定案、本站不重問

下列項目已有可引用的作答或上游事實，本檔不再出題：

- 產品目標：信箱註冊＋MFA 雙因子（權威請求原文）。
- 現況：登入／註冊為 `username`＋密碼；`users` 無 email；無 SMTP、無 MFA（`business-overview.md`、`architecture.md`、`user_router.py` 註冊／登入）。
- 註冊後 `authorization_status=pending`、管理員核准（同上）。本站預設沿用，除非你在 Other 改口。
- 測試底線：practices Q3＝A（認證 HTTP 只套既有 TestClient B）、Q4＝A（不擴大 ADR-0006 PBT 清單）、Q5＝A（CI／單元 stub 寄信，真實寄信走手動＋TCMS）、Q6＝A（e2e 斷言信箱欄與已登入；第二因子若存在則同案走完）、Q8＝A（construction 仍跑 `tcms-test-cases`）。
- JWT `sub` 綁穩定 id 或繼續綁 username、半登入 token 怎麼簽：屬設計，本站只問產品行為。

## Q1. 登入時用什麼當帳號？既有只有 username 的帳號怎麼辦？

現況登入鍵是 `users.username`（3–20 字、英文數字底線），沒有 email 欄。你要求改成以信箱註冊。這題決定既有帳號還能不能用舊帳號登入。

因選項上限，原本「過渡期雙軌＋強制期限」併入 B（先允許 username，綁定信箱後再收斂）。

A. 登入與註冊都只接受信箱；既有帳號必須先綁定信箱，未綁定不得登入
B. 新註冊用信箱；既有帳號在綁定信箱前，仍可用原本的 username 登入
C. 登入欄同時接受信箱或 username；新註冊仍必須提供尚未被使用的信箱
X. Other (please specify)

[Answer]: B

## Q2. 第一因子還要不要密碼？

你要求信箱註冊＋MFA。現行第一因子是密碼。MFA 是第二因子，第一因子尚未指定。這題決定登入頁還有沒有密碼欄。

A. 保留密碼：信箱（或過渡期的 username）加上密碼通過後，再做 MFA
B. 拿掉密碼：改以寄到信箱的一次性碼當第一因子，再做 MFA
C. 使用者可選：該帳號設過密碼就用密碼，否則用信箱驗證碼，兩者都還要再過 MFA
X. Other (please specify)

[Answer]: 可以選擇直些透過google登入，那就不用密碼，只是也需要雙因子，如果選登入，那就不用密碼，只是也需要雙因子，如果選密碼，那要去信箱收驗證信才能開通，還要再加上雙因子那要去信箱收驗證信才能開通，還要再加上雙因子

## Q3. MFA 第二因子要用哪一種？

repo 目前沒有 TOTP 套件，也沒有寄信。這題決定第二因子是驗證器 App、信箱驗證碼，還是兩種都做。

因選項上限，WebAuthn／硬體金鑰不列為本輪選項；若要做請選 X 說明。

A. 驗證器 App 產生的六位數碼（TOTP）
B. 每次登入寄到該帳號信箱的一次性碼
C. 兩種都提供，使用者在綁定時選一種
X. Other (please specify)

[Answer]: 使用使用supabase

## Q4. MFA 要強制到什麼程度？

現行所有帳號（含 bootstrap `admin`、以及 `ALLOW_INSECURE_DEFAULT_PERSONAS` 種下的 demo persona）都走同一套 username＋密碼。這題決定 MFA 是全員強制、開發捷徑可豁免，還是改成可選。

A. 所有帳號登入都必須完成 MFA，含 bootstrap admin 與 demo persona
B. 一般使用者強制 MFA；僅在現有不安全預設開關允許的本機環境，bootstrap admin 與 demo persona 可維持單因子
C. MFA 改為可選：使用者自己在登入後的設定裡開啟
X. Other (please specify)

[Answer]: B

## Q5. 註冊時要不要先證明這個信箱是本人的？

現行註冊成功即發 JWT，狀態 pending，等管理員核准。信箱若未驗證，別人可以用你的信箱搶註。這題決定驗證發生在建帳之前、登入之前，還是不做。

A. 必須先完成信箱驗證，才建立 pending 帳號並進入等待核准
B. 可以先建立 pending 帳號；第一次登入前必須完成信箱驗證
C. 不驗證信箱；信箱只當登入識別字
X. Other (please specify)

[Answer]: A

## Q6. 分享、成員清單、管理頁現在用 username 指人。改信箱登入之後，這些畫面怎麼指人？

成員顯示名取 `users.username`（`membership_service.py`）；專案分享列表與收回確認寫 `share.username`（`ProjectShareControls.tsx`）；管理頁以 username 操作。登入改信箱後，同事未必還記得 username。

A. 對外一律改顯示並以信箱搜尋／指定對象
B. 登入改信箱，但分享、成員、管理頁仍顯示並使用 username
C. 畫面同時顯示信箱與 username，搜尋兩者都能命中
X. Other (please specify)

[Answer]: B

## Q7. 使用者遺失第二因子（手機不在、或收不到信）時怎麼辦？

現行沒有密碼重設，也沒有 MFA。沒有恢復路徑時，遺失第二因子等於帳號鎖死。

A. 綁定 MFA 時發一組一次性恢復碼，遺失時用恢復碼完成登入
B. 只能請具使用者管理權的管理員重設該帳號的 MFA
C. 恢復碼與管理員重設都要有
X. Other (please specify)

[Answer]: 建立重設密碼功能

## Q8. 若流程需要寄信，本輪要做到哪裡？

practices Q5＝A 已定測試分桶：CI／單元測試 stub 寄信。repo 沒有 `SMTP_*`／`MAIL_*`。這題只問產品與環境要不要真的把信寄出。

因選項上限，「本機接 sandbox、staging 接正式供應商」併入 A（本輪接上可寄出的通道，供應商細節留設計）。

A. 本輪接上真實寄信（SMTP 或等價）；staging 必須能寄出，本機也要有可驗證的寄出方式
B. 本輪只把信寫進後端 log 或本機檔，不接真實郵件供應商
C. 若前面選 TOTP 且不驗證信箱，本輪完全不寄信
X. Other (please specify)

[Answer]: A

## 追問（原答有重新框定或互相對不齊）

收齊 Q1–Q8 後：Q2、Q3、Q7 不是原選項；且 Q6＝B 保留 username 顯示、Q7 改成重設密碼、Q3 只點名 Supabase，彼此還對不齊。下列追問只補這些缺口。repo 內 `supabase` 無既有整合。

## F1. Q2 你改成「可選 Google 登入（免密碼，仍要雙因子）；若走密碼，要收驗證信才能開通，再加上雙因子」。本輪要做哪幾條登入路？

原文重複提到 Google 免密碼與密碼開通驗證，但沒選定是兩條都做，還是只做其中一條。這題把登入入口定死。

A. 兩條都做：Google 登入（免密碼，仍要 MFA），以及信箱＋密碼（開通前驗證信箱，仍要 MFA）
B. 只做 Google 登入＋MFA，本輪不做密碼登入
C. 只做信箱＋密碼＋驗證信＋MFA，本輪不做 Google 登入
X. Other (please specify)

[Answer]: A

## F2. Q3 你寫「使用 supabase」。Supabase 在本輪負責哪一段？

現況身分是 FastAPI＋PostgreSQL＋自簽 JWT。Supabase 可以是整套 Auth、只寄信、或寄信加 MFA。範圍不同，後面的寄信與 MFA 需求會完全不一樣。

A. 整套身分改走 Supabase Auth（註冊、Google、MFA、寄信）；Cloud-360 只接受它建立的登入狀態
B. 身分仍由現有 FastAPI／PostgreSQL／JWT 負責；Supabase 只拿來寄信
C. 身分仍由現有後端負責；Supabase 負責寄信與 MFA
X. Other (please specify)

[Answer]: A

## F3. MFA 第二因子本身要用哪一種？

Q3 只指定供應商，沒指定驗證器 App 還是信箱一次性碼。Q8＝A 已決定本輪要能真的寄出信。

A. 驗證器 App 的六位數碼（TOTP）
B. 每次登入寄到信箱的一次性碼
C. 用所選身分方案內建的 MFA，種類依該方案預設，本站不另選 TOTP 或信箱碼
X. Other (please specify)

[Answer]: A

## F4. Q6＝B 決定分享、成員、管理頁仍用 username。新帳號改信箱註冊後，username 從哪裡來？

若新帳號沒有 username，Q6＝B 的畫面會沒有可顯示的名字。

A. 註冊時仍要自訂 username，另外必填尚未被使用的信箱
B. 系統從信箱自動產生 username，使用者之後可以改
C. 新帳號沒有 username；需要指人的畫面改顯示信箱。Q6＝B 只適用既有帳號
X. Other (please specify)

[Answer]: A

## F5. Q7 你改成「建立重設密碼功能」。這補的是忘記密碼，還不是遺失第二因子。遺失 MFA 時要怎麼辦？

Google 登入若免密碼，重設密碼也救不了遺失的第二因子。

A. 本輪做密碼重設；遺失 MFA 另發一次性恢復碼
B. 本輪做密碼重設；遺失 MFA 只能請管理員重設該帳號的 MFA
C. 密碼重設、恢復碼、管理員重設 MFA 三者都做
X. Other (please specify)

[Answer]: 第二因子是otp應該不會有遺失問題應該不會有遺失問題

## F6. 用 Google 登入的新帳號，還要不要走現行的管理員核准（pending）？信箱算不算已驗證？

本站原先預設沿用 pending。Google 登入是新入口，核准與信箱驗證不能默認套用。

A. 仍要管理員核准；Google 提供的信箱視為已驗證，不必再收一封驗證信
B. 仍要管理員核准，且仍要再完成本系統的信箱驗證
C. Google 登入後直接核准進入，不做 pending
X. Other (please specify)

[Answer]: A

## F7. F3 選了驗證器 App 的 TOTP；F5 你寫「第二因子是 otp 應該不會有遺失問題」。這兩句對不齊，要以哪一個為準？

驗證器 App 的 TOTP 綁在手機上，手機遺失或重裝就產不出碼。信箱 OTP 則是每次寄新碼。你先前已要求本輪做重設密碼；重設密碼救不了遺失的驗證器。

A. 維持 TOTP；本輪仍要恢復路徑（恢復碼及／或管理員重設 MFA），密碼重設照做
B. 改成每次登入寄信箱 OTP；不另做 MFA 恢復，進不了信箱時走重設密碼或 Google 登入
C. 維持 TOTP；本輪不做 MFA 恢復，驗證器遺失即無法登入
X. Other (please specify)

[Answer]: A

## F8. 你選定整套身分改走 Supabase Auth。既有只有 username 的帳號要怎麼進來？

Q1＝B 允許既有帳號在綁定信箱前仍用 username 登入。F4＝A 要求新註冊仍自訂 username。既有列目前沒有信箱，也還沒有 Supabase 使用者。

A. 既有帳號第一次仍可用 username＋密碼登入；登入後強制綁定信箱、完成驗證與 TOTP，之後改走新流程
B. 上線前由管理員為既有帳號補信箱；使用者以信箱驗證／重設後才能登入，不再接受 username 登入
C. 既有帳號本輪仍走舊的 FastAPI 登入；只有新註冊走 Supabase
X. Other (please specify)

[Answer]: A

## F9. F7＝A 決定 TOTP 仍要恢復路徑，但「恢復碼及／或管理員重設」還沒選定是哪一種。

密碼重設已由 Q7 定案要做。這題只決定驗證器遺失時的 MFA 恢復。

A. 綁定 TOTP 時發一次性恢復碼；遺失時用恢復碼登入
B. 不發恢復碼；只能請具使用者管理權的管理員重設該帳號的 MFA
C. 恢復碼與管理員重設都要有
X. Other (please specify)

[Answer]: A



