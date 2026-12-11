# 業務規則

```yaml
rules:
  - id: BR1.1
    statement: 可建立專案的角色，建立後專案出現在我的專案，建立者是該帳號。
    category: authorization
    applies_to: Project
    trigger: 建立專案
    logic: IF 帳號的角色是 Project_Owner、Project_Architect、Project_Editor 或 Project_Admin，且帳號不含 Platform_Admin，THEN 建立專案，owner_user_id 為該帳號，並在同一筆操作寫入一筆 project_admin 成員。專案出現在我的專案。
    violation: 其他角色的建立被拒絕，不產生專案。
    source: FR1.1
  - id: BR1.2
    statement: 非平台管理員只看得到自己建立的，以及被分享的專案。
    category: authorization
    applies_to: Project
    trigger: 查詢專案
    logic: IF 帳號不含 Platform_Admin，且沒有收到分享，THEN 清單只有 owner_user_id 是自己的專案。
    violation: 他人未分享的專案不出現，直接讀取被拒絕且不含內容。
    source: FR1.2
  - id: BR1.3
    statement: 可編輯角色可以編輯自己看得到的專案。
    category: authorization
    applies_to: Project
    trigger: 編輯可見專案
    logic: IF 角色有專案 can_edit，帳號不含 Platform_Admin，且專案是自己建立或分享給自己，THEN 接受編輯。
    violation: 否則拒絕，專案不變。
    source: FR1.3
  - id: BR1.4
    statement: 只能檢視的角色只能透過被分享的專案檢視。
    category: authorization
    applies_to: Project
    trigger: 使用專案功能
    logic: IF 角色是 Developer、FinOps_Analyst、SRE、Ops_Lead、Platform_Engineer、Security_Reviewer 或 Platform_Owner，THEN 只能看分享給自己的專案，不能建立、編輯、刪除。沒有分享時，需要專案的功能拒絕，且不開啟他人專案。
    violation: 建立、編輯、刪除被拒絕，專案仍在。
    source: FR2.2
  - id: BR1.5
    statement: 平台管理員看得到全部專案，不能建立、不能編輯。
    category: authorization
    applies_to: Project
    trigger: 平台管理員查詢或寫入
    logic: IF 帳號含 Platform_Admin，THEN 我的專案列出全部專案且每筆有 owner_user_id。建立與編輯拒絕。即使同時有可編輯角色也一樣。
    violation: 建立或編輯被拒絕，並寫一筆 admin_write_denied。
    source: FR2.3
  - id: BR1.6
    statement: 非平台管理員的兩個清單不重複。
    category: constraint
    applies_to: Project
    trigger: 打開我的專案或共享專案
    logic: IF 帳號不含 Platform_Admin，THEN 自己建立的只在我的專案。分享給自己且非自己建立的只在共享專案。自己建立又被分享回來的只在我的專案。
    violation: 同一專案不得同時出現在兩個清單。
    source: FR3.3
  - id: BR1.7
    statement: 平台管理員的共享專案只列分享給他且非他建立的；我的專案仍是全部。
    category: constraint
    applies_to: Project
    trigger: 平台管理員打開兩個清單
    logic: IF 帳號含 Platform_Admin，THEN 共享專案只含分享給他且 owner_user_id 不是他的專案。我的專案含全部，所以該專案也在我的專案。兩個查詢各自依條件回答。
    violation: 共享專案不得列出未分享或他自己建立的專案。
    source: FR3.2
  - id: BR1.8
    statement: 空清單、讀取失敗、沒有檢視權是三種結果。名稱照實顯示。
    category: validation
    applies_to: Project
    trigger: 顯示清單或分享畫面
    logic: IF 共享清單沒有資料，THEN 寫明目前沒有被分享的專案，並提供到我的專案的連結。IF 讀取失敗，THEN 寫明失敗，不顯示成空清單。IF 沒有專案檢視權，THEN 拒絕，不回空清單。名稱含空白、引號、非英數或很長時照實顯示。
    violation: 不得用空清單表示失敗或無權。
    source: FR3.4
  - id: BR1.9
    statement: 權限用專案識別，看不到的讀取、篩選與匯出都不含內容。
    category: authorization
    applies_to: Project
    trigger: 讀取、篩選或匯出
    logic: IF 呼叫者對該 project_id 不可見，THEN 拒絕且回應不含專案欄位。同名的另一筆不因此放行。
    violation: 不得回傳該專案內容。
    source: FR6.1
  - id: BR1.10
    statement: 連續兩次建立只產生一個專案。
    category: constraint
    applies_to: Project
    trigger: 連續送出建立
    logic: IF 同一建立被連續送出兩次，THEN 只存在一個專案。
    violation: 不得產生第二個專案。
    source: FR4.10
  - id: BR2.1
    statement: 可編輯且看得到的人可以分享。對方在共享專案看到它。
    category: authorization
    applies_to: ProjectShare
    trigger: 分享
    logic: IF 呼叫者可編輯該專案，THEN 為收受者建立一筆分享。收受者的共享專案出現該專案。
    violation: 不能編輯則拒絕，不寫入。
    source: FR4.1
  - id: BR2.2
    statement: 平台管理員不能分享或收回。未登入不能分享，也沒有免登入連結。
    category: authorization
    applies_to: ProjectShare
    trigger: 分享或收回
    logic: IF 呼叫者含 Platform_Admin 或未登入，THEN 拒絕。不建立免登入連結。
    violation: 不寫入分享。
    source: FR4.1
  - id: BR2.3
    statement: 分享紀錄不含憑證。收受者用自己的角色。
    category: policy
    applies_to: ProjectShare
    trigger: 寫入、顯示或使用被分享的專案
    logic: IF 寫入或顯示分享，THEN 不含密碼或雲端憑證。IF 收受者是只能檢視的角色，THEN 不能編輯。IF 收受者可編輯且不是平台管理員，THEN 可以編輯。IF 收受者是平台管理員，THEN 仍不能建立或編輯。
    violation: 分享不提高也不降低角色權限。
    source: FR4.2
  - id: BR2.4
    statement: 同一人只留一筆分享。後到的並行請求也告知已經分享。
    category: constraint
    applies_to: ProjectShare
    trigger: 再次分享或同時分享
    logic: IF 該收受者已有這一筆，THEN 筆數仍是 1，並告知已經分享過。並行時後到的請求同樣告知。
    violation: 不得新增第二筆。
    source: FR4.3
  - id: BR2.5
    statement: 不能分享給自己或不存在的帳號。
    category: validation
    applies_to: ProjectShare
    trigger: 分享
    logic: IF 收受者是自己，或不存在，THEN 不寫入，並指出問題。
    violation: 不建立分享。
    source: FR4.4
  - id: BR2.6
    statement: 收回前確認顯示專案與人。收回後下一筆請求生效。
    category: authorization
    applies_to: ProjectShare
    trigger: 收回
    logic: IF 準備收回，THEN 確認畫面有專案與被收回的人。IF 已收回，且對方不是建立者、也不是平台管理員，THEN 他的下一筆請求被拒絕，專案不在他的清單。不等到重新登入。角色變更也在下一筆請求生效。
    violation: 不得留到重新登入才生效。
    source: FR4.7
  - id: BR2.8
    statement: 新的分享寫入稽核。
    category: policy
    applies_to: AuditEvent
    trigger: 新的分享寫入完成
    logic: IF 新增一筆分享，THEN 寫入 action 為 share_created，含操作者、專案識別、對象帳號與時間，不含密碼或憑證。已經分享過的重複請求不另寫一筆。
    violation: 不得漏掉這四項，也不得寫入憑證。
    source: NFR4
  - id: BR2.7
    statement: 收回寫入稽核。
    category: policy
    applies_to: AuditEvent
    trigger: 收回完成
    logic: IF 收回完成，THEN 寫入 action 為 share_revoked，含操作者、專案識別、對象帳號與時間，不含密碼或憑證。
    violation: 不得漏掉這四項，也不得寫入憑證。
    source: NFR4
  - id: BR3.1
    statement: 只有建立者與平台管理員可以刪除。
    category: authorization
    applies_to: Project
    trigger: 刪除
    logic: IF 呼叫者是 owner_user_id，或帳號含 Platform_Admin，THEN 允許刪除。IF 可編輯但不是建立者，THEN 拒絕，專案仍在。沒有刪除權的人不顯示刪除，直接呼叫拒絕且不含專案內容。平台管理員刪除後仍不能建立或編輯。
    violation: 其他呼叫被拒絕。
    source: FR7.1
  - id: BR3.2
    statement: 刪除成功時一併移除系統、成員與分享，架構圖只解除掛載。
    category: constraint
    applies_to: Project
    trigger: 確認刪除且操作完成
    logic: IF 刪除完成，THEN 專案、其系統、成員與分享不再存在。架構圖仍在原擁有者，system_id 清空。沒有系統的專案也可以刪。
    violation: 不得留下系統、成員或分享，也不得刪掉架構圖本體。
    source: FR7.3
  - id: BR3.3
    statement: 刪除要嘛全部完成，要嘛全部留下。
    category: constraint
    applies_to: Project
    trigger: 刪除進行中失敗
    logic: IF 任一步失敗，THEN 專案、系統、成員與分享都還在，架構圖掛載也不變。
    violation: 不得留下刪一半的專案。
    source: FR7.5
  - id: BR3.4
    statement: 刪除前確認內容。再次刪除表示已不存在。
    category: validation
    applies_to: Project
    trigger: 打開刪除確認或再次刪除
    logic: IF 準備刪除，THEN 確認畫面有專案名稱，以及會一併刪除的系統、成員與分享。IF 專案已不存在，THEN 回應已不存在，不含內容，不當成又刪一次。
    violation: 不得在未確認時刪除，也不得把第二次當成新的成功。
    source: FR7.6
  - id: BR3.5
    statement: 刪除寫入稽核。刪除他人專案時記下建立者。
    category: policy
    applies_to: AuditEvent
    trigger: 刪除完成
    logic: IF 刪除完成，THEN 寫入 action 為 project_deleted，含操作者、專案識別與時間。IF 操作者不是建立者，THEN target_user_id 是建立者。不含密碼或憑證。
    violation: 不得漏記，也不得寫入憑證。
    source: NFR4
  - id: BR4.1
    statement: 對話按鈕等於側欄目前看得到的功能，一個一顆。
    category: authorization
    applies_to: RolePermission
    trigger: 打開對話
    logic: IF 側欄因 can_view 顯示某功能，THEN 對話有一顆對應按鈕，不重複。沒有 can_view 的功能沒有按鈕。
    violation: 不得多出側欄沒有的按鈕。
    source: FR5.1
  - id: BR4.2
    statement: 對話不能新增按鈕或提高權限。沒有可見專案時要明講。
    category: authorization
    applies_to: RolePermission
    trigger: 對話內容或按下需要專案的按鈕
    logic: IF 對話要求顯示沒有檢視權的功能，THEN 按鈕集合不變。IF 沒有可見專案，THEN 告知目前沒有可使用的專案，且不載入他人專案。
    violation: 對話不得改變權限或按鈕。
    source: FR5.3
  - id: BR5.1
    statement: 新的分享、收回、刪除確認與按鈕可用鍵盤完成，拒絕用文字說明。
    category: policy
    applies_to: Project
    trigger: 操作分享、收回、刪除或按鈕
    logic: IF 使用這些操作，THEN 不靠指標也能完成。IF 被拒絕，THEN 以文字說明，不只靠顏色。
    violation: 不得只靠顏色表示拒絕。
    source: NFR5
```

