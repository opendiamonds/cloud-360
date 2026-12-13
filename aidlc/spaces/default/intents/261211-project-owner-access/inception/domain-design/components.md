# 元件

```yaml
components:
  - name: ProjectAccess
    summary: 決定誰看得到哪個專案、誰能分享、誰能刪除，並擁有分享紀錄。
    behaviour: >
      非平台管理員看得到自己建立的專案，以及分享給自己的專案。只能檢視的角色不能建立、不能編輯、不能刪除，其他功能只能作用在被分享的專案。可編輯角色可以建立，並可編輯自己建立的與被分享的專案；只有建立者本人可以刪除。平台管理員看得到全部專案，不能建立、不能編輯、可以刪除；同一帳號若同時有可編輯角色，仍然不能建立或編輯。分享不改變對方角色。同一專案對同一人只有一筆分享。不能分享給自己或不存在的帳號。沒有編輯權的人，包含平台管理員，不能分享或收回。收回後，對方若不是建立者、也不是平台管理員，下一筆請求起不再看得到。平台管理員的「我的專案」是全部專案並標出建立者；「共享專案」是分享給他且非他建立的專案。一個專案同時符合兩者時，沿用需求尚未寫死的重疊，這個元件不另選一邊。每次讀寫用專案識別檢查。分享、收回，以及拒絕平台管理員的建立或編輯，留下稽核紀錄。
    responsibilities:
      - 可見專案集合
      - 分享與收回
      - 刪除是否允許
      - 兩個清單的分類查詢
    depends_on:
      - component: Authorization
        interaction: 讀取角色對建立、編輯、檢視的旗標
        style: sync
    dependents:
      - component: ProjectHierarchy
        interaction: 在建立、編輯、刪除前詢問是否允許
      - component: Membership
        interaction: 在管理成員前確認專案對呼叫者可見
      - component: BrainConversation
        interaction: 需要專案的功能先確認有沒有可見專案
    external_dependencies:
      - name: PostgreSQL
        kind: database
        purpose: 保存分享紀錄與稽核事件
    entities:
      - name: ProjectShare
        identifier: share_id
        attributes: [project_id, recipient_user_id, shared_by_user_id]
        references:
          - entity: Project
            owned_by: ProjectHierarchy
            relationship: 一筆分享指向一個專案

  - name: ProjectHierarchy
    summary: 擁有專案與系統的生命週期，並在獲准後執行建立與刪除。
    behaviour: >
      建立專案時把呼叫者寫成建立者。連續兩次建立只產生一個專案。刪除前先問 ProjectAccess。獲准後，同一筆操作解除架構圖掛載、刪除系統、請 Membership 移除成員、請 ProjectAccess 移除分享，再刪除專案。架構圖本體不刪。任一步失敗則全部保留。沒有系統的專案仍可刪。再次刪除已不存在的專案時回應已不存在。確認畫面列出專案名稱與會一併刪除的系統、成員與分享。建立與刪除留下稽核紀錄。
    responsibilities:
      - 建立專案
      - 刪除專案與其系統
      - 刪除時的全部完成或全部不刪
    depends_on:
      - component: ProjectAccess
        interaction: 詢問能否建立、編輯、刪除，並在刪除時清掉分享
        style: sync
      - component: Membership
        interaction: 刪除專案時移除成員
        style: sync
      - component: ArchitectureDiagrams
        interaction: 刪除專案時解除系統上的架構圖掛載
        style: sync
    dependents: []
    external_dependencies:
      - name: PostgreSQL
        kind: database
        purpose: 保存專案與系統
    entities:
      - name: Project
        identifier: project_id
        attributes: [name, owner_user_id]
      - name: System
        identifier: system_id
        attributes: [name, project_id]
        references:
          - entity: Project
            owned_by: ProjectHierarchy
            relationship: 每個系統屬於一個專案

  - name: Membership
    summary: 擁有專案內的邀請與專案內角色，不再決定誰看得到專案。
    behaviour: >
      邀請、移出與專案內角色仍由這個元件負責。看得到專案與否改問 ProjectAccess。刪除專案時，依 ProjectHierarchy 的請求移除該專案的成員列。
    responsibilities:
      - 專案內成員與專案內角色
    depends_on:
      - component: ProjectAccess
        interaction: 管理成員前確認呼叫者看得到該專案
        style: sync
    dependents:
      - component: ProjectHierarchy
        interaction: 刪除專案時要求移除成員
    external_dependencies:
      - name: PostgreSQL
        kind: database
        purpose: 保存專案成員
    entities:
      - name: ProjectMember
        identifier: membership_id
        attributes: [project_id, user_id, project_role]
        references:
          - entity: Project
            owned_by: ProjectHierarchy
            relationship: 一筆成員屬於一個專案

  - name: Authorization
    summary: 擁有全域角色對各功能的檢視、編輯、審查旗標。
    behaviour: >
      回答某個角色能不能檢視或編輯某個功能。不決定某個專案看不看得到。平台管理員的「不能建立、不能編輯、可以刪除」由 ProjectAccess 使用這些旗標，再加上平台管理員這條例外。
    responsibilities:
      - 角色與功能旗標
    depends_on: []
    dependents:
      - component: ProjectAccess
        interaction: 讀取建立、編輯、檢視旗標
      - component: BrainConversation
        interaction: 讀取側欄看得到的功能
    external_dependencies:
      - name: PostgreSQL
        kind: database
        purpose: 保存角色權限
    entities:
      - name: RolePermission
        identifier: role_permission_id
        attributes: [role_name, story_id, can_view, can_edit, can_review]

  - name: BrainConversation
    summary: 在對話中顯示目前使用者側欄看得到的功能按鈕。
    behaviour: >
      一個看得到的側欄功能一顆按鈕，不重複，也不顯示沒有檢視權的功能。對話內容不能新增按鈕或提高權限。需要專案的按鈕，若 ProjectAccess 沒有可見專案，就告知目前沒有可使用的專案，且不開啟他人專案。按鈕、分享、收回與刪除確認可以用鍵盤操作，拒絕時有文字說明。
    responsibilities:
      - 對話中的功能按鈕
    depends_on:
      - component: Authorization
        interaction: 取得側欄目前看得到的功能
        style: sync
      - component: ProjectAccess
        interaction: 需要專案時確認有沒有可見專案
        style: sync
    dependents: []
    external_dependencies: []
    entities: []

  - name: ArchitectureDiagrams
    summary: 擁有架構圖。刪除專案時只解除掛載，不刪除圖。
    behaviour: >
      架構圖留在原擁有者。專案刪除時依 ProjectHierarchy 的請求，把掛在即將刪除的系統上的圖解除掛載。
    responsibilities:
      - 架構圖本體與系統掛載
    depends_on: []
    dependents:
      - component: ProjectHierarchy
        interaction: 刪除專案時要求解除掛載
    external_dependencies:
      - name: PostgreSQL
        kind: database
        purpose: 保存架構圖與掛載
    entities:
      - name: UserDiagram
        identifier: diagram_id
        attributes: [owner_user_id, system_id]
        references:
          - entity: System
            owned_by: ProjectHierarchy
            relationship: 架構圖可以掛在一個系統上，解除後不再指向該系統
```

