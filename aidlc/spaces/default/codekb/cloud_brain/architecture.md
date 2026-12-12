# 架構

## Architecture Analysis

### System Overview

執行中的系統是一個 FastAPI 行程加一個 React 單頁，中間用 JWT 與一條大腦 WebSocket。PostgreSQL 存使用者、權限矩陣、架構圖、專案階層、成員、估價、記憶與需求欄位。Redis 給 session。部署 compose 另有 Ollama、MCP bridge 與 Cloudflare tunnel。對外只讓 nginx 被 tunnel 碰到；backend、db、redis、ollama、mcp-bridge 在內部網路。

`main.py` 在啟動時建立大腦閘道，注入 `MembershipFacade` 當可見性的唯一組裝點，然後 `init_db`、補專案成員、掛上各 router。大腦閘道自己的檔頭禁止它 import 成員關係符號。

### Architectural Style

模組化單體。HTTP 與 WebSocket 都進同一個 FastAPI app。MCP bridge 是第二個 Python 行程，由 compose 的 `mcp-bridge` 服務啟動，backend 行程不 import `mcp_bridge`。沒有以雲函式或獨立微服務切開的架構、成本、IaC。

### Component Relationships

```mermaid
flowchart TB
    subgraph web [Web]
        Router[App routes]
        AuthCtx[AuthContext]
        BrainUI[Brain UI]
    end
    subgraph api [FastAPI]
        Rbac[rbac.user_can]
        Hierarchy[hierarchy facade]
        Members[membership facade]
        BrainGw[brain gateway]
        Collab[collab router]
        Cost[cost routers]
        Iac[iac router]
    end
    subgraph data [Data]
        Pg[(PostgreSQL)]
        Redis[(Redis)]
    end
    Router --> AuthCtx
    AuthCtx -->|GET /api/auth/me| Rbac
    Router --> Hierarchy
    Router --> Members
    BrainUI --> BrainGw
    BrainGw --> Hierarchy
    BrainGw -->|injected visibility| Members
    Hierarchy --> Members
    Hierarchy --> Pg
    Members --> Pg
    Rbac --> Pg
    Collab --> Pg
    Cost --> Pg
    Iac --> Pg
    BrainGw --> Redis
```

文字說明：瀏覽器的路由讀 `AuthContext` 裡由 `/api/auth/me` 帶回的 permissions。專案清單與成員呼叫打進 hierarchy 與 membership facade，兩者最後都讀 PostgreSQL。大腦 WebSocket 不直接查成員表；可見性閉包在 `main.py` 注入。架構圖分享走 collab router。成本與 IaC 各自的 router 用 story 閘門後寫自己的表或 session。

### Data Flow

登入後前端把 bearer token 放在 `sessionStorage`。`/api/auth/me` 回角色、授權狀態，以及該角色的 `{story_id: {view, edit, review}}`。前端 `can()` 只讀這份快取；未核准帳號直接 false。

專案清單：membership 算出可見 id，hierarchy 依 id 讀 `projects`，之前會先檢查 K2 view。建立專案：hierarchy 插入 `projects`（`owner_user_id` 為呼叫者，`is_default` false）並 flush，membership 插入 `project_admin` 列，然後一次 commit。

大腦：WebSocket 握手用子協定裡的 bearer。通過 K1 後，使用者句子進 intent routing，能力值域只有三個。作業對象的名稱推送再經注入的可見性過濾。

### Key Design Decisions

- 全域角色與專案內角色分兩層。任一層不通過就拒絕。非成員與不存在共用 404 與同一句訊息，避免用狀態碼探測專案編號。
- 可見性只有 `_visible_project_ids_select` 一份。列舉與寫入守門都呼叫它。
- 建立專案與建立者的 `project_admin` 列在同一交易。分開 commit 會留下零成員專案，而「至少一位管理者」的守門只擋「減少管理者」。
- A1、A2、A4 執行期都讀 A1 那一列。
- 大腦單一行程：連線登錄在記憶體。Dockerfile 與 compose 不得把 uvicorn worker 設成多個，否則扇出會靜默失效。
- `reselection_events.project_id` 故意沒有指向 `projects` 的外鍵，專案刪掉後稽核還在。

