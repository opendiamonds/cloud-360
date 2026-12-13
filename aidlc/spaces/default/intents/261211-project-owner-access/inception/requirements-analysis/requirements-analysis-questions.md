# Requirements Analysis Questions

## Q1. 現有角色裡，誰可以編輯專案、誰只可以檢視？

現有種子裡，專案的建立與編輯是雲端架構師、專案編輯、專案管理員、平台管理員。只檢視的是開發者、FinOps 分析師、SRE、維運主管、平台工程師、資安審查員、平台擁有者。你已決定系統管理員看得到所有人的專案但不能編輯。這題請你拍板其餘角色。

A. 可編輯維持雲端架構師、專案編輯、專案管理員；只檢視維持那七個角色；平台管理員改成看全部、不能編輯
B. 只有新的 project owner 可以編輯；現有角色在專案上都只檢視；平台管理員仍看全部、不能編輯
C. 先不改現有角色的編輯旗標，只新增 project owner 與分享
D. Not yet defined
X. Other (please specify)

[Answer]: A

---

## Q2. project owner 指的是哪一種人？

程式裡已有「建立專案的人」，但沒有名為 project owner 的角色。

A. 新的全域角色。有這個角色的人可以建立專案，而且只看到自己建的與被分享的
B. 不是新的全域角色。就是建立該專案的那個人
C. 兩者都要。新的全域角色，而且每個專案仍有建立者
D. Not yet defined
X. Other (please specify)

[Answer]: A

---

## Q3. 把專案分享給別人時，對方得到什麼？

你已決定檢視只能透過被分享的專案使用其他功能。

A. 只給檢視。對方只能從這個被分享的專案使用其他功能
B. 分享的人可以選擇給檢視或編輯
C. Not yet defined
D. Not applicable
X. Other (please specify)

[Answer]: X. 看被分享的人本身的角色，直接套用那個角色可使用的權限

---

## Q4. 誰可以把專案分享出去？

A. 只有該專案的 project owner
B. 任何對該專案有編輯權的人
C. Not yet defined
D. Not applicable
X. Other (please specify)

[Answer]: B

---

## Q5. 大腦對話裡的功能按鈕，要列出哪些？

現在入口只依架構與成本顯示兩張卡。可路由的是架構設計、架構審查、成本。

A. 側欄裡這個人目前看得到的每個功能各一顆
B. 只有大腦目前能路由的功能：架構設計、架構審查、成本
C. 只列這個人在目前這個專案裡能用的功能
D. Not yet defined
X. Other (please specify)

[Answer]: A

---

## Q6. 平台擁有者要不要跟系統管理員一樣，看得到所有人的專案？

系統管理員指平台管理員。平台擁有者是另一個角色，目前只看自己是成員的專案。

A. 不要。只有平台管理員看得到所有人的專案
B. 要。平台擁有者也看得到所有人的專案，而且不能編輯
C. Not yet defined
D. Not applicable
X. Other (please specify)

[Answer]: A

---

## Q7. 雲端架構師、專案編輯、專案管理員能不能建立專案，以及看得到哪些？

你已決定這三個角色可以編輯，project owner 可以建立專案，平台管理員看全部但不能編輯。這三個角色的建立權與可見範圍還沒有寫死。

A. 可以建立。看得到自己建立的與被分享的，而且可以編輯這些專案。平台管理員不能建立也不能編輯
B. 不能建立。只看被分享的專案，並依自己的角色編輯那些被分享的專案。只有 project owner 可以建立。平台管理員不能建立也不能編輯
C. Not yet defined
D. Not applicable
X. Other (please specify)

[Answer]: A

---

## Q8. 誰可以刪除專案？

提出需求的人在需求分析途中追加：要能刪除專案。只有建立該專案的人可以刪除，系統管理員也可以刪除。

[Answer]: 只有專案擁有者（建專案的人）可以刪除，以及系統管理員可以刪除

---

## Q9. 專案裡還有系統時，刪除要怎麼處理？

現有刪除會在專案底下仍有系統時拒絕，不刪除該專案。這次新增的是誰可以刪，還沒有改這條。

A. 還有系統時不刪，並說明原因
B. 刪除專案時，連同底下的系統、成員與分享一起刪除
C. Not yet defined
D. Not applicable
X. Other (please specify)

[Answer]: B
