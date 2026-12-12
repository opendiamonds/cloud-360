# 業務概觀

## 業務領域

Cloud-360 是一個 Web 工作台，讓已登入且授權狀態為 `approved` 的使用者做多雲架構設計、Well-Architected 評核、成本估價、Terraform／OpenTofu 草稿，以及依專案／系統整理這些產物。README 寫的對象是雲端架構師、SRE、FinOps 與 Security。支援的雲在產品敘述與架構圖評核欄位裡是 AWS、GCP、Azure。

帳號有一個全域 `users.role`。註冊後可以是 `pending`，此時 `role` 可為空，業務權限一律不成立（`rbac.user_can`）。通過後角色必須是 11 個 canonical role 之一，否則 `user_can` 回 false。

## 目的

程式實際做的事是：用 JWT 辨識使用者，用 `role_permissions` 決定每個 story 的 view／edit／review，再用專案成員列決定這個人看不看得到某一個專案。大腦是一條 WebSocket，把使用者的句子路由到三個已實作能力，並在畫面上維持作業對象（專案、系統、架構圖）。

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

`user_router.STORY_FEATURE_LABELS` 另外為 B1–B3、E1–E3、F1–F3、G1–G3、H1–H3 提供中文名稱，`role_permissions` 也有這 15 個 story 的 seed 列。backend 的 `require_story_action` 沒有呼叫這些 id，側欄也不為它們開項目。

K 的標籤在 `user_router.py`：K1 統一入口頁、K2 專案／系統階層、K3 專案成員管理、K4 需求欄位。權限矩陣頁 `RolePermissionsPage` 的 `STORY_LABELS` 沒有 K1–K4。

## 角色、專案可見性與分享的現況

全域角色顯示名（`ROLE_DISPLAY_NAMES`）是：`Project_Architect` 雲端架構師、`Developer` 開發者、`Project_Editor` 專案編輯、`Project_Admin` 專案管理員、`FinOps_Analyst` FinOps 分析師、`SRE`、`Ops_Lead` 維運主管、`Platform_Engineer` 平台工程師、`Security_Reviewer` 資安審查員、`Platform_Admin` 平台管理員、`Platform_Owner` 平台擁有者。別名只把 `Security_Admin` 映到 `Security_Reviewer`、`Engineering_Manager` 映到 `Project_Editor`。沒有 `Viewer`，也沒有 `Project_Owner`。

專案內角色是另一層，只有 `project_admin` 與 `member`（`ProjectRole`）。註解寫明 `owner` 是 `projects.owner_user_id` 這個欄位，不是成員角色；建立專案時同一交易會把建立者寫成 `project_admin`，`invited_by` 為空。

`rbac_seed_data.py` 裡與專案相關的預設旗標（view, edit, review）：

K2 專案／系統階層

- view 且 edit：`Project_Architect`、`Project_Editor`、`Project_Admin`、`Platform_Admin`
- 只 view：`Developer`、`FinOps_Analyst`、`SRE`、`Ops_Lead`、`Platform_Engineer`、`Security_Reviewer`、`Platform_Owner`
- 沒有任何角色的 K2.review 是 true

K3 專案成員管理，以及 K4 需求欄位，seed 列相同

- view 且 edit：`Project_Architect`、`Project_Editor`、`Project_Admin`、`Platform_Admin`
- 只 view：`Developer`、`FinOps_Analyst`、`Security_Reviewer`、`Platform_Owner`
- 三旗標都 false：`SRE`、`Ops_Lead`、`Platform_Engineer`

K1 統一入口頁

- 只 view、edit 與 review 都 false：`Project_Architect`、`Developer`、`Project_Editor`、`Project_Admin`、`FinOps_Analyst`、`Security_Reviewer`、`Platform_Admin`、`Platform_Owner`
- 三旗標都 false：`SRE`、`Ops_Lead`、`Platform_Engineer`

可見專案的唯一查詢是成員列，聯集「請求者是擁有者且該專案在 `project_members` 一列都沒有」。有成員列的專案，擁有者若不在成員裡就看不到，這包含被移出的建立者。`GET /api/hierarchy/projects` 回的就是這份集合，缺 K2 view 時即使集合是空的也回 403。前端「我的專案」直接列這份結果，不依擁有者再切一刀。

`Platform_Admin` 因此不是「看得到每個人的專案」。他的 K2.edit 是 true，所以他可以建立專案；對別人的專案，他仍要有成員列才看得到，刪除還要該列的角色是 `project_admin`。

成員管理要兩層都過：全域 K3，加上 per-project 角色。非成員得到與「專案不存在」相同的 404。`project_admin` 才能邀請、移出、改角色。邀請門檻是受邀者有 K3.view，不是 K3.edit，所以只有 view 的角色也可以被邀請，包含被邀請成 `project_admin`。把既有成員升成 `project_admin`，以及停用帳號後的自動改選，走 `is_qualified_successor`：帳號啟用、授權 `approved`、全域角色有 K3.edit。前端 `canManage` 是「自己那一列是 `project_admin`」而且 `can("K3","edit")`。註解裡曾把 `project_owner` 算進這個判斷，下一行寫明程式只比較 `project_admin`。

沒有專案改名或專案設定的 HTTP 端點。K2 edit 在階層 API 上對應建立專案、建立系統、刪除專案、刪除系統、把自己的架構圖掛到系統或取消掛載。刪除專案或系統還要 `can_administer_project`。專案詳情頁首只有「成員」連結；註解寫設定按鈕沒有目的地，所以不渲染。

## 分享的現況

專案分享尚未實作。`SharedProjectsPage` 的註解寫「清單來源尚未定義」，畫面文字是「共享專案的清單尚未提供。」側欄在有 K2 view 時仍會顯示「共享專案」。

已經存在的分享是別的資源：

- 架構圖：`diagram_shares`，`POST /api/collab/diagrams/{diagram_id}/share`。要 A1 edit，而且 `user_diagrams.user_id` 必須是呼叫者。分享名單整份取代。
- 估價：`estimate_shares`，`PUT /api/cost/v1/sets/{set_id}/shares`。要 C1 edit。
- 大腦的 `SharingModePayload.mode` 是對話段 `shared` 或 `isolated`，範圍只有 workspace 與 assessment。入口頁固定共用段。這不是把專案分享給另一個使用者。

## 大腦對話的現況

有 K1 view 的人會連上 `/api/brain/ws`。沒有 K1 時關閉碼 4403，浮動小助手不顯示，入口頁也不會成為預設落地頁。

入口空狀態 `EntryEmptyState` 只渲染大腦能交辦的兩張卡：架構（`canArch('view')` 或 A3 view）與成本（C1 view）。點卡片把範例句填進輸入框，不送出。元件註解寫其餘六張與「最近的對話」不渲染。

後端可路由能力的封閉集合是 `architecture-design`、`well-architected-review`、`cost-finops`，順序固定為設計、評核、成本。對話區本身顯示使用者句子、串流回覆、反問候選、工作項與重試，不依權限再長出一排功能按鈕。
