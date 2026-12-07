---
title: Chuẩn bị owner UI với Search và Gremlin
date: 2026-12-07
summary: "Nối runtime live và evidence công khai; kiểm chứng local, còn T1 và T2 xác nhận live."
---

# Chuẩn bị owner UI với Search và Gremlin

## Tích hợp

Merge chính xác Search `6631778` bằng `8cab7f2`; pin Gremlin Python `3.8.2`. Cấu hình `owner-live` dùng Search hybrid và client factory Cosmos được cấp; không tự chuyển sang fixture. API và UI hiển thị SQL đã chọn, liên kết result, profile, knowledge và lịch sử validation/correction qua trace công khai đã lọc.

## Bằng chứng và giới hạn

Cài đặt Python 3.13 từ lockfile trong virtualenv sạch, GraphSON V2 và transport fixture đạt. Regression 112 đạt, hai smoke Azure opt-in được bỏ qua; Ruff đạt. T1 báo smoke Baseline live cùng một lỗi ValidationError chưa rõ nguyên nhân; T2 báo graph và traversal live chưa sẵn sàng. Không thực hiện model call trả phí hay evaluation trong assignment.

## Tiếp theo

T1 đối chiếu lỗi Baseline; T2 và owner xử lý graph, data-plane, factory và chứng minh retrieval live trước UI acceptance. Xem Work Board và hướng dẫn chạy local để biết chi tiết.

> Historical work record — not durable authority. Prefer docs/specs/ADRs for current decisions.
