# F07 — Diễn giải câu hỏi và clarification

Nhánh `post-r3/T4`, base `116c2cf17fe14a9b3f66e047a8ca0dbf5c3fa9c7`. Không có `.agent/assignment.md` hoặc checkpoint; assignment trong yêu cầu hiện hành là nguồn phạm vi. Không truy cập benchmark, provider hoặc Azure.

## Bằng chứng và thay đổi

- Interpreter trước đây chấp nhận `IntentAssessment(decision="CLARIFY", intent="total", knowledge_needs=(), reason="   ")`. Proposed Engine sau đó từ chối thông điệp rỗng và kết thúc lỗi kỹ thuật thay vì đưa ra clarification hữu ích. Schema Interpreter nay từ chối intent, reason và từng knowledge need chỉ có khoảng trắng. Không có bộ kiểm tra cú pháp nào chứng minh câu hỏi phù hợp với ý định.
- Prompt Interpreter trước đây không quy định cách xử lý yêu cầu gồm các phần có thể tách rời khi một phần không được hỗ trợ, cũng không nói rõ cách xử lý câu trả lời không giải quyết lựa chọn. Đã bổ sung quy tắc giải thích giới hạn, hỏi đồng ý tiếp tục phần hỗ trợ, giữ các điều kiện và cho phép người dùng nêu ý nghĩa khác. Đây là thay đổi chỉ dẫn, chưa chứng minh model thực hiện đúng hoặc khắc phục các phát hiện lịch sử.
- Baseline chuyển câu hỏi gốc, lịch sử clarification và grounding trong một model call; Proposed Interpreter nhận câu hỏi và lịch sử, còn Planner nhận cả hai cùng intent. Fixture giả lập xác nhận truyền nguyên yêu cầu và reply tới Planner sau clarification. Kiểm thử này kiểm tra wiring, không xác minh chất lượng phân loại hay nội dung SQL do model thực tạo.
- Test hiện có dùng ví dụ độc lập cho ANSWER/CLARIFY/REFUSE và continuation, nhưng các quyết định được script sẵn: không thể xem là tái hiện model trả lời sai, hỏi sai hoặc chứng minh các tỷ lệ cải thiện. Tái hiện hành vi semantic bằng model thật còn thiếu vì không được phép gọi provider.

## Bàn giao tích hợp

| Nhóm | Việc cần đối chiếu |
|---|---|
| T1 | Áp dụng chính sách yêu cầu hỗn hợp và câu trả lời chưa giải quyết vào prompt Baseline thuộc phạm vi T1; kiểm thử continuation và không tự bỏ yêu cầu. Baseline có action `unavailable` cho thiếu grounding, cần giữ phân biệt với REFUSE. |
| T3 | Đối chiếu Planner/Validator bảo toàn phần người dùng đồng ý tiếp tục cùng điều kiện gốc; không suy diễn rằng việc truyền intent bảo đảm SQL giữ đúng intent. |
| T0 | Kiểm tra liên kết reply với câu hỏi clarification đã phát: Proposed kiểm tra prefix và số interaction nhưng `_previous_board` không tự so sánh clarification mới với `terminal_message`. Xem xét thống nhất hành vi hết quota: Baseline FAILED, Proposed REFUSE. Các thay đổi lifecycle và contract thuộc T0/coordinator. |

Không có kênh liên lạc trực tiếp với T0/T1/T3 trong assignment; bảng là yêu cầu bàn giao, không phải xác nhận đã tích hợp. Không sửa generation, retrieval, runtime, metrics hay question types. Không xác minh live, database integration hoặc evaluator; cần kiểm chứng chất lượng hành vi bằng evaluation độc lập được cấp phép sau tích hợp.
