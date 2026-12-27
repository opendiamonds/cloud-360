# API 文件

HTTP 以 committed `openapi.json` 為準（本輪機械盤點 73 條 path）。WebSocket 不在 OpenAPI 內。錯誤本體多數是 FastAPI 的 `{"detail": ...}`；少數 409／500 有顯式 model。

## 公開（無 Bearer）

| 方法 | 路徑 | 說明 |
|---|---|---|
| GET | `/` | 健康字串 |
| POST | `/api/auth/login` | 帳號密碼登入，回 JWT |
| POST | `/api/auth/register` | 帳號密碼＋申請角色，回 JWT 且 pending |
| GET | `/api/auth/roles/catalog` | 註冊頁角色功能目錄 |

### POST /api/auth/login

- Body：`{ "username": string, "password": string }`（`LoginRequest`）
- 200：`LoginResponse`＝`access_token`、`token_type=bearer`、`username`、`role`、`authorization_status`
- 401：帳號或密碼錯誤
- 403：帳號停用
- 無速率限制、無 MFA 挑戰欄位

### POST /api/auth/register

- Body：`{ "username", "password", "requested_role" }`
- 400：空值、username 長度／字元、密碼長度、角色無效、帳號已存在
- 200：立刻發 token，`role=null`，`authorization_status=pending`
- 沒有信箱驗證步驟

## 已登入身分與管理（前綴 `/api/auth`）

| 方法 | 路徑 | 授權 |
|---|---|---|
| GET | `/api/auth/me` | Bearer |
| PATCH | `/api/auth/me/authorization-request` | Bearer，僅 pending |
| GET | `/api/auth/roles` | Bearer |
| GET | `/api/auth/list` | J3a view |
| GET | `/api/auth/authorization-requests` | J3a view |
| POST | `/api/auth/authorization-requests/{id}/approve` | J3a edit |
| POST | `/api/auth/authorization-requests/{id}/reject` | J3a edit |
| PUT | `/api/auth/{user_id}/role` | J3a edit |
| PUT | `/api/auth/{user_id}/active` | J3a edit |
| DELETE | `/api/auth/{user_id}` | J3a edit |
| GET／PUT | `/api/auth/role-permissions` | J3b view／edit |
| POST | `/api/auth/role-permissions/reset-defaults` | J3b review |

`GET /api/auth/me` 欄位：id、username、role、is_active、authorization_status、permissions、pending_request、last_opened_diagram_id。沒有 email、沒有 mfa_enabled。

JWT：`Authorization: Bearer`，`sub`＝username。缺 token 回 401「未登入」。

## 架構 `/api/architecture`

generate、generate-wa-collab、diagrams/render-png、reviews CRUD 與 retry／persist／commit-collab／detect-provider、lens active／validate／suggest／new-question-template。皆需 Bearer＋對應 A1／A3 權限。

## 協作 `/api/collab`

diagrams 列表／建立／讀寫刪、chat 讀寫清、share、users、workspace bootstrap、last-opened。

WebSocket：`/api/collab/ws/{workspace_id}?token=`。query 帶 JWT。只轉發 draw.io XML。

## 成本 `/api/cost/v1`

sets 上傳／列表／讀寫刪、advice 與 advice/stream、shares、share-users。閘門 C1。

## 階層 `/api/hierarchy`

projects 列表／建立／刪除／deletion-preview、shared、share-users、專案 shares、systems 列表／建立／刪除、diagram 掛系統、diagram-changes。K2 在 facade。

## 成員 `/api/membership`

projects/{id}/members 列表／邀請／改角色／移出；reselections pending／acknowledge。全域 K3＋per-project。

## 記憶 `/api/memory`

records CRUD、scope 放寬、audit-events。擁有者模型，不走 story id。

## 需求欄位 `/api/requirements`

systems/{id}/fields 讀；`{agent_group}/{field_key}` 寫與清。K4 在 facade。

## IaC `/api/iac`

generate、scan、scan-advice、advice、secrets/rewrite、files、save、download、session、readiness。D1／D2／D3。

## 大腦 WebSocket

- 路徑：`/api/brain/ws`
- 子協定：`cloud360.brain.v1` ＋ `bearer.<jwt>`
- 關閉碼：4401 認證、4403 無 K1、4400 版本、1011 內部
- 契約：`ws-contract.json`

## 前端 UI 路徑（App.tsx）

`/login`、`/403`、`/waiting-approval`、`/`、`/workspace`、`/assessment`、`/cost`、`/memory`、`/projects`、`/projects/shared`、`/projects/new`、`/projects/:projectId`、成員兩層、`/admin/users`、`/admin/authorization-requests`、`/admin/role-permissions`、`/iac/:step`。未登入的受保護路由導向 `/login`。

## MCP

獨立 bridge 行程對 backend HTTP 做 allowlist 工具呼叫。不是瀏覽器登入路徑。
