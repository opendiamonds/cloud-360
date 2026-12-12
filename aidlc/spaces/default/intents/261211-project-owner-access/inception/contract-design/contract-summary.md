# 契約摘要

只有一個單元 `project-access`。沒有單元之間的契約。下面是這個單元給已登入瀏覽器的操作。

| # | Provider Unit | Consumer | Mechanism | Owner |
|---|---|---|---|---|
| 1 | project-access | External: 已登入的瀏覽器 | REST/HTTP | project-access |

建立專案仍走既有的 `POST /api/hierarchy/projects`。連續送出兩次只產生一個專案。這次契約新增與調整的是清單、分享、收回、刪除。

## 契約 1

提供者是 `project-access`。呼叫者必須已登入。未登入回 401。

看得見的專案才回內容。看不到的專案回 404，回應不含專案欄位。沒有專案檢視權時，清單回 403，不回空陣列。

「我的專案」是自己建立的專案。平台管理員的「我的專案」是全部專案，每筆含 `owner_user_id`。「共享專案」是分享給自己、且不是自己建立的專案。一個專案同時符合平台管理員的兩邊時，契約不另定優先順序，兩種查詢都照各自條件回答。

分享不改變對方角色。同一專案對同一人只有一筆。再次分享回 200，並標明已經分享過。不能分享給自己、不存在的帳號，或自己不能編輯的專案，回 400 或 403，不寫入。平台管理員不能分享、不能收回、不能建立、不能編輯。

收回後，對方若不是建立者、也不是平台管理員，下一筆請求起該專案對他是 404。

刪除只有建立者與平台管理員可以。成功回 204。專案、系統、成員與分享一起消失。架構圖留下，並不再掛在已刪除的系統上。失敗則全部保留，回 500，專案仍可讀。再次刪除回 404。沒有刪除權回 403，不含專案內容。

這些操作不自動重試。客戶端逾時後改查清單，不直接再送一次刪除或分享。

未知欄位由呼叫端忽略。既有欄位的意義若要改，另開路徑，不在原路徑悄悄改。

```yaml
openapi: 3.0.3
info:
  title: project-access browser API
  version: 1.0.0
paths:
  /api/hierarchy/projects:
    get:
      summary: 我的專案
      responses:
        "200":
          description: 自己建立的專案。平台管理員則是全部專案，每筆含 owner_user_id。
        "401":
          description: 未登入
        "403":
          description: 沒有專案檢視權，不是空陣列
  /api/hierarchy/projects/shared:
    get:
      summary: 共享專案
      responses:
        "200":
          description: 分享給自己且不是自己建立的專案。沒有資料時是空陣列。
        "401":
          description: 未登入
        "403":
          description: 沒有專案檢視權
  /api/hierarchy/projects/{project_id}/shares:
    post:
      summary: 分享專案
      parameters:
        - name: project_id
          in: path
          required: true
          schema:
            type: string
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              required: [recipient_user_id]
              properties:
                recipient_user_id:
                  type: string
      responses:
        "201":
          description: 新增一筆分享
        "200":
          description: 已經分享過，筆數仍是 1
        "400":
          description: 分享給自己，或帳號不存在
        "401":
          description: 未登入
        "403":
          description: 沒有編輯權，包含平台管理員
        "404":
          description: 看不到該專案
  /api/hierarchy/projects/{project_id}/shares/{recipient_user_id}:
    delete:
      summary: 收回分享
      parameters:
        - name: project_id
          in: path
          required: true
          schema:
            type: string
        - name: recipient_user_id
          in: path
          required: true
          schema:
            type: string
      responses:
        "204":
          description: 已收回
        "401":
          description: 未登入
        "403":
          description: 沒有編輯權，包含平台管理員
        "404":
          description: 看不到該專案，或沒有這筆分享
  /api/hierarchy/projects/{project_id}:
    delete:
      summary: 刪除專案
      parameters:
        - name: project_id
          in: path
          required: true
          schema:
            type: string
      responses:
        "204":
          description: 專案、系統、成員與分享已刪除。架構圖仍在，且已解除掛載。
        "401":
          description: 未登入
        "403":
          description: 不是建立者，也不是平台管理員
        "404":
          description: 專案不存在，或已經刪除
        "500":
          description: 刪除沒有完成。專案、系統、成員與分享都還在。
```

## 擁有權

- 這份契約由 `project-access` 擁有。
- 新增回應欄位是安全的。呼叫端忽略不認識的欄位。
- 改變既有欄位的意義，或拿掉欄位，不沿用原路徑。

## 未決定

| Contract | Question | Blocks |
|---|---|---|
| 1 | 平台管理員被分享的他人專案，是否同時出現在兩個清單 | project-access |
