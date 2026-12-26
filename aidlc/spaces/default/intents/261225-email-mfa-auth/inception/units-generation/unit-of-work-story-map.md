# 故事對應

上游：`components.md`、`decisions.md`、`requirements.md`、`stories.md`。
每一則故事都由 U1 `email-mfa-auth` 實作。單元內只列故事分組，不當作跨單元的施工順序。

| Story | Unit ID | Unit | Directory |
|---|---|---|---|
| US1.1 | U1 | email-mfa-auth | u1-email-mfa-auth |
| US1.2 | U1 | email-mfa-auth | u1-email-mfa-auth |
| US2.1 | U1 | email-mfa-auth | u1-email-mfa-auth |
| US2.2 | U1 | email-mfa-auth | u1-email-mfa-auth |
| US2.3 | U1 | email-mfa-auth | u1-email-mfa-auth |
| US2.4 | U1 | email-mfa-auth | u1-email-mfa-auth |
| US3.1 | U1 | email-mfa-auth | u1-email-mfa-auth |
| US3.2 | U1 | email-mfa-auth | u1-email-mfa-auth |
| US3.3 | U1 | email-mfa-auth | u1-email-mfa-auth |
| US4.1 | U1 | email-mfa-auth | u1-email-mfa-auth |
| US5.1 | U1 | email-mfa-auth | u1-email-mfa-auth |
| US5.2 | U1 | email-mfa-auth | u1-email-mfa-auth |
| US6.1 | U1 | email-mfa-auth | u1-email-mfa-auth |

## 單元內分組

- 註冊與驗證：US1.1、US1.2
- 登入與過渡：US2.1、US2.2、US2.3、US2.4
- 第二因子：US3.1、US3.2、US3.3
- 舊帳號綁定：US4.1
- 重設與無法恢復：US5.1、US5.2
- 對外仍用 username：US6.1

## 涵蓋

13 則故事都指到 U1。U1 有上述全部列。沒有跨單元的故事。
