---
title: Abandon run waiting for clarification
date: 2026-12-08
summary: Bổ sung thao tác abandon WAITING với kiểm thử PostgreSQL synthetic.
---

# Abandon run waiting for clarification

## Diễn biến

API trước đây chỉ có resume cần reply; run WAITING không có thao tác kết thúc hợp lệ. Đã bổ sung abandon cho cùng owner, dùng khóa hàng và ghi FAILED/abandoned cùng transition trong một transaction; không tạo reply, refusal hay gọi engine.

## Quyết định

Giữ câu hỏi, interactions, message và evidence. Sau khi abandon, response hiện tại là null theo contract FAILED; message clarification vẫn được lưu. Đối chiếu trạng thái trước retry khi resume đồng thời vì abandon áp dụng cho trạng thái WAITING hiện tại. Contract chi tiết nằm tại docs/01-shared-contracts.md.

## Kiểm chứng và tiếp theo

Suite dùng hai database PostgreSQL synthetic: 145 passed, 22 skipped, 2 cảnh báo deprecation; Ruff và git diff --check đạt. Có kiểm thử owner, duplicate, lỗi transaction, race và run WAITING qua lần mở lại manager. Không truy cập run evaluation hoặc gọi model live. Owner cần restart runtime và đối chiếu fingerprint trước khi dùng endpoint; giữ nhãn revision cho pilot cũ.

> Historical work record — not durable authority. Prefer docs/specs/ADRs for current decisions.
