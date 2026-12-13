# 架構

## Architecture Analysis

### System Overview

執行中的系統是一個 FastAPI 行程加一個 React 單頁，中間用 JWT 與一條大腦 WebSocket。PostgreSQL 存使用者、權限矩陣、架構圖、專案階層、成員、`project_shares`、估價、記憶與需求欄位。Redis 給 session。部署 compose 另有 Ollama、MCP bridge 與 Cloudflare tunnel。

`main.py` 在啟動時建立大腦閘道，注入 `MembershipFacade` 當可見性閉包工廠，然後 `init_db`、補專案成員、掛上各 router。`MembershipFacade.project_visibility` 實際讀 `project_access.visible_id_set`（owner＋share）。

### Architectural Style

模組化單體。HTTP 與 WebSocket 都進同一個 FastAPI app。MCP bridge 是第二個 Python 行程。沒有以雲函式切開的架構、成本、IaC。

### Component Relationships

```mermaid
flowchart TB
    subgraph web [Web]
        Router[App routes]
        AuthCtx[AuthContext]
        BrainUI[Brain UI]
        Sidebar[Sidebar]
    end
    subgraph api [FastAPI]
        Rbac[rbac.user_can]
        Hierarchy[hierarchy facade]
        Access[project_access]
        Members[membership facade]
        BrainGw[brain gateway]
        Intent[intent_routing]
    end
    subgraph data [Data]
        Pg[(PostgreSQL)]
        Redis[(Redis)]
    end
    Router --> AuthCtx
    Sidebar --> AuthCtx
    AuthCtx -->|GET /api/auth/me| Rbac
    BrainUI --> BrainGw
    BrainGw --> Intent
    BrainGw --> Hierarchy
    BrainGw -->|injected visibility| Members
    Members --> Access
    Hierarchy --> Access
    Hierarchy --> Pg
    Access --> Pg
    BrainGw --> Redis
```

文字說明：側欄與入口空狀態都讀 `AuthContext` 的 permissions，但空狀態目前對齊 agent 卡而非側欄頂層組。專案清單分「我的」與「共享」；大腦可用清單合併兩者。閘道路由只認三個 capability。

### Data Flow

登入後 bearer 在 `sessionStorage`。`/api/auth/me` 回 permissions 地圖。

專案：`list_visible_projects` → `my_project_ids`；`list_shared_projects` → `shared_project_ids`。系統列表經 `can_see_project` 後 `list_systems_unscoped`。大腦 catalog 的 `HierarchyFacade.list_systems` 仍先 `assert_project_owned_by`——共享專案會在此斷開。

大腦：句子 → Decisions／predicate → 三能力或 clarify；作業對象經 `set_work_target`。前端 ObjectPicker 對非擁有者列顯示不可選。

### Key Design Decisions

- 全域角色與專案內角色分兩層。
- 專案可見／可用的現行定義在 `project_access`（owner＋`project_shares`）；成員 UNION 仍留在 `membership_service` 供成員管理語意。
- 大腦可路由能力封閉為三個；IaC 等側欄能力不在集合內。
- 大腦單一行程記憶體連線；不得多 worker。

### Improvement Opportunities（與 261213 對齊）

- 入口空狀態改為側欄可存取頂層功能組（排除專案管理、使用者管理）。
- 選頂層功能後再問其下 agent／服務；需上傳者回功能頁連結而非交辦。
- ObjectPicker 與 catalog／`resolve_work_target` 允許共享專案及其產物作為作業對象。

## Interaction Diagrams

### 入口空狀態與側欄權限（現況）

```mermaid
sequenceDiagram
    participant UI as EntryEmptyState
    participant Side as Sidebar
    participant Auth as AuthContext
    UI->>Auth: can / canArch 過濾 AGENT_PROMPTS
    Side->>Auth: 同套旗標顯示架構／成本／IaC 組
    Note over UI,Side: 粒度不同：agent 卡 vs 頂層功能組
```

### 對象選單載入可用專案（現況）

```mermaid
sequenceDiagram
    participant Picker as ObjectPicker
    participant API as projectsApi
    participant H as hierarchy HTTP
    Picker->>API: listUsableProjects
    API->>H: GET /projects 與 /projects/shared
    H-->>Picker: 合併去重
    Note over Picker: isOwnedByMe 為 false 則不可選
```

文字說明：資料層已含共享；UI 與大腦 catalog 的擁有者斷言仍擋作業對象。
