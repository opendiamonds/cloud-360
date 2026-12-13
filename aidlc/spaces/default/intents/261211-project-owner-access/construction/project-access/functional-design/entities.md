# 實體

```yaml
entities:
  - name: Project
    description: 一個專案。建立者是建立它的帳號。
    attributes:
      - name: project_id
        logical_type: identifier
        required: true
        unique: true
      - name: name
        logical_type: text
        required: true
        unique: false
        constraints: [儲存原文字, 空白與引號與非英數都保留, 不把名稱當指令]
      - name: owner_user_id
        logical_type: identifier
        required: true
        unique: false
        description: 建立該專案的帳號
      - name: is_default
        logical_type: boolean
        required: true
        default: false
      - name: created_at
        logical_type: instant
        required: true
    constraints:
      - 同名專案仍是兩筆，以 project_id 區分
    relationships:
      - to: System
        cardinality: one-to-many
        direction: Project 擁有多個 System
      - to: ProjectShare
        cardinality: one-to-many
        direction: Project 有多筆分享
      - to: ProjectMember
        cardinality: one-to-many
        direction: Project 有多筆成員

  - name: System
    description: 專案底下的系統。
    attributes:
      - name: system_id
        logical_type: identifier
        required: true
        unique: true
      - name: name
        logical_type: text
        required: true
      - name: project_id
        logical_type: identifier
        required: true
        references: Project.project_id
    relationships:
      - to: Project
        cardinality: many-to-one
        direction: System 屬於一個 Project

  - name: ProjectShare
    description: 把一個專案分享給一個已存在的帳號。不改變對方角色。
    attributes:
      - name: share_id
        logical_type: identifier
        required: true
        unique: true
      - name: project_id
        logical_type: identifier
        required: true
        references: Project.project_id
      - name: recipient_user_id
        logical_type: identifier
        required: true
      - name: shared_by_user_id
        logical_type: identifier
        required: true
    constraints:
      - 同一 project_id 與 recipient_user_id 只有一筆
      - recipient_user_id 不得等於該專案的建立者本人被分享給自己
      - 紀錄不含密碼或雲端憑證

  - name: ProjectMember
    description: 專案內的邀請與專案內角色。不決定誰看得到專案。
    attributes:
      - name: membership_id
        logical_type: identifier
        required: true
        unique: true
      - name: project_id
        logical_type: identifier
        required: true
        references: Project.project_id
      - name: user_id
        logical_type: identifier
        required: true
      - name: project_role
        logical_type: text
        required: true
        allowed_values: [project_admin, member]
    constraints:
      - 建立專案時，同一筆操作寫入建立者的一筆 project_admin，供既有成員管理使用

  - name: RolePermission
    description: 全域角色對一個功能的檢視、編輯、審查。沒有獨立的建立欄位。
    attributes:
      - name: role_permission_id
        logical_type: identifier
        required: true
        unique: true
      - name: role_name
        logical_type: text
        required: true
      - name: story_id
        logical_type: text
        required: true
      - name: can_view
        logical_type: boolean
        required: true
      - name: can_edit
        logical_type: boolean
        required: true
      - name: can_review
        logical_type: boolean
        required: true
    constraints:
      - 建立專案沿用專案功能的 can_edit，沒有 can_create
      - 帳號含 Platform_Admin 時，建立與編輯仍不允許

  - name: UserDiagram
    description: 使用者的架構圖。刪除專案時留下圖，只清掉系統掛載。
    attributes:
      - name: diagram_id
        logical_type: identifier
        required: true
        unique: true
      - name: owner_user_id
        logical_type: identifier
        required: true
      - name: system_id
        logical_type: identifier
        required: false
        references: System.system_id
    constraints:
      - system_id 清空後圖仍屬於 owner_user_id

  - name: AuditEvent
    description: 建立、分享、收回、刪除，以及拒絕平台管理員建立或編輯的紀錄。
    attributes:
      - name: audit_event_id
        logical_type: identifier
        required: true
        unique: true
      - name: actor_user_id
        logical_type: identifier
        required: true
      - name: action
        logical_type: text
        required: true
        allowed_values: [project_created, share_created, share_revoked, project_deleted, admin_write_denied]
      - name: project_id
        logical_type: identifier
        required: true
      - name: target_user_id
        logical_type: identifier
        required: false
      - name: occurred_at
        logical_type: instant
        required: true
    constraints:
      - 不含密碼或雲端憑證
      - 分享與收回要有 target_user_id
      - 刪除他人專案時 target_user_id 是建立者
```

七個實體。Project 是專案本體。System、ProjectShare、ProjectMember 都指向它。UserDiagram 可指向 System，解除後不再指向。RolePermission 是全域旗標。AuditEvent 記錄指定的寫入與拒絕。可見範圍不看 ProjectMember。
