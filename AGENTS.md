# Nguyên tắc vận hành dự án

- Đọc ngữ cảnh liên quan của dự án trước khi thực hiện công việc.
- Ưu tiên kết quả có thể thực thi và thiết kế đơn giản.
- Không kế thừa mã nguồn cũ hoặc chỉ dẫn lỗi thời; tái sử dụng các tài sản nghiên cứu đã xác minh.
- Bảo vệ tính công bằng của nghiên cứu và tính độc lập của evaluator. Không tiết lộ thông tin xác thực hoặc tài sản đánh giá riêng tư. Việc xác thực runtime hợp pháp và được cho phép không đồng nghĩa với tiết lộ thông tin xác thực.
- Không cấp phát hoặc sửa đổi tài nguyên Azure nếu chưa có sự cho phép hiện hành.
- Tự xử lý các vấn đề kỹ thuật thông thường. Chỉ hỏi chủ sở hữu về thay đổi có hệ quả đáng kể, trở ngại thực sự hoặc hành động vượt ngoài thẩm quyền được cấp.
- Trở ngại ảnh hưởng đến một hoạt động không được làm dừng các công việc khác đã được cho phép. Agent cần tự xử lý vấn đề thông thường và chỉ báo cáo trở ngại thực sự nằm ngoài thẩm quyền.
- Ghi lại các quyết định và bằng chứng quan trọng trong artifact dùng chung của repository.
- Tránh báo cáo trùng lặp và các thủ tục không cần thiết.

## Quy ước ngôn ngữ

- Toàn bộ tài liệu dự án, báo cáo, kế hoạch, quyết định thiết kế và nhật ký triển khai phải được viết bằng tiếng Việt.
- Giữ nguyên thuật ngữ kỹ thuật tiếng Anh khi việc dịch thuật làm mất tính chính xác hoặc gây khó hiểu.
- Mã nguồn, code comments, docstrings, định danh trong mã nguồn, tên file, tên thư mục và Git commit messages sử dụng tiếng Anh.
- Agent phải tuân thủ quy ước này khi tạo hoặc cập nhật artifact.

## Quy ước trình bày tài liệu

- Ưu tiên nội dung ngắn gọn, chính xác và trực quan.
- Sử dụng bảng khi cần so sánh hoặc tổng hợp thông tin.
- Sử dụng sơ đồ Mermaid khi mô tả kiến trúc, quan hệ,
  luồng xử lý và vòng đời đối tượng.
- Sơ đồ phải đúng cú pháp Mermaid và đúng ngữ nghĩa.
- Không tạo sơ đồ chỉ để lặp lại nội dung văn bản.
- Không lặp lại nội dung đã được đặc tả trong tài liệu khác;
  sử dụng liên kết tham chiếu đến tài liệu tương ứng.
- Phân biệt rõ yêu cầu, đề xuất, quyết định đã thống nhất
  và kết quả đã được kiểm chứng.

## Làm việc theo assignment

- Thực hiện assignment được giao; khi bắt đầu hoặc tiếp tục, đọc `.agent/assignment.md` và checkpoint nếu có, đối chiếu branch, Git state và bằng chứng thực tế trước khi tiếp tục item đủ điều kiện. Nếu chưa có assignment, dùng chỉ dẫn hiện hành của chủ sở hữu.
- Tự xử lý quyết định kỹ thuật thường lệ, kiểm thử, sửa lỗi và commit trong phạm vi được giao; tiếp tục việc độc lập khi một item bị chặn. Chuyển lên coordinator hoặc owner các thay đổi kiến trúc/contract chung, phương pháp nghiên cứu, phạm vi, quyền truy cập hoặc chi phí/cấp phát vượt thẩm quyền.
- Duy trì checkpoint theo sự kiện; chỉ phiên điều phối hoặc tích hợp được chỉ định cập nhật Work Board. Xem [hướng dẫn vận hành](project-control/README.md) và [kế hoạch triển khai](project-control/implementation-plan.md) để biết ranh giới, trạng thái và bằng chứng cần bàn giao.
- Chọn skill phù hợp và workflow ngắn nhất; theo dõi giới hạn quota, tài nguyên và quyền đã cấp. Không giả định khả năng CLI chưa được xác minh.
- Không lưu hoặc công bố credentials, secrets hay tài sản evaluator riêng trong bộ nhớ tác vụ, báo cáo hoặc Git. Duy trì session, context, storage và quyền evaluator cách ly thực tế; xác thực runtime được phép không đồng nghĩa với tiết lộ credential.
- Giao thay đổi bằng commit Conventional Commit có phạm vi, kèm bằng chứng kiểm thử và phần kiểm chứng còn thiếu; không hợp nhất việc chưa được xác minh. Không tự tạo hoặc thay đổi tài nguyên Azure.
