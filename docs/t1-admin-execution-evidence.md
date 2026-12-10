# Admin execution evidence — bàn giao T0/T3

`GET /api/admin/runs/{run_id}` giữ các trường measurement hiện có và thêm `execution_evidence` cùng schema, disclosure filter và outcome projection với `GET /api/runs/{run_id}/evidence`. ADMIN ACTIVE được xác minh từ database trước khi truy cập run của bất kỳ owner; USER không gọi được endpoint admin. Đường User vẫn giữ ownership và các kiểm tra approval/suspension. Projection không cung cấp raw provenance, system prompt hay private reasoning. Evidence lịch sử thiếu dữ liệu trả timeline/usage rỗng hoặc null theo dữ liệu đã ghi.

T0 tích hợp commit backend này cùng frontend T3 `8586063`; không cần endpoint mới. T3 renderer lấy `execution_evidence` từ admin detail và dùng measurement hiện có. Không thay Usage summary hay Time breakdown. Không deploy trong assignment T1.

Kiểm thử wrapper dưới đây dùng runner T2 hiện có; fixture patch chỉ bổ sung refusal/failure và một historical run synthetic. Runner tự tạo PostgreSQL disposable, backup trước migration/fixture và dọn tài nguyên. Source phải là bản tích hợp có frontend T3 và backend này; không dùng production DB.

```bash
SOURCE_ROOT=/tmp/source-tich-hop \
PROJECT_PYTHON=/home/thuannp6/development/nl2data-azure/.venv/bin/python \
ACCEPT_OUTPUT=/tmp/admin-evidence-observations-moi.json \
tests/product/t1/run-admin-evidence-acceptance.sh
```

Trên source `df32678` cộng backend T1 và frontend T3 `8586063`, PostgreSQL/Chrome đã kiểm tra hai engine, hai owner, answer/refusal/failure và historical, so sánh projection User/Admin, kiểm tra UI thực, liên kết outcome khi có span, quyền admin, ownership và sentinel riêng tư. Transport model/search/graph là synthetic; không gọi inference trả phí. T0 cần chạy lại trên commit tích hợp cuối trước release.
