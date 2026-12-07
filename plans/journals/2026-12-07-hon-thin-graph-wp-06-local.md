---
title: Hoàn thiện graph WP-06 local
date: 2026-12-07
summary: "Projection canonical, Gremlin fixture và retrieval theo dependency trong phạm vi local."
---

# Hoàn thiện graph WP-06 local

## Diễn biến

Tạo graph từ release canonical và catalog vật lý; so sánh projection tài liệu, kiểm chứng 143 đỉnh và 415 cạnh theo nhãn, mapping, dependency và constraint. Xây adapter Gremlin với ingest có thể chạy lại, readback và fixture; xây retrieval theo từng need, prerequisite, schema path có giới hạn, history và evidence.

## Quyết định và bằng chứng

Giữ chung target/version và nội dung canonical, không thêm quan hệ ngữ nghĩa từ cột chung. Fixture kiểm chuỗi K060–K012–K002, giới hạn K105–K042, hai đường district và client–disp–account. Driver Microsoft khuyến nghị gremlinpython 3.4.13 với GraphSON v2: thử cài cùng Python 3.13 không build được Tornado 5.1.1; import được trên Python 3.11 riêng nhưng runtime dự án yêu cầu 3.13.

## Tiếp theo

Owner manifest xử lý compatibility; owner cấp E3/E4 và quyền/chi phí trước khi kiểm Search/Gremlin live. Fixture không chứng minh Azure acceptance hoặc chất lượng retrieval development. Phiên tích hợp tiếp nối Proposed và kiểm context version theo kế hoạch.

> Historical work record — not durable authority. Prefer docs/specs/ADRs for current decisions.
