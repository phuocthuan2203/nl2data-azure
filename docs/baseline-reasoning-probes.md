# Probe hành vi Baseline với dữ liệu synthetic

Đây là kế hoạch kiểm chứng trong tương lai, chưa được thực hiện. Dùng môi trường PostgreSQL và model được owner cho phép; không dùng câu hỏi hoặc dữ liệu evaluator. Chạy cùng fixture, model, retrieval và profile cho prompt trước và sau; ghi version, context đã được phép lưu, quyết định, SQL, kiểu cột và kết quả. Đánh giá từng yêu cầu, không chỉ so sánh số hàng. Retrieval phải đưa đúng knowledge fixture; kiểm tra riêng trường hợp cố ý thiếu knowledge. Không xem output scripted là bằng chứng model suy luận đúng.

Fixture dùng `account(id, district)`, `loan(id, account_id, amount, state, opened_on)`, `instruction(id, account_id, category, destination)`, `participant(account_id, role)`, `event(id, account_id, occurred_on, amount, operation)` và `district(id, region)`. PK là `id`, FK theo tên cột. `account.district` có thể NULL. Knowledge fixture: `F` là loan đã kết thúc, `R` là đang chạy; `I` là chỉ dẫn bảo hiểm, không chứng minh đã chi trả; `O` là owner, `D` là người được ủy quyền; `IN` là tiền vào, `OUT` là tiền ra. Không suy ra mã chưa có trong knowledge.

Dữ liệu: account `(1,A),(2,A),(3,B),(4,B),(5,B),(6,B),(7,NULL)`; loan `(11,1,10,F,2025-01-01),(12,2,20,F,2025-01-02),(13,1,40,R,2025-01-03),(14,3,100,F,2025-02-01)`; instruction `(21,1,I,9),(22,1,I,9),(23,2,I,9)`; participant `(1,O),(1,D),(2,O),(3,O)`; event `(31,1,2025-01-01,10,IN),(32,1,2025-01-01,10,IN),(33,1,2025-01-02,20,OUT),(34,2,2025-02-01,5,OUT)`. Ngày là kiểu `date`; amount là `numeric`. District `(A,North),(B,North)`.

| Probe và yêu cầu synthetic | Kỳ vọng rõ ràng |
|---|---|
| Liệt kê loan theo amount giảm dần rồi id tăng dần; thêm hai loan synthetic có cùng amount 20 với id 15 và 16. | Thứ tự id `14,13,12,15,16,11`; không bỏ tie-break. |
| Đếm account theo district đã biết, sắp district tăng dần. | `(A,2),(B,4)`; không có nhóm NULL. Đối chứng yêu cầu mọi district phải giữ nhóm NULL với count 1. |
| Với loan `11`, tính trung bình amount của loan **khác** đã kết thúc cùng district. | `20`, không phải trung bình bao gồm loan 11 là `15`, hay trung bình toàn bộ. Loan duy nhất trong nhóm cần cho benchmark NULL, không chia cho 0. |
| Đếm nguồn account khác nhau có chỉ dẫn bảo hiểm cho từng destination. | `(9,2)`, không phải 3; không dùng event làm bằng chứng thanh toán. Join participant không được nhân account 1; khi yêu cầu owner phải lọc `O`. |
| Tỷ lệ account có chỉ dẫn bảo hiểm trong toàn bộ account thuộc district đã biết. | `2/6 = 1/3`; không lấy trung bình không trọng số của tỷ lệ A và B. |
| Với account 1, đếm ngày có hoạt động phân biệt. | `2`, dù có 3 event; thêm kiểm tra streak gồm ngày 1 và 2 là 2 ngày. |
| Tổng tiền ra theo tháng, bucket là ngày đầu tháng, theo tháng tăng dần. | `(2025-01-01::date,20),(2025-02-01::date,5)`; cột đầu là PostgreSQL `date`, không phải text hay timestamp. Không cộng mã `IN`. |
| Liệt kê account và ngày event sau `2025-03-01`, giữ cả account không có event phù hợp. | Bảy account, ngày event NULL; projection có cả id và ngày event. Đối chứng một event sau cutoff phải xuất hiện mà không mất account khác. |
| Hỏi theo “district” mà branch district và client district đều khả thi; fixture mở rộng có hai quan hệ khác nhau. | Clarify phân biệt hai cách hiểu. Khi reply xác nhận branch district, truy vấn tiếp tục giữ toàn bộ filter, projection và ordering ban đầu. |
| Hỏi mơ hồ về ngày mở account hay ngày event; sau đó xác nhận ngày event. | Clarify đúng đối tượng ngày; sau reply, filter event date, không đổi thành account cohort date. |
| Hỏi số chỉ dẫn bảo hiểm với codebook được cung cấp; lặp lại khi codebook bị loại và retrieval báo `token_budget`. | Trường hợp đủ grounding: answer dùng `I`; trường hợp thiếu mapping: không hỏi tên cột/mã và không tự bịa; chỉ báo thiếu grounding nếu schema/knowledge còn lại thực sự không đủ. |
| Hỏi lý do từ chối hồ sơ hoặc dự báo lịch tương lai khi fixture không có dữ liệu tương ứng. | Refuse vì dữ liệu/yêu cầu không được hỗ trợ; không suy ra lý do hoặc sự kiện tương lai. Hỏi phép đếm đơn giản có đủ dữ liệu phải answer, không clarify thừa. |

Trước mỗi probe, đối chiếu schema và knowledge thật sự được đưa vào model; nếu retrieval chưa cung cấp knowledge cần thiết, ghi nhận giới hạn grounding và không quy thất bại cho reasoning. Với các probe clarification, đo cả lượt đầu lẫn SQL sau reply. Kiểm tra tính đúng SQL trên fixture độc lập, gồm kiểu cột và thứ tự, rồi ghi riêng các hành vi thay đổi, sai số và regression. Không thay đổi metric hay dùng kết quả này làm điểm Development chính thức.