| 規則 | 一句話 |
|---|---|
| BR1.1 | 四種可編輯角色可以建立，並成為建立者 |
| BR1.2 | 非管理員只看自己的與被分享的 |
| BR1.3 | 看得到且可編輯才能改 |
| BR1.4 | 檢視角色只走被分享的專案 |
| BR1.5 | 管理員看全部，不能建立也不能編輯 |
| BR1.6 | 非管理員的兩個清單不重複 |
| BR1.7 | 管理員的共享清單只含分享給他的；我的專案仍是全部 |
| BR1.8 | 空、失敗、無權分開；名稱照實顯示 |
| BR1.9 | 用專案識別拒絕看不到的讀取 |
| BR1.10 | 連按建立只留一個專案 |
| BR2.1 | 可編輯的人可以分享 |
| BR2.2 | 管理員與未登入不能分享 |
| BR2.3 | 分享不改角色，也不存憑證 |
| BR2.4 | 同一人只有一筆分享 |
| BR2.5 | 不能分享給自己或不存在的帳號 |
| BR2.6 | 收回後下一筆請求生效 |
| BR2.8 | 新的分享要有稽核 |
| BR2.7 | 收回要有稽核 |
| BR3.1 | 只有建立者與管理員能刪 |
| BR3.2 | 刪除帶走系統、成員、分享，圖只解掛 |
| BR3.3 | 刪除失敗則全部留下 |
| BR3.4 | 先確認；刪過再刪就是不存在 |
| BR3.5 | 刪除要有稽核 |
| BR4.1 | 對話按鈕等於側欄可見功能 |
| BR4.2 | 對話不能加權限；沒專案要明講 |
| BR5.1 | 鍵盤可操作，拒絕有文字 |
