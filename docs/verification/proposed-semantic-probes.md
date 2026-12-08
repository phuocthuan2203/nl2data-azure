# Probe semantic cho Proposed

Các probe dưới đây là kế hoạch, chưa chạy. Chỉ thực hiện khi owner cấp phép inference và runtime phù hợp; dùng schema, codebook và dữ liệu synthetic, không dùng benchmark hay evaluator-private. Dùng cùng cấu hình và ngân sách trước/sau, giữ nguyên quota correction. Ghi version, prompt hash, candidate, input context an toàn, assessment, feedback, kết quả độc lập, usage và processing latency. Không dùng verdict Validator làm oracle.

| Fixture synthetic | Candidate sai cần thử | Oracle độc lập và điều kiện đạt |
|---|---|---|
| Codebook hướng vào/ra; một tài khoản đích NULL | Đảo mã hướng hoặc bỏ `IS NOT NULL` | So sánh tập ID với kết quả tính tay; REVISE nêu mapping và điều kiện cụ thể; candidate sửa đúng cả hai. |
| Địa bàn có nhiều quận cùng vùng | Group theo tên quận thay vì vùng | So sánh nhóm và tổng với bảng kỳ vọng; kiểm tra cả NULL và thứ tự được yêu cầu. |
| Ba khoản vay cùng địa bàn, giá trị khác nhau | Trung bình peer chứa chính đối tượng | Tính leave-one-out độc lập cho từng dòng, kể cả giá trị benchmark; kiểm tra một cohort chỉ có một thành viên. |
| Tổng theo tháng có event date và account date khác nhau | Bucket timestamp hoặc dùng ngày cohort thay ngày event | Kiểm tra tên, thứ tự và kiểu cột date cùng giá trị trên ranh giới tháng. |
| Số đo gồm NULL, 0 và giá trị hợp lệ | Đồng nhất NULL với 0 | So sánh cả predicate và output; giữ các bộ lọc khác. |
| Hai dòng cùng giá trị xếp hạng | Bỏ thứ tự phụ theo ID | Kiểm tra thứ tự ổn định với tie và một kết quả đơn. |
| Các nhóm có mẫu số khác nhau | Trung bình tỷ lệ nhóm thay tỷ lệ gộp | Tính tử và mẫu toàn tập độc lập; kiểm tra mẫu số bằng 0. |
| Clarification xác định cohort, còn yêu cầu sắp xếp | Candidate sửa cohort nhưng bỏ sort | Xác nhận history tới Planner và Validator; correction phải giữ cả hai requirement. |

Với mỗi probe, chạy candidate đúng làm đối chứng để phát hiện false rejection; chạy candidate sai qua Validator độc lập, sau đó cho Planner correction trong quota hiện có và kiểm tra lại candidate bằng oracle synthetic. Kiểm tra riêng case dependency cũ + mới vượt union budget: từng nhóm vừa budget, cần chọn nhóm mới cùng dependency, công bố coverage bị thiếu và không ghép dependency không đầy đủ. Thử cùng intent label nhưng clarification thay scope để xác nhận retrieval nhận history mới. Ghi riêng timeout, parsing failure và verdict semantic. Một kết quả model ACCEPT không được coi là bằng chứng đúng; nếu Validator bỏ sót lỗi, báo false acceptance và giữ nguyên bằng chứng.
