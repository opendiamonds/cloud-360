# 單元依賴

只有一個單元，沒有指向其他單元的依賴。

```yaml
units:
  - name: project-access
    depends_on: []
```

## 整合點

沒有單元之間的介面。清單、刪除與按鈕都在 `project-access` 裡呼叫同一個後端。

## 可平行的單元

沒有。圖上只有一個節點，所以沒有第二種拓撲順序。
