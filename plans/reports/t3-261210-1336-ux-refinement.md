# T3 — Wireframe và bàn giao UX

## Phạm vi và trạng thái

- Wireframe tương tác: `wireframes/execution-evidence.html`. Dữ liệu, thời lượng, ID knowledge và chi phí là ví dụ giả lập, không phải trace của Q01/Q02. Chọn Proposed hoặc Baseline; mở chi tiết component; timeline cuộn độc lập. Bảng kết quả giữ phân trang và View all.
- Đã sửa cục bộ UX-01, UX-02, UX-08 và UX-09 trong UI sản phẩm. Chưa triển khai UX-03 đến UX-07: owner cần duyệt thiết kế và T1 cần xác nhận contract evidence/answer trước khi map dữ liệu thật.
- Không thay shared integration worktree hay backend contract. Source tích hợp được đối chiếu tại `e9b12b8`.

## Bằng chứng nguyên nhân UX-01

`trace()` lấy `Math.max(body.scrollHeight, documentElement.scrollHeight)`; trong Chrome, với iframe cao 2.397 px và nội dung cao khoảng 981 px, `documentElement.scrollHeight` vẫn bằng 2.397 px. Chiều cao đo bị giữ theo viewport iframe, không co lại khi nội dung ngắn hơn. Ngoài ra template đặt `min-height:600px`. Đã dùng chiều cao body thực tế và bỏ min-height cho iframe, giữ ResizeObserver để cập nhật khi nội dung thay đổi. Kiểm thử Chrome xác nhận chiều cao co sau khi nội dung thêm rồi xóa.

## Contract T1 đang đề xuất

Đã đọc `docs/t1-product-evidence-contract.md` và mã trong `/tmp/nl2data-product-t1` tại `e9b12b8`. Đây là thay đổi **chưa commit, chưa tích hợp**, không phải contract đã chốt. T1 dự kiến định dạng answer từ kết quả đã giao, dùng nhãn cố định cho bốn public count và fallback về số dòng; giữ result reference. T3 không cần tự suy đoán answer.

T1 dự kiến cung cấp `timeline` với `id`, `parent_id`, `sequence`, `component`, `responsibility`, `operation`, `status`, timestamps, `duration_ms`, `model_purpose` và events được lọc. Retrieval chỉ có ID, số path và loại relation được phép; không có nội dung knowledge hay provenance nguyên văn. Validation giữ verdict, correction giữ attempt/source; `input_summary` có thể null. Span thiếu parent vẫn ở root. Wireframe đã dùng ID tổng hợp, nhãn provisional và không giả định nội dung knowledge có thể công bố.

T1 dự kiến trả `usage` per-attempt rỗng và ẩn pricing versions; vì thế các dòng Model usage trong wireframe chỉ là ví dụ thiết kế, không chứng minh API cung cấp được chúng. Trước khi triển khai, T0/T1/T3 cần thống nhất các trường per-attempt được phép công bố nếu muốn hiện bảng: kind, tên model được phép, status, input/output tokens, duration, cost decimal và completeness; nếu không có, UI phải hiển thị trạng thái unavailable thay vì dựng số liệu. Tương tự, việc nhóm theo component, mô tả input/output và retry phải dựa trên liên kết, purpose và event thực sự có trong contract cuối cùng. Không nới quyền xem evidence hay tiết lộ thông tin evaluator.

## Kiểm chứng

- Chrome headless: wireframe Proposed/Baseline, chi tiết, cuộn timeline, cost rất nhỏ, mobile, pagination và modal đạt. UI sản phẩm với API giả lập: cả hai engine, bảng rỗng/nhỏ/lớn, 1.000 dòng, kết quả không đầy đủ, modal, giá `3e-8`, missing value, duration, căn phải và co iframe đạt.
- `tests/product/t3/test_ui_routes.py`: 5 đạt, một cảnh báo deprecation TestClient. `node --check`, Ruff cho fixture test và `git diff --check` đạt.
- Chưa kiểm chứng runtime production hoặc evidence thực; ví dụ tổng hợp không chứng minh thứ tự của bất kỳ run thật nào.

## Tích hợp

Nhánh T3 và integration đã phân kỳ; T0 đã tích hợp phiên bản có hiển thị attempt cost sau điểm tách. Do đó patch từ T3 đối với `user-wireframe.js` không áp dụng sạch lên `e9b12b8` bằng `git apply --check`; T0 cần giữ phần cost đã tích hợp khi giải quyết cherry-pick và chạy lại test. Không triển khai độc lập.
