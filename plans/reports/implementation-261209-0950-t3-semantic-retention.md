# T3: bảo toàn yêu cầu và kiểm chứng offline

## Kết quả và giới hạn

F05 được cải thiện một phần, chưa đạt bảo đảm tổng quát. Trước thay đổi, Planner không công bố inventory yêu cầu; Validator có thể bỏ sót một yêu cầu mà Planner đã nhận diện, trả ACCEPT với các assessment còn lại, và candidate được chọn. Inventory mới đi từ Planner đến Validator và qua correction; ACCEPT hoặc REVISE thiếu assessment cho một item gây lỗi Validator, không chọn kết quả. Validator vẫn phải tự lập inventory độc lập và có thể bổ sung yêu cầu. Inventory rỗng vẫn được đọc để tương thích board cũ; vì vậy không có bảo đảm inventory đầy đủ.

Một lỗi còn tái hiện: nếu Validator khẳng định sai rằng tất cả yêu cầu đều SUPPORTED, SQL sai vẫn được chọn. Test `test_scripted_false_supported_assessments_remain_an_unresolved_limit` thể hiện rõ điều này; không suy ra khả năng nhận diện ngữ nghĩa của LLM từ scripted substitute. Không thể chứng minh yêu cầu «không chấp nhận mọi candidate sai trọng yếu» chỉ từ cấu trúc hoặc kết quả thực thi. Cần nghiên cứu và xác minh độc lập ở mức hệ thống trước khi tuyên bố F05 hoàn tất; không dùng oracle trong decision path và không thay ngưỡng từ chối cơ học.

## Đường đi và bằng chứng

Question và clarification cùng intent, schema và knowledge được gửi Planner; Planner tạo SQL và inventory; candidate được thực thi; Validator nhận question, intent, schema, knowledge, SQL, execution preview và inventory để tự đánh giá; verdict liên kết candidate/result trước khi chọn. Inventory và feedback trước correction được giữ trong lượt hiện tại; event `plan` ghi inventory. Planner và Generator là cùng một agent trong kiến trúc hiện tại. Retrieval và interpretation thuộc T2/T4; phụ thuộc chất lượng và độ đầy đủ của chúng vẫn chưa được chứng minh. Runtime và shared evidence contract thuộc T0.

Fixture SQLite tự tạo có khách hàng và đơn hàng, expected rows chỉ dùng trong assertion. Năm candidate SQL chạy thành công nhưng sai lần lượt population, predicate, join, aggregation và ordering; với Validator substitute bỏ sót một item, cả năm đều bị chặn. Control đúng được chọn và trả đúng hai hàng theo thứ tự. Fixture không chứng minh rằng Validator thật sẽ phát hiện từng lỗi, hoặc rằng lỗi lịch sử có cùng nguyên nhân.

F06: substitute trả REVISE cho lỗi semantic, hoặc executor trả lỗi SQL; cả hai dẫn đến correction một lần, thực thi và kiểm tra candidate mới, chọn đúng result. Control đúng không correction. F08: kiểm tra `compose_result` dùng result đã chọn sau correction và preview chứa giá trị, cột và thứ tự tương ứng; không kiểm chứng mọi trường hợp diễn đạt, cắt preview hoặc delivery qua runtime thật.

## Kiểm thử và phụ thuộc

`pytest -q tests/proposed`: 92 passed, 15 skipped; các test live/provider và PostgreSQL không chạy. Không có paid inference, benchmark payload hay tài nguyên Azure. Kiểm thử là structural regression với substitute và SQLite, không phải đo chất lượng LLM live hay PostgreSQL production. Cần kiểm thử tích hợp bởi T0 và xem xét chất lượng interpretation/retrieval bởi T4/T2; cần đánh giá độc lập được phép trước mọi kết luận chất lượng semantic live.
