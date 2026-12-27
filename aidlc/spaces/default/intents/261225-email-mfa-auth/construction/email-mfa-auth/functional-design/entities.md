# 實體

單元 `email-mfa-auth`。形狀以本檔 YAML 為準。流程與狀態以 `functional-spec.md` 為準。判斷以 `rules.md` 為準。

## 來源

本檔依 `unit-of-work`、`requirements`、`components` 與 `contract-summary` 寫出。故事對應見 `unit-of-work-story-map`。

## 實體模型


```yaml
entities:
  - name: User
    description: 本系統使用者。授權、專案歸屬與顯示名都以這筆為主體。
    attributes:
      - name: user_id
        logical_type: identifier
        required: true
        unique: true
      - name: username
        logical_type: text
        required: true
        unique: true
        min: 3
        max: 20
        constraints: [只允許英文數字底線, 存庫前轉小寫]
      - name: email
        logical_type: text
        required: false
        unique: true
        constraints: [比對前去除首尾空白並轉小寫, 不做點號或加號別名合併, 未綁定舊帳號可為空]
      - name: supabase_user_id
        logical_type: text
        required: false
        unique: true
        constraints: [當作不透明字串, 前導零與大小寫原樣保存, 未綁定舊帳號可為空]
      - name: password_hash
        logical_type: secret
        required: false
        constraints: [只給尚未完成信箱綁定的舊帳號核對密碼, 綁定完成或新註冊後不再當登入依據, 永不回傳或入日誌]
      - name: role
        logical_type: text
        required: false
      - name: is_active
        logical_type: boolean
        required: true
        default: true
      - name: authorization_status
        logical_type: text
        required: true
        allowed_values: [pending, approved, rejected]
      - name: email_verified
        logical_type: boolean
        required: true
        default: false
      - name: mfa_enabled
        logical_type: boolean
        required: true
        default: false
    constraints:
      - 同一正規化信箱不得對應兩個帳號
      - 一個本系統使用者最多對一個外部身分
      - 密碼、第二因子種子與恢復碼原文不得出現在這筆可讀欄位
    relationships:
      - to: AuthChallenge
        cardinality: one-to-many
        direction: User 可有進行中的挑戰
      - to: RecoveryCode
        cardinality: one-to-many
        direction: 已啟用第二因子的 User 擁有一組恢復碼
      - to: RoleAuthorizationRequest
        cardinality: one-to-many
        direction: User 可有授權申請
      - to: ProjectMember
        cardinality: one-to-many
        direction: User 可出現在多筆成員列

  - name: PendingSignup
    description: 密碼註冊已送出、信箱尚未驗證的暫存。驗證完成前沒有本系統 User，也不能完整登入。
    attributes:
      - name: pending_signup_id
        logical_type: identifier
        required: true
        unique: true
      - name: username
        logical_type: text
        required: true
        unique: true
      - name: email
        logical_type: text
        required: true
        unique: true
      - name: requested_role
        logical_type: text
        required: true
      - name: supabase_user_id
        logical_type: text
        required: true
        unique: true
      - name: expires_at
        logical_type: instant
        required: true
    constraints:
      - 驗證完成後建立 User，authorization_status 為 pending，並刪除此暫存
      - 同一正規化信箱若已有 User 或未過期 PendingSignup，拒絕再註冊
      - 過期後不得再用來建立帳號

  - name: AuthChallenge
    description: 第一因子已通過、完整登入尚未成立的短效挑戰。
    attributes:
      - name: challenge_id
        logical_type: identifier
        required: true
        unique: true
      - name: user_id
        logical_type: identifier
        required: false
        references: User.user_id
      - name: pending_signup_id
        logical_type: identifier
        required: false
        references: PendingSignup.pending_signup_id
      - name: purpose
        logical_type: text
        required: true
        allowed_values: [mfa, enroll, bind_legacy, complete_username, confirm_recovery]
      - name: first_factor
        logical_type: text
        required: true
        allowed_values: [password, google, legacy_password]
      - name: expires_at
        logical_type: instant
        required: true
        constraints: [建立後 5 分鐘失效]
      - name: failed_attempts
        logical_type: integer
        required: true
        default: 0
        min: 0
        max: 5
    constraints:
      - 挑戰識別不得當成業務登入憑證
      - 逾時、用過、或同一帳號開出新挑戰後，舊挑戰作廢
      - 錯誤第二因子可在同一未逾時挑戰內重試，直到次數上限
    relationships:
      - to: User
        cardinality: many-to-one
        direction: 挑戰屬於一個已通過第一因子的本系統使用者；Google 新帳號在補 username 前可先指向暫存身分

  - name: RecoveryCode
    description: 綁定驗證器時產生的一次性恢復碼。本系統只保存雜湊。
    attributes:
      - name: recovery_code_id
        logical_type: identifier
        required: true
        unique: true
      - name: user_id
        logical_type: identifier
        required: true
        references: User.user_id
      - name: code_hash
        logical_type: secret
        required: true
      - name: used_at
        logical_type: instant
        required: false
    constraints:
      - 綁定成功當下產生 10 枚，只展示一次
      - 核對成功後該枚立即失效，不得再用
      - 原文不入庫、不入日誌
    relationships:
      - to: User
        cardinality: many-to-one
        direction: 一枚恢復碼屬於一個已綁定第二因子的本系統使用者

  - name: EmailLink
    description: 驗證信或重設信裡的一次性連結憑證。
    attributes:
      - name: email_link_id
        logical_type: identifier
        required: true
        unique: true
      - name: purpose
        logical_type: text
        required: true
        allowed_values: [verify_email, reset_password]
      - name: email
        logical_type: text
        required: true
      - name: token_hash
        logical_type: secret
        required: true
      - name: expires_at
        logical_type: instant
        required: true
      - name: consumed_at
        logical_type: instant
        required: false
    constraints:
      - 驗證信連結 24 小時內有效
      - 重設信連結 1 小時內有效
      - 用過或過期後拒絕
      - 原文不入日誌

  - name: AttemptWindow
    description: 登入失敗、第二因子錯誤與寄信次數的計數窗。
    attributes:
      - name: attempt_window_id
        logical_type: identifier
        required: true
        unique: true
      - name: kind
        logical_type: text
        required: true
        allowed_values: [login, mfa, mail]
      - name: subject_key
        logical_type: text
        required: true
        constraints: [登入用正規化識別字加來源, 第二因子用 challenge_id, 寄信用正規化信箱加用途]
      - name: count
        logical_type: integer
        required: true
        min: 0
      - name: window_started_at
        logical_type: instant
        required: true
    constraints:
      - 登入失敗同一窗 15 分鐘內最多 5 次
      - 同一挑戰第二因子錯誤最多 5 次
      - 同一正規化信箱同一用途 1 小時內最多寄 3 封

  - name: RoleAuthorizationRequest
    description: 註冊時的角色申請。沿用現行核准。
    attributes:
      - name: request_id
        logical_type: identifier
        required: true
        unique: true
      - name: user_id
        logical_type: identifier
        required: true
        references: User.user_id
      - name: requested_role
        logical_type: text
        required: true
    relationships:
      - to: User
        cardinality: many-to-one
        direction: 一筆授權申請屬於一個本系統使用者

  - name: RolePermission
    description: 全域角色對各功能的權限旗標。完整登入後才詢問。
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

  - name: ProjectMember
    description: 專案成員列。顯示名仍取 User.username。
    attributes:
      - name: membership_id
        logical_type: identifier
        required: true
        unique: true
      - name: project_id
        logical_type: identifier
        required: true
      - name: user_id
        logical_type: identifier
        required: true
        references: User.user_id
      - name: project_role
        logical_type: text
        required: true
    relationships:
      - to: User
        cardinality: many-to-one
        direction: 一筆成員列指向一個本系統使用者

  - name: AuditEvent
    description: 註冊、驗證、登入、第二因子、重設、恢復碼與舊帳號綁定的可區分紀錄。
    attributes:
      - name: audit_event_id
        logical_type: identifier
        required: true
        unique: true
      - name: action
        logical_type: text
        required: true
        allowed_values: [signup_requested, email_verified, login_failed, login_first_factor_ok, google_cancelled, mfa_ok, mfa_failed, recovery_used, password_reset_requested, password_reset_ok, legacy_email_bound, session_issued, session_rejected]
      - name: actor_user_id
        logical_type: identifier
        required: false
      - name: occurred_at
        logical_type: instant
        required: true
    constraints:
      - 不含密碼、TOTP、恢復碼、重設密鑰或完整信箱
      - 找不到對應帳號的失敗仍可記事件，但不寫可枚舉的帳號是否存在
```

## 摘要

十個實體。User 是本系統主體。PendingSignup 只存在於信箱驗證前。AuthChallenge 是未完成第二因子的中間狀態。RecoveryCode 由本系統雜湊保存。EmailLink 承載驗證與重設。AttemptWindow 執行次數上限。RoleAuthorizationRequest、RolePermission、ProjectMember 沿用現行授權與協作。AuditEvent 留下可區分事件。