### Improvement Opportunities

這些是掃描看到的落差，不是新的權限規則。

- `/projects/shared` 已佔導覽位置，沒有清單 API，也沒有專案分享表。被邀請的專案目前出現在「我的專案」。
- 權限矩陣的 B、E、F、G、H story 有 seed 與註冊目錄標籤，沒有對應的路由閘門。
- 入口空狀態只畫兩張卡；可路由能力也只有三個。對話區沒有「目前使用者每個可用功能一顆按鈕」的元件。
- `Platform_Admin` 的 K2 是可編輯，而且看不到非成員專案。這與「系統管理員檢視全部、不能改」不是同一套規則。
- `MembersListPage` 的註解仍描述自動改選不過濾 K3.edit；服務層 `reselect_for_project` 已用 `is_qualified_successor`。

## Interaction Diagrams

### 列出可見專案

```mermaid
sequenceDiagram
    participant UI as ProjectsListPage
    participant API as hierarchy_router
    participant Mem as MembershipFacade
    participant H as HierarchyFacade
    participant DB as PostgreSQL
    UI->>API: GET /api/hierarchy/projects
    API->>Mem: list_visible_projects
    Mem->>DB: UNION 成員列與零成員的擁有者專案
    Mem->>H: list_projects_by_ids
    H->>H: user_can K2 view
    H->>DB: 讀 projects
    H-->>UI: ProjectOut 陣列，依 id 遞增
```

文字說明：清單頁先打專案列表，再以並行上限 4 的佇列對每個專案打系統列表。使用者不是成員、也不是「零成員專案的擁有者」的專案不會出現。缺 K2 view 得到 403，不是空陣列。

### 建立專案並寫入管理者

```mermaid
sequenceDiagram
    participant UI as ProjectCreatePage
    participant API as hierarchy_router
    participant Mem as MembershipFacade
    participant H as HierarchyFacade
    participant DB as PostgreSQL
    UI->>API: POST /api/hierarchy/projects
    API->>Mem: create_project_with_owner
    Mem->>H: create_project_nocommit
    H->>H: user_can K2 edit
    H->>DB: INSERT projects，flush
    Mem->>DB: INSERT project_members project_admin
    Mem->>DB: commit
    Mem-->>UI: 201 ProjectOut
```

文字說明：失敗會 rollback，不會留下沒有管理者的專案。這條路徑不要求 K3.edit。同一使用者下名稱重複時，既有衝突處理回 409。沒有後續的改名請求可打。

### 大腦入口只顯示有權限的兩張卡

```mermaid
sequenceDiagram
    participant UI as EntryEmptyState
    participant Auth as AuthContext
    participant WS as brain gateway
    UI->>Auth: canArch view 或 A3 view
    UI->>Auth: can C1 view
    Auth-->>UI: 由 /me 的 permissions 決定卡片
    Note over UI: 點卡片只填入範例句，不送出
    UI->>WS: 使用者自行送出句子
    WS->>WS: 無 K1 則關閉 4403
    WS->>WS: 路由到三個能力之一或反問
```

文字說明：卡片不是伺服器推送的功能清單。`ConversationView` 不依 story 渲染功能按鈕。側欄才是依 view 旗標顯示功能入口的地方，而且它列出的是路由，不是對話內按鈕。

### 架構圖分享

```mermaid
sequenceDiagram
    participant UI as ShareModal
    participant API as collab_router
    participant DB as PostgreSQL
    UI->>API: GET /api/collab/users
    UI->>API: GET /api/collab/diagrams/{id}
    UI->>API: POST /api/collab/diagrams/{id}/share
    API->>API: require A1 edit
    API->>API: diagram.user_id 必須是呼叫者
    API->>DB: 取代 diagram_shares
```

文字說明：這條流程分享的是一張架構圖，不是專案。非擁有者得到 403「Only the owner can share this diagram」。專案頁的「共享專案」不呼叫這個端點。
