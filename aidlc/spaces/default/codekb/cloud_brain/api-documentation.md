# API 文件

HTTP 路徑以已提交的 `openapi.json` 為準，共 68 條（含 `GET /`）。下面只記方法、授權與和本 intent 有關的行為。WebSocket 不在這份規格裡。

認證除了登入、註冊與 `GET /api/auth/roles/catalog` 之外，其餘業務端點要 `Authorization: Bearer`。JWT 演算法 HS256，預設 8 小時（`ACCESS_TOKEN_EXPIRE_MINUTES`）。未核准帳號在 story 閘門上得到 403，訊息是「帳號尚未通過管理員授權，無法使用業務功能」。

## 身分與權限

| 方法與路徑 | 閘門 | 行為 |
|---|---|---|
| POST /api/auth/register | 無 | 建立帳號與角色申請 |
| POST /api/auth/login | 無 | 回 access_token、username、role、authorization_status |
| GET /api/auth/me | 登入 | 回 id、角色、授權狀態、permissions 地圖、pending_request |
| PATCH /api/auth/me/authorization-request | 登入 | 申請者更新自己的申請 |
| GET /api/auth/roles/catalog | 無 | 每個 canonical role 的中文功能標籤；不含 J1 |
| GET /api/auth/roles | J3a view | 角色清單 |
| GET /api/auth/list | J3a view | 使用者分頁 |
| GET /api/auth/authorization-requests | J3a view | 授權申請 |
| POST /api/auth/authorization-requests/{request_id}/approve | J3a edit | 核准。`Platform_Admin` 可核准全部；`Project_Admin` 不可核准 `Platform_Admin` 與 `Platform_Owner` |
| POST /api/auth/authorization-requests/{request_id}/reject | J3a edit | 拒絕 |
| PUT /api/auth/{user_id}/active | J3a edit | 停用前呼叫成員守門。會讓某些專案失去最後一位合格管理者時回 409，本體列出那些專案 |
| PUT /api/auth/{user_id}/role | J3a edit | 改全域角色 |
| DELETE /api/auth/{user_id} | J3a edit | 刪除前做參照預檢；空的預設專案可一併清掉 |
| GET /api/auth/role-permissions | J3b view | 矩陣 |
| PUT /api/auth/role-permissions | J3b edit | 更新矩陣。執行期以此表為準，不是 seed 檔 |
| POST /api/auth/role-permissions/reset-defaults | J3b edit | 重寫預設矩陣 |

`permissions` 的 view 在伺服器是 `can_view or can_edit or can_review`。edit 只看 `can_edit`。review 只看 `can_review`。

## 專案階層

授權在 `HierarchyFacade`，不在 router dependency。缺 K2 的動作回 403。專案不存在與不可見回同一句 404。

| 方法與路徑 | 全域動作 | 其他條件 |
|---|---|---|
| GET /api/hierarchy/projects | K2 view | 可見集合。空集合也要先通過 K2 |
| POST /api/hierarchy/projects | K2 edit | 同交易寫入建立者的 `project_admin`。名稱衝突 409。沒有改名 |
| GET /api/hierarchy/projects/{project_id}/systems | K2 view | 該專案必須可見 |
| POST /api/hierarchy/projects/{project_id}/systems | K2 edit | 可見，且既有擁有者檢查 |
| DELETE /api/hierarchy/projects/{project_id} | K2 edit | 可見，且 `project_admin`（或回填前的零成員擁有者）。底下仍有系統則 409 |
| DELETE /api/hierarchy/systems/{system_id} | K2 edit | 所屬專案可見且呼叫者是該專案的 `project_admin`。仍有架構圖則 409 |
| PUT /api/hierarchy/diagrams/{diagram_id}/system | K2 edit | 圖的擁有者、目標系統所屬專案可見。`system_id: null` 取消掛載 |
| GET /api/hierarchy/diagram-changes | K2 view | `source` 只有 `brain_orchestration`。經 A1 頁面改的圖不會出現在這裡 |

## 專案成員

Router dependency 先看 K3。facade 再看專案是否存在、呼叫者是不是成員、管理動作是不是 `project_admin`。

