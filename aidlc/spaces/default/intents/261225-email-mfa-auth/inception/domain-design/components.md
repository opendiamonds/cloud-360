# 元件

上游：`requirements.md`、`stories.md`、`architecture.md`、`component-inventory.md`、`team-practices.md`。
作答：領域設計 Q1–Q6 與 F1 皆為 A。Classic 範圍沒有 wireframes／user-flow，畫面結構依 `stories.md` 與已核准的精煉畫面，不另造上游不存在的產物。

本站只定邏輯積木。Supabase Auth、Google、PostgreSQL、Redis 都是元件的外部依賴，不是元件。部署切法留給 Units Generation。

```yaml
components:
  - name: IdentityAndSession
    summary: 擁有本系統使用者、登入狀態機、第二因子挑戰與恢復碼；對瀏覽器是唯一的身分入口。
    behaviour: >
      新註冊同時收尚未被使用的信箱、自訂 username、密碼與申請角色。信箱比對前正規化（去首尾空白並轉小寫），同一正規化信箱不得對應兩個帳號。密碼註冊路徑必須先完成信箱驗證，才建立 authorization_status 為 pending 的帳號；驗證完成前不發出完整登入狀態。Google 登入不要求本系統密碼；Google 提供的信箱視為已驗證。Google 新帳號必須補上符合規則的 username，仍為 pending。Google 新帳號的申請角色在故事與畫面上仍是已接受的缺口，這個元件先沿用現行申請角色紀錄，不在本站補產品選擇。既有尚無已驗證信箱的帳號，第一次仍可用 username 加密碼登入，密碼由本系統用現行雜湊核對；登入成功後強制綁定信箱、驗證信箱並完成第二因子綁定。帳號完成信箱綁定後，登入不再接受該帳號的 username。綁定完成或新註冊之後，密碼改由 Supabase 核對，本系統不再用舊雜湊當登入依據。信箱加密碼與 Google 通過第一因子後，後端建立短效挑戰狀態；完成第二因子前不發完整 JWT。第二因子為驗證器 App 的六位數 TOTP，由 Supabase 核對；錯誤或過期可在同一挑戰內重試。綁定完成時產生一組一次性恢復碼，只在該次展示；本系統雜湊保存並在登入挑戰核對，用過的碼立即失效。恢復碼通過後仍須換到完整登入狀態。挑戰逾時須重新開始登入。停用帳號即使兩因子都正確仍不得進入產品。外部身分對不到唯一的本系統使用者時拒絕進入，不開匿名業務工作階段。bootstrap admin 在任何環境可維持單因子且不必綁定信箱；demo persona 僅在現行不安全預設開關允許的本機環境可維持單因子；staging 上非 admin 帳號不得豁免。忘記密碼只接受已綁定且已驗證的信箱；對外回應不揭露信箱是否已註冊。重設只換密碼，不解除第二因子。未綁定信箱的既有帳號不得走信箱重設。業務 HTTP、大腦 WebSocket 與 collab WebSocket 只接受完整登入 JWT，sub 仍為 username。未完成第二因子的挑戰狀態不得用來呼叫業務功能。登入後探測仍回傳 username、role、authorization_status、permissions；可另回傳信箱，但不得拿掉 username。瀏覽器不直連 Supabase，也不持有可管理使用者的 Supabase 金鑰。註冊、驗證信、登入、Google、第二因子、重設與舊帳號綁定一律經本元件轉送。CI 與單元測試 stub 寄信埠；staging 與本機真實寄信的驗證走手動與 TCMS。
    responsibilities:
      - 本系統使用者與信箱、外部身分對應
      - 註冊、驗證、登入、Google、重設密碼
      - 第一因子通過後的短效挑戰狀態
      - 第二因子綁定與挑戰
      - 恢復碼產生、保存與核對
      - 舊帳號強制綁定
      - 完整登入 JWT 的簽發與還原
      - 本機單因子豁免範圍
    depends_on:
      - component: Authorization
        interaction: 完整登入後讀取角色與功能權限，供登入後探測回傳
        style: sync
    dependents:
      - component: LoginSurface
        interaction: 把註冊、登入、Google、挑戰、綁定、重設與登入後探測交給身分元件
      - component: Authorization
        interaction: 還原完整登入後的使用者，再套用角色權限
      - component: CollaborationDirectory
        interaction: 分享、成員與管理畫面用 username 找人時，讀取本系統使用者
      - component: BrainAndCollabAccess
        interaction: 升級大腦或協作連線前，用完整登入 JWT 還原使用者
    external_dependencies:
      - name: PostgreSQL
        kind: database
        purpose: 保存使用者、挑戰狀態、恢復碼雜湊、授權申請與稽核事件
      - name: Supabase Auth
        kind: third-party-api
        purpose: 承擔註冊身分、信箱驗證、Google 登入、綁定後的密碼、密碼重設、TOTP 與流程郵件
      - name: Google OAuth
        kind: third-party-api
        purpose: 作為 Supabase 的 Google 登入身分來源；瀏覽器只與本系統及導向後的 Google 畫面互動
    entities:
      - name: User
        identifier: user_id
        attributes: [username, email, supabase_user_id, password_hash, role, is_active, authorization_status, email_verified, mfa_enabled]
      - name: AuthChallenge
        identifier: challenge_id
        attributes: [user_id, purpose, expires_at, first_factor]
        references:
          - entity: User
            owned_by: IdentityAndSession
            relationship: 一次挑戰屬於一個已通過第一因子的本系統使用者
      - name: RecoveryCode
        identifier: recovery_code_id
        attributes: [user_id, code_hash, used_at]
        references:
          - entity: User
            owned_by: IdentityAndSession
            relationship: 一枚恢復碼屬於一個已綁定第二因子的本系統使用者
      - name: RoleAuthorizationRequest
        identifier: request_id
        attributes: [user_id, requested_role]
        references:
          - entity: User
            owned_by: IdentityAndSession
            relationship: 一筆授權申請屬於一個本系統使用者

  - name: Authorization
    summary: 擁有全域角色對各功能的權限旗標，並在完整登入後回答能不能做。
    behaviour: >
      只在身分元件還原出完整登入使用者之後才被詢問。pending 帳號角色可為空，業務權限不成立。停用帳號在身分元件已被拒絕，本元件不另開登入路。不負責第二因子是否完成。
    responsibilities:
      - 角色與功能旗標
      - 業務請求的權限判定
    depends_on:
      - component: IdentityAndSession
        interaction: 業務請求先還原完整登入使用者
        style: sync
    dependents:
      - component: IdentityAndSession
        interaction: 登入後探測組出 permissions
      - component: BrainAndCollabAccess
        interaction: 連線就緒前確認呼叫者有對應功能權限
    external_dependencies:
      - name: PostgreSQL
        kind: database
        purpose: 保存角色權限
    entities:
      - name: RolePermission
        identifier: role_permission_id
        attributes: [role_name, story_id, can_view, can_edit, can_review]

  - name: LoginSurface
    summary: 登入卡上的註冊、兩條登入路、第二因子、舊帳號綁定、忘記密碼與等待核准入口。
    behaviour: >
      登入頁同時提供 Google 與信箱加密碼。既有帳號在完成綁定前仍看得到 username 登入欄。註冊同時收集 username、信箱、密碼與申請角色。第一因子通過後，同一張卡進入第二因子步驟或舊帳號三步綁定。恢復碼只展示一次，使用者須確認已保存。忘記密碼與驗證信落點留在同一張卡。完整登入後若為 pending，進入等待核准頁。側欄與業務畫面不在這個元件顯示信箱當人名。不直連 Supabase。
    responsibilities:
      - 登入卡上的身分步驟
      - 把瀏覽器操作轉給身分元件
      - pending 帳號的等待核准入口
    depends_on:
      - component: IdentityAndSession
        interaction: 註冊、登入、挑戰、綁定、重設與登入後探測
        style: sync
    dependents: []
    external_dependencies: []
    entities: []

  - name: CollaborationDirectory
    summary: 分享、成員清單、管理頁與側欄繼續用 username 指人與顯示名稱。
    behaviour: >
      登入識別字改成信箱之後，邀請、分享與管理畫面仍以 username 搜尋或指定對象。成員列顯示名仍取 users.username。不提供以信箱搜尋或指定對象。讀取使用者時經身分元件，不自己核對密碼或第二因子。
    responsibilities:
      - 以 username 列出與指定協作對象
      - 成員顯示名
    depends_on:
      - component: IdentityAndSession
        interaction: 用 username 對應本系統使用者
        style: sync
    dependents: []
    external_dependencies:
      - name: PostgreSQL
        kind: database
        purpose: 保存成員列與分享紀錄
    entities:
      - name: ProjectMember
        identifier: membership_id
        attributes: [project_id, user_id, project_role]
        references:
          - entity: User
            owned_by: IdentityAndSession
            relationship: 一筆成員列指向一個本系統使用者

  - name: BrainAndCollabAccess
    summary: 大腦與協作連線只接受完整登入 JWT，再套用既有功能權限。
    behaviour: >
      升級連線前向身分元件還原使用者。只通過第一因子、挑戰狀態、或對不到本系統使用者的連線一律拒絕。完整登入後仍走現行大腦與協作授權。不簽發登入憑證，也不核對 TOTP 或恢復碼。
    responsibilities:
      - 大腦與協作連線的登入門檻
    depends_on:
      - component: IdentityAndSession
        interaction: 用完整登入 JWT 還原使用者
        style: sync
      - component: Authorization
        interaction: 連線後確認功能權限
        style: sync
    dependents: []
    external_dependencies:
      - name: Redis
        kind: cache
        purpose: 大腦工作階段，沿用現行
    entities: []
```