## 元件圖

```mermaid
flowchart LR
  ProjectAccess --> Authorization
  BrainConversation --> Authorization
  ProjectHierarchy --> ProjectAccess
  Membership --> ProjectAccess
  BrainConversation --> ProjectAccess
  ProjectHierarchy --> Membership
  ProjectHierarchy --> ArchitectureDiagrams
```

文字說明：箭頭是「誰呼叫誰」。ProjectAccess 與 BrainConversation 呼叫 Authorization 讀角色旗標。ProjectHierarchy、Membership、BrainConversation 呼叫 ProjectAccess 問可見範圍或是否允許。ProjectHierarchy 另外呼叫 Membership 移除成員，並呼叫 ArchitectureDiagrams 解除架構圖掛載。

## 元件摘要

| Component | Purpose | Depends On | Dependents | Entities Owned |
|---|---|---|---|---|
| ProjectAccess | 可見範圍、分享、刪除是否允許 | Authorization | ProjectHierarchy, Membership, BrainConversation | ProjectShare |
| ProjectHierarchy | 建立與刪除專案、系統 | ProjectAccess, Membership, ArchitectureDiagrams | 無 | Project, System |
| Membership | 專案內成員 | ProjectAccess | ProjectHierarchy | ProjectMember |
| Authorization | 角色功能旗標 | 無 | ProjectAccess, BrainConversation | RolePermission |
| BrainConversation | 對話功能按鈕 | Authorization, ProjectAccess | 無 | 無 |
| ArchitectureDiagrams | 架構圖與掛載 | 無 | ProjectHierarchy | UserDiagram |

## 實體歸屬

| Entity | Owning Component | Identifier | Attributes | References |
|---|---|---|---|---|
| ProjectShare | ProjectAccess | share_id | project_id, recipient_user_id, shared_by_user_id | Project |
| Project | ProjectHierarchy | project_id | name, owner_user_id | 無 |
| System | ProjectHierarchy | system_id | name, project_id | Project |
| ProjectMember | Membership | membership_id | project_id, user_id, project_role | Project |
| RolePermission | Authorization | role_permission_id | role_name, story_id, can_view, can_edit, can_review | 無 |
| UserDiagram | ArchitectureDiagrams | diagram_id | owner_user_id, system_id | System |

## 外部依賴

| Component | Dependency | Kind | Purpose |
|---|---|---|---|
| ProjectAccess | PostgreSQL | database | 分享紀錄與稽核事件 |
| ProjectHierarchy | PostgreSQL | database | 專案與系統 |
| Membership | PostgreSQL | database | 專案成員 |
| Authorization | PostgreSQL | database | 角色權限 |
| ArchitectureDiagrams | PostgreSQL | database | 架構圖與掛載 |

## 理由

| Component | 為什麼分開 |
|---|---|
| ProjectAccess | 可見範圍與刪除權的變更速度，和專案內邀請不同。平台管理員看全部不能做成成員列。 |
| ProjectHierarchy | 專案與系統的建立、刪除是同一筆全部完成或全部不刪的生命週期。 |
| Membership | 既有的邀請與專案內角色繼續留在這裡，避免和「看不看得到專案」混成一種成員。 |
| Authorization | 角色旗標是全域的，不屬於任何一個專案。 |
| BrainConversation | 按鈕集合來自側欄功能，不保存專案資料。 |
| ArchitectureDiagrams | 刪除專案時圖要留下，所以圖的生命週期不跟專案走。 |

清單畫面不是獨立元件。兩個清單的分類是 ProjectAccess 的查詢結果。
