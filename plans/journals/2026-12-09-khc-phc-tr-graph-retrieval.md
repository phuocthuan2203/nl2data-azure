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

## Đánh giá sự cố Search transport

Owner báo probe Search trực tiếp đạt HTTP 200 cho 2/2 lượt tuần tự (1,468 và 2,423 giây) và 4/4 lượt đồng thời (1,961, 3,534, 1,371 và 1,193 giây); không retry hoặc timeout, giới hạn đồng thời bốn và timeout 30 giây. Probe dùng cùng lớp transport, cấu hình hybrid và credential Azure CLI, nhưng chạy trên host, dùng câu hỏi và vector synthetic, không qua application, embedding, graph, deadline run hoặc tải thực tế. Mount/PID namespace khác và môi trường DNS, proxy, credential, mạng hoặc trạng thái process có thể khác; không đủ bằng chứng khẳng định các môi trường tương đương. Không đọc được metadata namespace của PID application từ sandbox để đối chiếu thêm.

Lượt Proposed sau triển khai vẫn có một lỗi Search transport sau 30,624 giây; R3 trước concurrency cũng có hai SearchTransportError theo owner. Dữ liệu không giữ exception gốc hay HTTP status của các lỗi đó. Sáu lượt thành công không loại trừ sự cố gián đoạn, timeout, service hoặc khác biệt môi trường; cũng không chứng minh lỗi do concurrency. Chưa có defect production được chứng minh, nên không sửa transport hoặc thêm retry. Đóng điều tra Engineering tại đây, chờ owner nghiệm thu live; nguyên nhân gốc chưa xác định.

Fail-fast giữ nguyên tính đầy đủ retrieval, nhưng một lỗi Search làm hỏng toàn run. Các lỗi quan sát trước đây là rủi ro đáng kể cho Formal I1; sáu lượt probe không định lượng được tần suất hoặc bảo đảm độ tin cậy. **NO-GO Formal I1** cho đến khi có kết quả synthetic trong runtime đã triển khai và owner chấp nhận rủi ro còn lại cùng các điều kiện readiness khác.

**GO có điều kiện cho đúng một lượt synthetic cuối** do owner cấp phép và thực hiện trên application hiện tại, trong budget còn lại và deadline 60 giây; không tự lặp lại nếu lỗi. Thành công yêu cầu terminal thành công, retrieval hoàn tất không có Search transport failure, và thời gian xử lý trong deadline; owner đối chiếu thêm tất cả cổng Formal I1 khác. Một lượt thành công chỉ là bằng chứng acceptance có giới hạn, không chứng minh nguyên nhân đã được sửa hoặc độ tin cậy dài hạn. Nếu thất bại hoặc vượt budget được phép, giữ NO-GO và chuyển kết quả sanitized cho owner quyết định; không tự chạy lại.

> Historical work record — not durable authority. Prefer docs/specs/ADRs for current decisions.
