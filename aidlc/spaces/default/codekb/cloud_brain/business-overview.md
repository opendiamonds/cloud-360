# 業務概觀

## 業務領域

Cloud-360 是 Web 工作台，讓已登入且 `authorization_status=approved` 的使用者做多雲架構設計、Well-Architected 評核、成本估價、Terraform／OpenTofu 草稿，以及依專案／系統整理產物。README 的對象是雲端架構師、SRE、FinOps 與 Security。雲範圍是 AWS、GCP、Azure。

帳號識別字是 `users.username`（不是信箱）。註冊後可為 `pending`，此時 `role` 可為空，業務權限一律不成立（`rbac.user_can`）。通過後角色必須是 12 個 canonical role 之一。

## 目的

程式用 JWT 辨識使用者，用 `role_permissions` 決定每個 story 的 view／edit／review，再用專案擁有者與 `project_shares` 決定專案可見性。大腦是一條 WebSocket，把句子路由到已實作能力，並維持作業對象。

## 既有產品能力

| 畫面 | story | 路由 |
|---|---|---|
| 登入／註冊 | 公開 | `/login` |
| 等待授權 | 已登入且 pending | `/waiting-approval` |
| 入口（整頁大腦） | K1 view | `/` |
| 我的專案／共享／建立／詳情 | K2 | `/projects`、`/projects/shared`、`/projects/new`、`/projects/:projectId` |
| 成員 | K3 view | `/projects/:projectId/members` |
| 架構工作區 | A1 view | `/workspace` |
| Well-Architected 評核 | A3 view | `/assessment` |
| 成本 | C1 view | `/cost` |
| Terraform／掃描／Secret | D1／D2／D3 | `/iac/generate`、`/iac/scan`、`/iac/secrets` |
| 記憶 | 已登入即可 | `/memory` |
| 使用者／授權申請／權限矩陣 | J3a／J3b | `/admin/users`、`/admin/authorization-requests`、`/admin/role-permissions` |

`user_router.STORY_FEATURE_LABELS` 仍為 B／E／F／G／H 提供中文名稱，但側欄不為它們開項目。

## 身分、註冊與登入的現況

這是本 intent（信箱註冊＋MFA）的直接現況：

- **識別字**：`username`，長度 3–20，只允許英文、數字、底線；存庫前轉小寫。沒有 email 欄。
- **憑證**：密碼 6–30 字元，bcrypt 雜湊存在 `password_hash`。登入失敗一律「帳號或密碼錯誤」。
- **第二因子**：沒有。`POST /api/auth/login` 與 `POST /api/auth/register` 成功即回完整 `access_token`。
- **註冊後狀態**：`authorization_status=pending`、`role=None`，並寫一筆 `role_authorization_requests`。前端進等待頁，可改申請角色。
- **核准**：具 J3a edit 的管理員核准後寫入正式角色；拒絕會硬刪帳號（有參照則 409）。
- **工作階段**：JWT HS256，`sub`＝username，預設 8 小時；前端放 `sessionStorage`。沒有 refresh token、沒有登出後端撤銷。
- **bootstrap**：`init_db` 可建立 `admin`／Platform_Admin；local 預設密碼來自環境或 `admin123`。
- **寄信**：應用程式沒有 SMTP／郵件供應商整合。

全域角色（`rbac.CANONICAL_ROLES`）：Project_Architect、Developer、Project_Editor、Project_Admin、FinOps_Analyst、SRE、Ops_Lead、Platform_Engineer、Security_Reviewer、Platform_Admin、Platform_Owner、Project_Owner。別名只把 Security_Admin→Security_Reviewer、Engineering_Manager→Project_Editor。

專案內角色只有 `project_admin` 與 `member`。可見專案由 `project_access` 以 owner 與 `project_shares` 定義。

## 分享的現況

- 專案分享：`project_shares`，hierarchy 的 shares 端點；`SharedProjectsPage`。
- 架構圖：`diagram_shares`，`POST /api/collab/diagrams/{id}/share`。
- 估價：`estimate_shares`。
- 大腦 `shared`／`isolated` 是對話段，不是專案分享。

## 大腦對話的現況

有 K1 view 才連 `/api/brain/ws`。入口頁 `EntryPage` 使用全站唯一大腦連線；功能分組讀 `frontend/src/nav/featureGroups.ts`，側欄與入口共用。大腦可交辦能力在前端標為 `architecture-design`、`well-architected-review`、`cost-finops`。