## 元件圖

```mermaid
flowchart LR
  LoginSurface --> IdentityAndSession
  IdentityAndSession --> Authorization
  Authorization --> IdentityAndSession
  CollaborationDirectory --> IdentityAndSession
  BrainAndCollabAccess --> IdentityAndSession
  BrainAndCollabAccess --> Authorization
```

文字說明：箭頭是「誰呼叫誰」。LoginSurface、CollaborationDirectory、BrainAndCollabAccess 呼叫 IdentityAndSession。IdentityAndSession 與 Authorization 互相呼叫：登入後探測要權限清單，業務請求要先還原使用者。BrainAndCollabAccess 另外呼叫 Authorization。這是現行模組化單體裡 `user_router`、`rbac` 與大腦閘道的既有互依，本站不拆成新行程。

## 元件摘要

| Component | Purpose | Depends On | Dependents | Entities Owned |
|---|---|---|---|---|
| IdentityAndSession | 使用者、登入狀態機、挑戰、恢復碼、完整 JWT | Authorization | LoginSurface, Authorization, CollaborationDirectory, BrainAndCollabAccess | User, AuthChallenge, RecoveryCode, RoleAuthorizationRequest |
| Authorization | 角色功能權限 | IdentityAndSession | IdentityAndSession, BrainAndCollabAccess | RolePermission |
| LoginSurface | 登入卡與等待核准入口 | IdentityAndSession | 無 | 無 |
| CollaborationDirectory | 以 username 指人與顯示 | IdentityAndSession | 無 | ProjectMember |
| BrainAndCollabAccess | 大腦與協作連線的登入門檻 | IdentityAndSession, Authorization | 無 | 無 |

