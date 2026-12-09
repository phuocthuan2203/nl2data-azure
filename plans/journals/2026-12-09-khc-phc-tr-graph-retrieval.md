---
title: Khắc phục độ trễ Graph Retrieval
date: 2026-12-09
summary: Giới hạn Search đồng thời và giữ nguyên kết quả retrieval.
---

# Khắc phục độ trễ Graph Retrieval

## Diễn biến
R3 và probe synthetic xác nhận các lượt Hybrid Search tuần tự tiêu thụ phần lớn deadline; chưa tách được độ trễ Search và Gremlin.

## Quyết định
Commit 047364c giữ query, thứ tự gộp và ngân sách; giới hạn bốn lượt đồng thời giữa các run Proposed. Thêm đo thời gian Search transport và số lượt, thời gian graph adapter.

## Kiểm chứng và bước tiếp theo
Kiểm thử offline đạt; fixture tám lượt mất 0,303 giây tuần tự và 0,102 giây đồng thời. Owner cần triển khai và xác minh một probe synthetic được cấp phép; Formal I1 chưa sẵn sàng trước kiểm chứng live.

> Historical work record — not durable authority. Prefer docs/specs/ADRs for current decisions.
