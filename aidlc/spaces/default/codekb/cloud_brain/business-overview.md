# 業務概觀

## 業務領域

Cloud-360 是一個 Web 工作台，讓已登入且授權狀態為 `approved` 的使用者做多雲架構設計、Well-Architected 評核、成本估價、Terraform／OpenTofu 草稿，以及依專案／系統整理這些產物。README 寫的對象是雲端架構師、SRE、FinOps 與 Security。支援的雲在產品敘述與架構圖評核欄位裡是 AWS、GCP、Azure。

帳號有一個全域 `users.role`。註冊後可以是 `pending`，此時 `role` 可為空，業務權限一律不成立（`rbac.user_can`）。通過後角色必須是 11 個 canonical role 之一，否則 `user_can` 回 false。

## 目的

程式實際做的事是：用 JWT 辨識使用者，用 `role_permissions` 決定每個 story 的 view／edit／review，再用專案擁有者與 `project_shares` 決定這個人看不看得到某一個專案（以及掛在其上的產物）。大腦是一條 WebSocket，把使用者的句子路由到三個已實作能力，並在畫面上維持作業對象（專案、系統、架構圖）。

## 既有產品能力

側欄與路由真正掛上的功能，以及對應的 story id：

| 畫面 | story | 路由 |
|---|---|---|
| 入口（整頁大腦） | K1 view | `/` |
| 我的專案／共享專案／建立／詳情 | K2 view；建立要 K2 edit | `/projects`、`/projects/shared`、`/projects/new`、`/projects/:projectId` |
| 成員 | K3 view | `/projects/:projectId/members` |
| 架構工作區 | A1 view（A2、A4 執行期併入 A1） | `/workspace` |
| Well-Architected 評核 | A3 view | `/assessment` |
| 成本 | C1 view | `/cost` |
| Terraform 產出／掃描／Secret | D1／D2／D3 view | `/iac/generate`、`/iac/scan`、`/iac/secrets` |
| 記憶 | 不使用 story id；要已登入 | `/memory` |
| 使用者管理／權限矩陣 | J3a／J3b view | `/admin/users`、`/admin/role-permissions` |

側欄頂層功能組（有權限才顯示）：入口、專案管理（我的／共享）、架構、成本、基礎建設（IaC）、系統管理。意圖 261213 要把入口空狀態對齊「使用者可存取的頂層功能組」，並排除專案管理與使用者／系統管理。

`user_router.STORY_FEATURE_LABELS` 另外為 B1–B3、E1–E3、F1–F3、G1–G3、H1–H3 提供中文名稱，`role_permissions` 也有這 15 個 story 的 seed 列。backend 的 `require_story_action` 沒有呼叫這些 id，側欄也不為它們開項目。

## 角色、專案可見性與分享的現況

全域角色顯示名（`ROLE_DISPLAY_NAMES`）是：`Project_Architect` 雲端架構師、`Developer` 開發者、`Project_Editor` 專案編輯、`Project_Admin` 專案管理員、`FinOps_Analyst` FinOps 分析師、`SRE`、`Ops_Lead` 維運主管、`Platform_Engineer` 平台工程師、`Security_Reviewer` 資安審查員、`Platform_Admin` 平台管理員、`Platform_Owner` 平台擁有者。別名只把 `Security_Admin` 映到 `Security_Reviewer`、`Engineering_Manager` 映到 `Project_Editor`。沒有 `Viewer`，也沒有 `Project_Owner`。

專案內角色是另一層，只有 `project_admin` 與 `member`（`ProjectRole`）。註解寫明 `owner` 是 `projects.owner_user_id` 這個欄位，不是成員角色；建立專案時同一交易會把建立者寫成 `project_admin`，`invited_by` 為空。

**可見專案（現行）**：`project_access` 以 `owner_user_id` 與 `project_shares` 定義「可用／可見」。`GET /api/hierarchy/projects` 回**自己建立的**專案（`my_project_ids`；平台管理員為全部）。`GET /api/hierarchy/projects/shared` 回分享給自己、且不是自己建立的專案。缺 K2 view 時兩者皆 403。前端「我的專案」與「共享專案」分頁對應這兩支；大腦 ObjectPicker 的 `listUsableProjects` 合併兩者。

成員管理仍要兩層都過：全域 K3，加上 per-project 角色。非成員得到與「專案不存在」相同的 404。`project_admin` 才能邀請、移出、改角色。

沒有專案改名或專案設定的 HTTP 端點。K2 edit 在階層 API 上對應建立專案、建立系統、刪除專案、刪除系統、把自己的架構圖掛到系統或取消掛載、以及分享／收回。

## 分享的現況

**專案分享已實作。** 表 `project_shares`；端點在 hierarchy：`POST/GET/DELETE .../shares`、`GET .../share-users`、`GET .../deletion-preview`。`SharedProjectsPage` 呼叫 `listSharedProjects` 並列出系統。分享後，掛在該專案系統上的產物對被分享者可見；編輯仍看被分享者自己的角色（`project_access` 檔頭）。

另外仍存在的分享：

- 架構圖：`diagram_shares`，`POST /api/collab/diagrams/{diagram_id}/share`
- 估價：`estimate_shares`，`PUT /api/cost/v1/sets/{set_id}/shares`
- 大腦的 `SharingModePayload.mode` 是對話段 `shared`／`isolated`，不是專案分享

## 大腦對話的現況

有 K1 view 的人會連上 `/api/brain/ws`。沒有 K1 時關閉碼 4403。

入口空狀態 `EntryEmptyState` 目前渲染六張 **agent 服務範例卡**（架構設計、架構檢視、成本分析、Terraform 產出、IaC 安全掃描、Secret／敏感值），依 story／`canArch` 過濾；點卡片把範例句填入輸入框，不送出。這與側欄頂層功能組（架構／成本／基礎建設）**不是同一資料模型**——正是 261213 要改的落差。

後端可路由能力的封閉集合仍是 `architecture-design`、`well-architected-review`、`cost-finops`。反問 `kind=intent` 由 `ClarifyCandidates` 選候選；沒有「導向需上傳功能頁」的按鈕型回應。ObjectPicker 會列出共享專案，但以 `isOwnedByMe` 禁止選為作業對象。
