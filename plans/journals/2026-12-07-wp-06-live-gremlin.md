---
title: "WP-06: chuẩn bị Gremlin live"
summary: "Tích hợp revision engineering và cấu hình driver; live chờ owner."
---

Branch fast-forward từ `d904079` đến `5fcf9a2`. Factory client giới hạn vào graph dự kiến `nl2data-financial`, dùng GraphSON V2, text query và bindings; graph `knowledge` không được factory chấp nhận. Tên graph và thao tác tạo vẫn cần owner phê duyệt. Credential chỉ được cấp lúc chạy qua cơ chế owner chọn.

Python 3.13.14 cài và import `gremlinpython==3.8.2` trong virtualenv riêng; test factory với driver thật đạt. Bộ fixture graph, Gremlin và Search: 32 passed, 1 skipped khi manifest chưa có driver; Ruff đạt. Chuyển T4 pin driver 3.8.2 và cập nhật lockfile. Đây là compatibility cục bộ, không phải bảo đảm hỗ trợ vendor hoặc bằng chứng Azure.

Chưa tạo graph hay chạy live. Cần owner cho phép tạo graph riêng với partition `/partition`, ingest và readback, cấp credential data-plane và quyền Search/embedding cho truy vấn synthetic. Chưa có counts, traversal hoặc Search live để báo cáo.