## 實體歸屬

| Entity | Owning Component | Identifier | Attributes | References |
|---|---|---|---|---|
| User | IdentityAndSession | user_id | username, email, supabase_user_id, password_hash, role, is_active, authorization_status, email_verified, mfa_enabled | 無 |
| AuthChallenge | IdentityAndSession | challenge_id | user_id, purpose, expires_at, first_factor | User |
| RecoveryCode | IdentityAndSession | recovery_code_id | user_id, code_hash, used_at | User |
| RoleAuthorizationRequest | IdentityAndSession | request_id | user_id, requested_role | User |
| RolePermission | Authorization | role_permission_id | role_name, story_id, can_view, can_edit, can_review | 無 |
| ProjectMember | CollaborationDirectory | membership_id | project_id, user_id, project_role | User |

## 外部依賴

| Component | Dependency | Kind | Purpose |
|---|---|---|---|
| IdentityAndSession | PostgreSQL | database | 使用者、挑戰、恢復碼、授權申請、稽核 |
| IdentityAndSession | Supabase Auth | third-party-api | 註冊身分、驗證、Google、綁定後密碼、重設、TOTP、郵件 |
| IdentityAndSession | Google OAuth | third-party-api | Google 登入的身分來源 |
| Authorization | PostgreSQL | database | 角色權限 |
| CollaborationDirectory | PostgreSQL | database | 成員與分享 |
| BrainAndCollabAccess | Redis | cache | 大腦工作階段 |

挑戰狀態放 PostgreSQL，不放 Redis，因為 `tests_redis` 維持不在 CI（`team-practices.md`）。

## 理由

| Component | 為什麼分開 |
|---|---|
| IdentityAndSession | Q1＝A：登入、使用者、Supabase 轉接、第二因子與恢復碼同一塊，避免挑戰狀態與使用者列分屬兩個擁有者。 |
| Authorization | 角色旗標是全域的，變更速度與登入狀態機不同；完整登入後才詢問。 |
| LoginSurface | 畫面步驟與後端狀態機分開；畫面不持有 Supabase 金鑰。 |
| CollaborationDirectory | 對外仍用 username 指人，變更點與登入識別字不同。 |
| BrainAndCollabAccess | 連線升級是另一個入口，必須與 HTTP 一樣拒絕未完成第二因子的狀態。 |

### 元件切法

- Option A — 維持一塊身分與工作階段：與現行 `user_router`＋JWT 同邊界，挑戰與恢復碼跟使用者列同一擁有者。可逆：之後仍可再拆 Supabase 轉接。
- Option B — 拆成使用者與 RBAC、以及 Supabase 登入第二因子兩塊：邊界較清楚，但挑戰狀態與使用者對應會跨兩個擁有者。
- 選擇：Option A（Q1＝A）。Option B 與 Option C（再拆恢復碼與舊帳號綁定）列在決策紀錄的否決項。

`IdentityAndSession` 與 `Authorization` 的互依是刻意保留的現行關係，不是新的循環業務流程：權限判定需要已還原的使用者，登入後探測需要權限清單。
