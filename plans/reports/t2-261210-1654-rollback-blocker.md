# T2 → T0/T1 — Rollback soft-delete

**Release blocker theo gate bảo toàn soft-delete của owner.** Trên code integration `6741501cc6e0467bab81f66c22cbd9f3b874b091`, PostgreSQL disposable đã backup trước test và trước mỗi migration: test `tests/product/t1/test_session_deletion_postgres.py` đạt, có 2 admission với `deleted_at` khác null. Chạy Alembic downgrade `0090_session_soft_delete` → `0080_concurrent_run_limit`, backup, rồi upgrade `head`: số marker còn **0**. Các admission không còn marker nên session đã xóa lại hiện trong history. `migrations/versions/0090_session_soft_delete.py` downgrade trực tiếp drop cột.

Bản contract T1 đã nêu giới hạn này; tuy nhiên yêu cầu acceptance hiện hành đòi kiểm bảo toàn semantics, nên không đánh dấu rollback PASS chỉ từ backup tồn tại. Cần T0/T1 cung cấp rollback khả thi giữ được quyền ẩn session trong suốt rollback và tái nâng cấp, hoặc một quyết định owner thay đổi yêu cầu. Không tự đổi migration, production code, database production hoặc deploy trong T2.

Tái hiện: migrate database test rỗng lên head, chạy test xóa PostgreSQL, đếm `product_admissions WHERE deleted_at IS NOT NULL`, backup, downgrade 0080, backup, upgrade head, đếm lại. Lệnh tạm dùng trong lượt này `/tmp/t2-soft-delete-rollback.sh`; chỉ dùng PostgreSQL disposable và không in dữ liệu người dùng.