| 方法與路徑 | 全域 | per-project |
|---|---|---|
| GET /api/membership/projects/{project_id}/members | K3 view | 必須是成員，否則 404 |
| POST /api/membership/projects/{project_id}/members | K3 edit | 必須是 `project_admin`。受邀者要有 K3 view。角色只接受 `project_admin` 或 `member`。重複邀請拒絕。201 |
| DELETE /api/membership/projects/{project_id}/members/{user_id} | K3 edit | `project_admin`。已非成員回 204。移掉最後一位合格管理者回 409 |
| PATCH /api/membership/projects/{project_id}/members/{user_id} | K3 edit | `project_admin`。升任要受影響者通過 `is_qualified_successor`（含 K3 edit）。降到零位管理者回 409。成功寫 `reselection_events`，`cause=manual_role_change` |
| GET /api/membership/reselections/pending | K3 view | 只回呼叫者自己、`cause=auto_reselection` 且未確認的事件 |
| POST /api/membership/reselections/{event_id}/acknowledge | K3 view | 不是自己的或已確認回 404 |

## 需求欄位

| 方法與路徑 | 條件 |
|---|---|
| GET /api/requirements/systems/{system_id}/fields | 全域 K4 view，且是該系統所屬專案的成員 |
| PUT /api/requirements/systems/{system_id}/fields/{agent_group}/{field_key} | K4 edit，且是成員。本體含 `value` 與可空的 `on_behalf_of` |
| DELETE 同一路徑 | K4 edit，且是成員。清空保留列 |

`system_id` 在這組端點是字串。非成員與不存在都收成 404。

## 架構圖與分享

| 方法與路徑 | 閘門 | 行為 |
|---|---|---|
| GET /api/collab/diagrams | A1 view | 自己的圖與分享給自己的圖 |
| POST /api/collab/diagrams | A1 edit | 建立圖 |
| GET /api/collab/diagrams/{diagram_id} | A1 view | 擁有者或被分享者 |
| PUT /api/collab/diagrams/{diagram_id} | A1 edit | 更新 |
| DELETE /api/collab/diagrams/{diagram_id} | A1 edit | 僅擁有者。先清分享與聊天 |
| POST /api/collab/diagrams/{diagram_id}/share | A1 edit | 僅擁有者。本體 `user_ids`，整份取代 `diagram_shares` |
| GET／PUT／DELETE /api/collab/diagrams/{diagram_id}/chat | A1 | 該使用者在該圖上的聊天 |
| GET /api/collab/users | A1 view | 分享對話框的使用者清單 |
| GET /api/collab/workspace/bootstrap、PUT /api/collab/workspace/last-opened | A1 | 工作區啟動與最後開啟的圖 |
| WebSocket /api/collab/ws/{workspace_id} | A1 | 協同編輯。不在 openapi.json |

架構產生與評核在 `/api/architecture/*`：`POST /generate`、`POST /generate-wa-collab` 用 A1；reviews 與 lens 用 A3。A3 review 才能改 active lens。

## 成本與 IaC

成本前綴 `/api/cost/v1`。上傳、改名儲存、刪除、取代分享要 C1 edit。讀取集合、分享名單、建議與 SSE `GET /sets/{set_id}/advice/stream` 要 C1 view。沒有看到 C2、C3 的 `require_story_action`；這兩個 story 只存在矩陣。

IaC 前綴 `/api/iac`。`POST /generate`、`/advice`、`/files`、`/save`、`GET /download` 要 D1 edit。`GET /readiness`、`GET /session` 要 D1 view。`POST /scan`、`/scan-advice` 要 D2 edit。`POST /secrets/rewrite` 要 D3 edit。

## 記憶

前綴 `/api/memory`。不使用 story id。列表與刪除只限擁有者；刪除非擁有者回 404。`PUT /records/{memory_id}/scope` 先判角色再取列，無權是 403。`GET /audit-events` 同樣走角色模型。

## 大腦

`WebSocket /api/brain/ws`。子協定 `cloud360.brain.v1` 加上 `bearer.<jwt>`，不讀 query string。未提供協定名、全站滿 200 條或該使用者滿 10 條時，upgrade 階段 HTTP 403。握手後沒有 K1 關閉碼 4403；認證失敗 4401；版本不合 4400。`page` 只有 `entry`、`workspace`、`assessment`。共享模式訊息的 `scope` 只有 `workspace` 與 `assessment`。

## 內部呼叫

- `main.py` 把 `MembershipFacade` 注入大腦閘道。閘道的對象目錄與名稱推送只拿注入的 `project_visibility`。
- `work_orchestrator` 用行程內的 HTTP client 回打既有的架構、評核與估價端點，授權仍走那些端點的 story 閘門。
- `intent_routing` 不建立 router。
- `mcp_bridge` 用 httpx 呼叫 backend，啟動時不先打後端。
