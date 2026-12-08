# T3 — giới hạn kiểm tra kiểu output

Probe engineering cuối yêu cầu ngày đầu mỗi tháng ở kiểu `date`, nhưng không chỉ định alias hay vị trí của cột. Kết quả gồm nhiều cột; tên cột, thứ tự hoặc sự hiện diện của một cột thời gian không chứng minh cột nào tương ứng với yêu cầu. Kiểm tra deterministic hiện không can thiệp ở trường hợp này; Validator vẫn nhận câu hỏi, SQL và metadata để đánh giá, nhưng chưa có bảo đảm sẽ phát hiện sai kiểu. Test giữ rõ giới hạn này với alias, thứ tự và cột thời gian khác nhau.

Trường hợp câu yêu cầu khẳng định `The output column must be of type ...` và kết quả chỉ có một cột được kiểm tra bằng metadata mà không đoán alias. Nếu nhiều cột, loại không nhận biết hoặc các yêu cầu xung đột, kiểm tra không tự đưa ra kết luận. Việc ràng buộc tổng quát yêu cầu ngôn ngữ tự nhiên với cột kết quả cần contract có cấu trúc hoặc liên kết ngữ nghĩa đáng tin cậy; không thay shared contract trong task này.

Oracle date-type lịch sử đã bỏ ngoại lệ snapshot K002/K012 và không được dùng làm bằng chứng sai giá trị. Test ở đây chỉ kiểm tra contract kiểu và hành vi correction, không đánh giá giá trị probe hoặc độ chính xác model.
