# Units Generation Questions

## Q1. 這次的工作要拆成幾個單元？

元件有六個，但它們都在現有的同一個後端與同一個前端裡，不是各自部署。這個階段只決定單元邊界，不決定先做哪一個。

A. 兩個單元。後端的可見範圍、分享與刪除是 service；清單、刪除確認與對話按鈕是 ui。ui 依賴 service。仍是同一次部署
B. 一個單元，前後端一起改
C. 依元件拆成多個可各自部署的服務
D. Not yet defined
X. Other (please specify)

[Answer]: B
