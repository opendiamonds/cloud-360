# 跨單元追溯

本階段只有單元 `email-mfa-auth`。核對來源是 `inception/requirements-analysis/requirements.md` 的 FR／NFR，以及 `inception/user-stories/stories.md` 的三段 AC。程式追溯檔只讀 `construction/email-mfa-auth/code-generation/traceability.json`。

## 判定

**未通過。** 全部 48 條 AC 在程式追溯檔為 `OK` 且目標檔存在。41 條 FR 與需求檔的粗粒度 NFR1–NFR11 沒有寫進程式追溯檔。細項 NFR 多數為 `OK`，但 `NFR6.1` 狀態是 `Deferred`，不算 `OK`。

這些是本階段發現，須在後續處理。它們不改變 Step 9 已記錄的三項 `Unverified`。

## FR

程式追溯檔沒有任何 `FR*.*` 列。需求本身仍有對應實作與測試，但 Step 10 要求出現在 code-generation `traceability.json` 且狀態 `OK`。

| ID | 程式追溯 | 目標檔 | 判定 |
|---|---|---|---|
| FR1.1 | 缺列 | — | 未覆蓋 |
| FR1.2 | 缺列 | — | 未覆蓋 |
| FR1.3 | 缺列 | — | 未覆蓋 |
| FR1.4 | 缺列 | — | 未覆蓋 |
| FR2.1 | 缺列 | — | 未覆蓋 |
| FR2.2 | 缺列 | — | 未覆蓋 |
| FR2.3 | 缺列 | — | 未覆蓋 |
| FR2.4 | 缺列 | — | 未覆蓋 |
| FR2.5 | 缺列 | — | 未覆蓋 |
| FR3.1 | 缺列 | — | 未覆蓋 |
| FR3.2 | 缺列 | — | 未覆蓋 |
| FR3.3 | 缺列 | — | 未覆蓋 |
| FR3.4 | 缺列 | — | 未覆蓋 |
| FR3.5 | 缺列 | — | 未覆蓋 |
| FR4.1 | 缺列 | — | 未覆蓋 |
| FR4.2 | 缺列 | — | 未覆蓋 |
| FR4.3 | 缺列 | — | 未覆蓋 |
| FR4.4 | 缺列 | — | 未覆蓋 |
| FR5.1 | 缺列 | — | 未覆蓋 |
| FR5.2 | 缺列 | — | 未覆蓋 |
| FR5.3 | 缺列 | — | 未覆蓋 |
| FR5.4 | 缺列 | — | 未覆蓋 |
| FR6.1 | 缺列 | — | 未覆蓋 |
| FR6.2 | 缺列 | — | 未覆蓋 |
| FR6.3 | 缺列 | — | 未覆蓋 |
| FR6.4 | 缺列 | — | 未覆蓋 |
| FR7.1 | 缺列 | — | 未覆蓋 |
| FR7.2 | 缺列 | — | 未覆蓋 |
| FR7.3 | 缺列 | — | 未覆蓋 |
| FR7.4 | 缺列 | — | 未覆蓋 |
| FR8.1 | 缺列 | — | 未覆蓋 |
| FR8.2 | 缺列 | — | 未覆蓋 |
| FR8.3 | 缺列 | — | 未覆蓋 |
| FR9.1 | 缺列 | — | 未覆蓋 |
| FR9.2 | 缺列 | — | 未覆蓋 |
| FR9.3 | 缺列 | — | 未覆蓋 |
| FR9.4 | 缺列 | — | 未覆蓋 |
| FR10.1 | 缺列 | — | 未覆蓋 |
| FR10.2 | 缺列 | — | 未覆蓋 |
| FR10.3 | 缺列 | — | 未覆蓋 |
| FR10.4 | 缺列 | — | 未覆蓋 |

## 粗粒度 NFR

| ID | 程式追溯 | 判定 |
|---|---|---|
| NFR1 | 缺列；細項 NFR1.1 為 OK | 未覆蓋 |
| NFR2 | 缺列；細項 NFR2.1／NFR2.2 為 OK | 未覆蓋 |
| NFR3 | 缺列；細項 NFR3.1–NFR3.4 為 OK | 未覆蓋 |
| NFR4 | 缺列；細項 NFR4.1 為 OK | 未覆蓋 |
| NFR5 | 缺列；細項 NFR5.1 為 OK | 未覆蓋 |
| NFR6 | 缺列；細項 NFR6.1 為 Deferred | 未覆蓋 |
| NFR7 | 缺列；細項 NFR7.1–NFR7.6 為 OK | 未覆蓋 |
| NFR8 | 缺列；細項 NFR8.1–NFR8.14 為 OK | 未覆蓋 |
| NFR9 | 缺列；細項 NFR9.1 為 OK | 未覆蓋 |
| NFR10 | 缺列；細項 NFR10.1 為 OK | 未覆蓋 |
| NFR11 | 缺列；細項 NFR11.1 為 OK | 未覆蓋 |

細項 NFR7.7、NFR7.8 只出現在可觀測性需求，不在需求檔粗粒度清單，程式追溯也沒有這兩號。

## AC

