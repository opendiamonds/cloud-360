# API 文件

HTTP 路徑以已提交的 `openapi.json` 為準。下面保留既有身分／成員／成本摘要，並更新專案分享與大腦相關行為。

認證除了登入、註冊與 `GET /api/auth/roles/catalog` 之外，其餘業務端點要 `Authorization: Bearer`。

## 身分與權限

| 方法與路徑 | 閘門 | 行為 |
|---|---|---|
| POST /api/auth/register | 無 | 建立帳號與角色申請 |
| POST /api/auth/login | 無 | 回 access_token、role、authorization_status |
| GET /api/auth/me | 登入 | 回 id、permissions 地圖 |
| 其餘 auth／角色／矩陣 | J3a／J3b | 見既有實作 |

`permissions` 的 view 在伺服器是 `can_view or can_edit or can_review`。

## 專案階層與分享

授權在 facade／`project_access`。缺 K2 回 403。專案不存在與不可見回同一句 404。

| 方法與路徑 | 全域動作 | 行為 |
|---|---|---|
| GET /api/hierarchy/projects | K2 view | **自己建立的**專案（平台管理員全部） |
| GET /api/hierarchy/projects/shared | K2 view | 分享給自己且非自己建立 |
| POST /api/hierarchy/projects | K2 edit | 同交易寫入建立者 `project_admin` |
| GET /api/hierarchy/projects/{id}/systems | K2 view | `can_see_project`（含被分享）後列系統 |
| POST …/systems | K2 edit | 建立系統 |
| GET /api/hierarchy/projects/share-users | K2 edit | 可選分享對象 |
| POST /api/hierarchy/projects/{id}/shares | K2 edit | 建立分享；已存在回 200 |
| GET /api/hierarchy/projects/{id}/shares | K2 edit | 分享名單 |
| DELETE …/shares/{recipient} | K2 edit | 收回 |
| GET …/deletion-preview | K2 view | 刪除預覽（建立者或平台管理員） |
| PUT /api/hierarchy/diagrams/{id}/system | K2 edit | 掛載／取消掛載架構圖 |
| GET /api/hierarchy/diagram-changes | K2 view | 僅 `brain_orchestration` 來源 |

前端 `listUsableProjects`＝上述「我的」∪「共享」。

## 專案成員／需求／架構圖／成本／IaC／記憶

行為與既有 CodeKB 一致：成員走 `/api/membership`（K3）；需求 K4；collab 架構圖與 `diagram_shares`；成本 `/api/cost/v1`；IaC `/api/iac`；記憶 `/api/memory` 不使用 story id。細節見先前 full scan；本次未重列全部端點表。

## 大腦

`WebSocket /api/brain/ws`。子協定 `cloud360.brain.v1`＋`bearer.<jwt>`。無 K1 → 4403。

客戶端訊息含 `user_message`、`select_clarify_candidate`、`set_work_target` 等。伺服器可送 `clarify`（kind：`intent`／`target`／`pick_system`／`pick_diagram`／`resume_draft_or_new`／`new_or_modify`）、`token`、`work_items`、`work_target`、`done`、`error`。

可交辦能力封閉集合：`architecture-design`、`well-architected-review`、`cost-finops`。反問候選 label 由伺服器 `clarify_label` 組出。閘道 catalog 列專案用 `list_usable_projects`，但展開系統仍走擁有者斷言。

## 內部呼叫

- `intent_routing` 無 router；Decisions API 組題後進 predicate。
- `work_orchestrator` 以 CapabilityClient 回打架構／評核／成本 HTTP。
- `mcp_bridge` 用 httpx 呼叫 backend，反向不成立。
