# 架構

## Architecture Analysis

### System Overview

執行中的系統是一個 FastAPI 行程加一個 React 單頁。HTTP 用 JWT Bearer；大腦另有一條 WebSocket。PostgreSQL（pgvector）存使用者、權限、架構圖、專案、成員、分享、估價、記憶與需求欄位。Redis 給大腦 session。部署 compose 另有 Ollama、MCP bridge 與 Cloudflare tunnel。本機開發可用根目錄 `docker-compose.yml` 只起 PostgreSQL 與 Adminer。

`main.py` 啟動時建立大腦閘道並注入 `MembershipFacade`，然後 `init_db`、補專案成員、掛上各 router。`user_router` 掛在 `/api/auth`。

### Architectural Style

模組化單體。HTTP 與 WebSocket 都進同一個 FastAPI app。MCP bridge 是第二個 Python 行程，backend 不 import 它。沒有把架構、成本、IaC 切成獨立服務。

### Component Relationships

```mermaid
flowchart TB
    subgraph web [Web]
        Login[LoginPage]
        AuthCtx[AuthContext]
        Router[App routes]
        Sidebar[Sidebar]
        BrainUI[Brain UI]
    end
    subgraph api [FastAPI]
        UserR[user_router]
        AuthS[auth JWT]
        Rbac[rbac]
        Hierarchy[hierarchy facade]
        Access[project_access]
        Members[membership facade]
        BrainGw[brain gateway]
    end
    subgraph data [Data]
        Pg[(PostgreSQL)]
        Redis[(Redis)]
    end
    Login -->|POST login or register| UserR
    AuthCtx -->|GET /api/auth/me| UserR
    UserR --> AuthS
    UserR --> Rbac
    Router --> AuthCtx
    Sidebar --> AuthCtx
    BrainUI -->|WS bearer jwt| BrainGw
    BrainGw --> Redis
    Hierarchy --> Access
    Members --> Access
    Access --> Pg
    UserR --> Pg
    AuthS --> Pg
```

文字說明：未登入只能開 `/login` 與 `/403`。登入或註冊成功後 `AuthContext` 把 token 寫入 sessionStorage 並打 `/api/auth/me`。pending 帳號被 `ProtectedRoute` 趕到 `/waiting-approval`。其餘頁再經 `CapabilityRoute` 看 story 權限。大腦 WS 用子協定帶同一顆 JWT。

### Data Flow

1. 瀏覽器 `POST /api/auth/login` 或 `register`，body 為 username／password（註冊多 `requested_role`）。
2. 後端以 username 找 `users`，bcrypt 驗證後簽 JWT，`sub` 為 username。
3. 前端存 token，後續 HTTP 加 `Authorization: Bearer`。
4. `get_user_from_token` 解 JWT、用 username 載入 User、檢查 `is_active`，並節流更新 `last_activity_at`。
5. 業務 API 再經 `require_story_action` 或 facade 內授權。

專案清單、大腦、成本、IaC 都假設呼叫者已持有這顆 JWT。沒有 MFA 中間狀態，也沒有「已驗證密碼但尚未完成第二因子」的 token。

### Key Design Decisions

- 登入識別字是 username，不是 email。
- 單因子密碼＋JWT；註冊成功立即發 token，再靠 pending 擋住業務功能。
- 全域角色與專案內角色分兩層。
- 大腦單一行程記憶體連線；不得多 worker。
- OpenAPI 與 WS 契約各有漂移閘門；WebSocket 不進 openapi.json。
- `schema_rbac.sql` 只在空 volume 初始化；既有庫靠 `database.py` 的 `_ensure_*` 與遷移腳本。

### Improvement Opportunities

- 若改信箱註冊，需決定 username 是否保留、JWT `sub` 是否改綁穩定 id。
- MFA 需要登入狀態機：密碼通過後尚未發完整 session。
- `schema_rbac.sql` 的 users DDL 與 ORM 欄位（authorization_status）不一致，新欄位必須同時寫 SQL 與啟動補丁。
- 寄信會是新的外部依賴，目前三套環境設定都沒有郵件變數。
- collab WS 仍用 query token，與大腦 WS 不一致。

## Interaction Diagrams

### 現行登入（單因子）

```mermaid
sequenceDiagram
    participant U as User
    participant P as LoginPage
    participant A as AuthContext
    participant API as user_router
    participant DB as PostgreSQL
    U->>P: 輸入帳號與密碼
    P->>API: POST /api/auth/login
    API->>DB: 以 username 查 User
    API->>API: bcrypt 驗證密碼
    API-->>P: access_token 與 authorization_status
    P->>A: login(username, token, role)
    A->>A: sessionStorage 寫入 token
    A->>API: GET /api/auth/me
    API-->>A: permissions 與 pending_request
    alt pending
        P->>P: 導向 /waiting-approval
    else approved
        P->>P: 導向 /
    end
```

文字說明：登入頁把帳號密碼 POST 到 `/api/auth/login`。後端只用 username 找使用者並驗證 bcrypt。成功立刻回 JWT。前端存 token、打 `/me`，pending 去等待頁，否則去 `/`。這條路徑沒有寄信、沒有 OTP、沒有第二因子挑戰。

### 現行註冊與待核准

```mermaid
sequenceDiagram
    participant U as User
    participant P as LoginPage
    participant API as user_router
    participant DB as PostgreSQL
    participant W as WaitingApprovalPage
    participant Adm as Admin
    U->>P: 切到註冊並選角色
    P->>API: GET /api/auth/roles/catalog
    P->>API: POST /api/auth/register
    API->>DB: 插入 User pending 與授權申請
    API-->>P: access_token status pending
    P->>W: 導向等待頁
    W->>API: PATCH /api/auth/me/authorization-request
    Adm->>API: POST authorization-requests id approve
    API->>DB: 寫入 role 並將 status 改 approved
```

文字說明：註冊與登入共用 LoginPage。註冊先拉公開角色目錄，送出後立刻拿到 token，但角色仍空。等待頁可改申請角色。管理員在授權申請頁核准後，使用者下次 `/me` 才有業務權限。拒絕會刪帳號。

### 已登入請求與大腦握手

```mermaid
sequenceDiagram
    participant SPA as React SPA
    participant HTTP as FastAPI HTTP
    participant WS as brain gateway
    participant DB as PostgreSQL
    SPA->>HTTP: GET /api/auth/me Bearer jwt
    HTTP->>DB: username 等於 JWT sub
    HTTP-->>SPA: 使用者與 permissions
    SPA->>WS: 子協定 cloud360.brain.v1 與 bearer.jwt
    WS->>DB: 同一套 get_user_from_token
    alt 無 K1
        WS-->>SPA: 關閉碼 4403
    else 有 K1
        WS-->>SPA: ready
    end
```

文字說明：業務 HTTP 與大腦 WS 都認同一顆 JWT。WS 不讀 query string。沒有第二因子綁在 token 上：只要密碼登入成功拿到的 JWT 就能打 `/me` 與升級大腦連線。
