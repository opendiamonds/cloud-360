# Contract Design Questions

## Q1. 瀏覽器呼叫的專案操作，要不要寫成契約？

只有一個單元，沒有單元之間的邊界。清單、分享、收回與刪除仍會由瀏覽器呼叫後端。

A. 要。把這些登入後的操作寫成這個單元對瀏覽器的契約
B. 不要。前後端在同一個單元裡，這次不另寫契約
C. Not yet defined
D. Not applicable
X. Other (please specify)

[Answer]: A