下列 48 條皆在 `construction/email-mfa-auth/code-generation/traceability.json` 為 `OK`，目標檔存在。擁有單元皆為 `email-mfa-auth`。

| ID | 狀態 | 目標檔 |
|---|---|---|
| AC1.1.1 | OK | `backend/tests/test_email_mfa_register.py` |
| AC1.1.2 | OK | `backend/tests/test_email_mfa_register.py` |
| AC1.1.3 | OK | `backend/tests/test_email_mfa_register.py` |
| AC1.1.4 | OK | `backend/tests/test_email_mfa_register.py` |
| AC1.1.5 | OK | `backend/tests/test_email_mfa_register.py` |
| AC1.2.1 | OK | `backend/tests/test_email_mfa_challenge.py` |
| AC1.2.2 | OK | `backend/tests/test_email_mfa_challenge.py` |
| AC1.2.3 | OK | `backend/tests/test_email_mfa_challenge.py` |
| AC1.2.4 | OK | `backend/tests/test_email_mfa_challenge.py` |
| AC2.1.1 | OK | `frontend/tests/e2e/login-email-mfa.spec.ts` |
| AC2.1.2 | OK | `backend/tests/test_email_mfa_login.py` |
| AC2.1.3 | OK | `backend/tests/test_email_mfa_login.py` |
| AC2.1.4 | OK | `frontend/src/pages/LoginPage.tsx` |
| AC2.2.1 | OK | `backend/tests/test_email_mfa_login.py` |
| AC2.2.2 | OK | `backend/tests/test_email_mfa_challenge.py` |
| AC2.2.3 | OK | `backend/tests/test_email_mfa_session_gate.py` |
| AC2.3.1 | OK | `backend/tests/test_email_mfa_login.py` |
| AC2.3.2 | OK | `backend/tests/test_email_mfa_session_gate.py` |
| AC2.3.3 | OK | `backend/services/identity_session.py` |
| AC2.4.1 | OK | `frontend/src/pages/LoginPage.tsx` |
| AC2.4.2 | OK | `backend/tests/test_email_mfa_legacy_bind.py` |
| AC2.4.3 | OK | `backend/tests/test_email_mfa_login.py` |
| AC3.1.1 | OK | `backend/tests/test_email_mfa_challenge.py` |
| AC3.1.2 | OK | `backend/tests/test_email_mfa_challenge.py` |
| AC3.1.3 | OK | `backend/tests/test_email_mfa_challenge.py` |
| AC3.1.4 | OK | `backend/tests/test_email_mfa_challenge.py` |
| AC3.2.1 | OK | `backend/tests/test_email_mfa_login.py` |
| AC3.2.2 | OK | `backend/tests/test_email_mfa_challenge.py` |
| AC3.2.3 | OK | `backend/tests/test_email_mfa_recovery.py` |
| AC3.2.4 | OK | `backend/tests/test_email_mfa_challenge.py` |
| AC3.2.5 | OK | `backend/tests/test_email_mfa_challenge.py` |
| AC3.3.1 | OK | `backend/tests/test_email_mfa_login.py` |
| AC3.3.2 | OK | `backend/tests/test_email_mfa_login.py` |
| AC3.3.3 | OK | `backend/tests/test_email_mfa_login.py` |
| AC4.1.1 | OK | `backend/tests/test_email_mfa_login.py` |
| AC4.1.2 | OK | `backend/tests/test_email_mfa_legacy_bind.py` |
| AC4.1.3 | OK | `backend/tests/test_email_mfa_legacy_bind.py` |
| AC5.1.1 | OK | `backend/tests/test_email_mfa_reset.py` |
| AC5.1.2 | OK | `backend/tests/test_email_mfa_reset.py` |
| AC5.1.3 | OK | `frontend/src/pages/LoginPage.tsx` |
| AC5.1.4 | OK | `backend/tests/test_email_mfa_reset.py` |
| AC5.1.5 | OK | `backend/tests/test_email_mfa_reset.py` |
| AC5.2.1 | OK | `backend/tests/test_email_mfa_recovery.py` |
| AC5.2.2 | OK | `frontend/src/pages/AdminPage.tsx` |
| AC6.1.1 | OK | `frontend/src/components/Sidebar.tsx` |
| AC6.1.2 | OK | `frontend/src/components/ShareModal.tsx` |
| AC6.1.3 | OK | `backend/tests/test_me_endpoint.py` |
| AC6.1.4 | OK | `frontend/src/pages/AdminPage.tsx` |

## 未覆蓋清單

- FR1.1–FR10.4 全部 41 條
- NFR1–NFR11 全部 11 條
- NFR6.1（Deferred，不是 OK）

## 細項 NFR 在程式追溯中的狀態

NFR1.1、NFR2.1、NFR2.2、NFR3.1、NFR3.2、NFR3.3、NFR3.4、NFR4.1、NFR5.1、NFR7.1、NFR7.2、NFR7.3、NFR7.4、NFR7.5、NFR7.6、NFR8.1–NFR8.14、NFR9.1、NFR10.1、NFR11.1 為 `OK` 且目標檔存在。NFR9.1 在程式追溯標 OK，只代表有對應檔，不代表本階段已量到真實時窗。
