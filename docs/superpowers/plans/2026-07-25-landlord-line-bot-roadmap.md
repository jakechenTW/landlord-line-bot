# 個人房東 LINE 租務管家實作路線圖

MVP 拆成五份依序執行、可獨立審查的計畫：

1. [基礎、LINE 身分與租約成員](2026-07-25-foundation-identity-leases.md)
2. [租約文件與可列印契約](2026-07-25-lease-documents.md)
3. [租金期別與 LINE 通知](2026-07-25-rent-and-notifications.md)
4. [報修、留言與附件](2026-07-25-maintenance-workflow.md)
5. [安全強化、部署與端對端驗收](2026-07-25-hardening-and-acceptance.md)

每一份計畫完成後都要保持測試全綠、資料庫 migration 可由空資料庫套用，並建立獨立 commit。後一份計畫只能依賴前一份公開列出的介面，不得直接繞過服務層修改其他模組的狀態。
