---
title: Tích hợp Proposed và graph
date: 2026-12-07
summary: Tích hợp hai engine và kiểm thử HTTP với PostgreSQL local cùng fixture.
---

# Tích hợp Proposed và graph

## Diễn biến

Merge Proposed `01f6432` và graph `d904079` vào develop. Kiểm thử HTTP nối Search và Gremlin transport fixture với PostgreSQL thật phát hiện resume mất dependency do mã gộp context đếm ký tự như token và cắt danh sách giữa chừng.

## Quyết định và bằng chứng

Dùng tokenizer của graph để kiểm tra toàn bộ context đã serialize; từ chối context vượt giới hạn thay vì cắt chuỗi dependency. Runtime chỉ bật Proposed qua profile `local-graph-fixture` tường minh. Bộ regression đạt 102 test, 2 smoke Azure được bỏ qua; Ruff đạt. Driver Gremlin Python 3.13 chưa được xác nhận nên không pin. Xem Work Board và hướng dẫn chạy local để biết phạm vi và giới hạn.

## Tiếp theo

Coordinator theo dõi Search ingestion, driver Gremlin và acceptance live; không coi fixture là xác minh Azure hay readiness nghiên cứu.

> Historical work record — not durable authority. Prefer docs/specs/ADRs for current decisions.
