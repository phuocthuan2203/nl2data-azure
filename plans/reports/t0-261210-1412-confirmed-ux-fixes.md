# T0 — Tích hợp các sửa lỗi UX đã bàn giao

Commit code tích hợp: `1dd204e49bcef9ffa5201e74fa862e4ba6501f2f`. Cherry-pick backend `a924b58e7e783fdc044b823a5d59de6127fa6c0b`, sau đó frontend `292fce3`; không có xung đột. Không deploy.

Backend trình bày scalar đã giao và mở rộng từ vựng query an toàn, vẫn loại query không thuộc allowlist. Frontend giữ thứ tự timeline theo API và quan hệ parent đã ghi, định dạng duration; diff không sửa Usage summary hoặc Time breakdown, không sửa auth, admin hoặc engine. [Contract T1](../../docs/t1-product-evidence-contract.md) mô tả các giới hạn của evidence.

## Kiểm thử

- Python focused: 28 passed. PostgreSQL disposable: 2 passed cho evidence, scalar, owner isolation và tính nguyên vẹn usage/time; fixture được backup trước thay đổi và dọn sau test.
- Browser fixture hiện có đạt timeline, hai engine, pagination, modal, mobile và duration. `node --check` và `git diff --check` đạt.
- Chạy runner dùng lại của T2 với engine, product API, PostgreSQL disposable và Chrome, dùng model/transport synthetic: hai test admin đạt; các check UX-03, UX-05, UX-07 và UX-09 không báo lỗi. Runner trả exit 1 vì **UX-06 vẫn FAIL**: model input/output hiển thị Unavailable trên Baseline và Proposed. Đây là gate mở do T1 phụ trách, không tính là acceptance pass.
- Comparator của T2 so với `/tmp/t2-ux-production-final.json` đạt cho usage, result, pagination và các style được chọn; duration hiển thị được đối chiếu với API của từng run, không so giá trị thời gian tuyệt đối giữa các run. Observation của lần này: `/tmp/t0-ux-fixes-1dd204e-acceptance.json`. Đây không phải visual regression toàn diện hoặc inference production.

T1 hoàn tất UX-06 trước; sau đó tích hợp và yêu cầu T2 chạy lại acceptance độc lập trên commit cuối. Không deploy trước khi gate đó đạt.
