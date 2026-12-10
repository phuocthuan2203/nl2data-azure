# T0 — Tích hợp UX và evidence cho T2

Commit code tích hợp để T2 kiểm định độc lập: `c3f7df5cd4bc219ba483fa49aedb05d4d63f5d93` trên `product/integration`. Đây là trạng thái code đã chạy các kiểm thử dưới đây. Cherry-pick theo thứ tự backend `2050e36`, `5c74d45`, frontend `9807264`, `a277496`, `cea2158`. Xung đột frontend được giải quyết bằng cách giữ cost theo invocation đã có và định dạng duration/cost của frontend. Không deploy.

## Review tích hợp

- `app/main.py` chỉ chọn `ProductEvidenceModels` ở product runtime; runtime khác tiếp tục dùng `AzureModels`. Model adapter gọi implementation gốc và ghi summary có parent là invocation thực. Các test model retry và payload synthetic đạt; chưa chứng minh inference production.
- Public projection giới hạn các trường và event, chỉ dùng canonical knowledge được pin hash/version, lọc SQL và query, giữ owner check; không trả prompt, reasoning, raw event hoặc provenance thô. Usage summary và duration vẫn lấy từ RunManager; không cộng span để tạo duration. Chi tiết contract và giới hạn ở [bàn giao T1](../../docs/t1-product-evidence-contract.md).
- Authentication, admin, kết quả, phân trang và View all được giữ; không thay đổi engine hay cấu hình production. Timeline không tự suy diễn các quan hệ hoặc dữ liệu bị thiếu.

## Kiểm thử

- Focused Python: 28 passed, 5 skipped do chưa cấu hình fixture PostgreSQL Financial/executor; test PostgreSQL evidence riêng với database disposable: 2 passed, bao gồm owner isolation, so sánh usage/duration, hai engine và correction. Không coi các test skipped là passed.
- Browser với API fixture đạt hai engine, pagination, modal, mobile, timeline dài, usage và các giá trị thiếu. Browser bổ sung kết nối API product và PostgreSQL disposable với hai engine thật và transport/model synthetic: Baseline, Proposed và correction hoàn tất, evidence được persist và hiển thị; usage được đối chiếu với API. Lần đầu harness đọc iframe cũ trước khi load xong; sửa điều kiện chờ đúng số timeline entry rồi chạy lại đạt.
- Browser qua API product/PostgreSQL với engine synthetic kiểm chứng 35 dòng, 10 dòng/trang, View all và incomplete result bị backend từ chối. `node --check` và `git diff --check` đạt. PostgreSQL disposable được backup trước schema/data fixture và đã dọn; không dùng paid inference.

T2 cần kiểm định độc lập trên đúng commit code nêu trên, bao gồm UX và evidence thực theo phạm vi acceptance của T2. Chưa có kết quả gate T2; không triển khai trước khi gate hoàn tất.
