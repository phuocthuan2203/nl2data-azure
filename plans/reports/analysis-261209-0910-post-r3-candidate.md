# Phân tích sau R3: trạng thái chưa sẵn sàng acceptance

Trạng thái tại thời điểm ghi; đã được cập nhật bởi [bàn giao candidate](final-261209-0915-post-r3-candidate.md).

**Quyết định: NO-GO.** Thay đổi deadline mới chỉ được kiểm thử cục bộ một phần; chưa có candidate đã xác minh, revision bàn giao, số đo trước/sau có kiểm soát hay bằng chứng end-to-end với provider trễ và correction. Không triển khai hoặc chạy acceptance ở trạng thái này.

## Bằng chứng và ưu tiên

| Ưu tiên | Phát hiện và tác động | Hướng xử lý và giới hạn |
|---|---|---|
| 1 | Diagnostic mới nhất: graph retrieval 40,369 giây, 100 graph call thành công, tổng thời gian transport 23,528 giây; sau đó model timeout và run FAILED ở 59,525 giây. Đây là bằng chứng deadline 60 giây không đủ cho run này, không chứng minh 120 giây đủ cho mọi run. | Profile evaluation version 2 đặt 120 giây chung cho hai engine, giữ model tối đa 30 giây/attempt, tối đa hai attempt, Search 30 giây/request và SQL 20 giây. Tăng deadline có thể tăng latency và chi phí; cần đo full workflow với provider trễ và correction. |
| 2 | Graph hiện có cache vertex và traversal trong từng retrieval, nhưng các cache miss được chờ tuần tự; 100 call không có lỗi transport. | Batching hoặc concurrency có giới hạn có thể giảm latency, nhưng cần chứng minh tương đương thứ tự, giới hạn call, truncation, dependency và coverage trên Cosmos. Chưa thay đổi vì chưa có bằng chứng đó. |
| 3 | Search dùng `urllib`, không có connection pool hay retry trong transport runtime; credential được lấy cho mỗi request. Diagnostic Search trực tiếp 6/6 thành công, nhưng một diagnostic workflow trước đó ghi lỗi Search. | Xác định retryable status, deadline, cancellation và concurrency trước khi thêm retry hoặc pooling; không bỏ request lỗi. Chưa xác nhận nguyên nhân lỗi hoặc cải thiện transport. |
| 4 | Số knowledge need chưa có giới hạn cố định; mỗi need có thể tạo hai Search/embedding, correction có thể truy xuất thêm. R3 ghi 193 embedding invocation cho Proposed. | Đây là rủi ro chi phí và latency; không cắt need hoặc thay query vì ảnh hưởng coverage và comparability. Phải đo và đánh giá chính sách với owner nếu cần thay đổi semantics. |
| 5 | Model retry chia thời gian còn lại cho số attempt; cancellation có thể để invocation không hoàn chỉnh. Summary đánh dấu token/cost chưa biết khi evidence thiếu. | Không suy đoán usage hoặc coi failure là refusal. Kiểm thử hủy và ghi evidence trên PostgreSQL đồng thời vẫn còn thiếu. |

Baseline thực hiện retrieval, một quyết định model, SQL rồi tạo response; Proposed thực hiện interpretation, graph retrieval, planning, SQL, validation và tối đa hai correction. Code phân biệt clarification/refusal với lỗi kỹ thuật và chỉ giao kết quả SQL hoàn chỉnh, được chọn; các kiểm thử synthetic có sẵn không chứng minh độ đúng ngữ nghĩa trên câu hỏi đánh giá. Không suy luận lỗi theo từng câu hỏi từ aggregate R3. R3 thuộc revision cũ và giữ nguyên như bằng chứng lịch sử.

## Thay đổi đang chuẩn bị

- `app/main.py`: evaluation version 2, deadline 120 giây mỗi processing segment; profile khác vẫn 60 giây.
- `docs/01-shared-contracts.md`: ghi cấu hình và yêu cầu evaluator chờ lâu hơn 120 giây mỗi segment cộng queue, giao tiếp và lưu evidence; WAITING tính riêng.
- `tests/test_runtime_profile.py`: xác nhận profile chung cho cả engine, version, deadline và timeout model/SQL.

Không đổi prompt, query Search, graph traversal, SQL, validator hoặc evaluator. Không thực hiện inference trả phí, thay runtime đang chạy, Azure hoặc dữ liệu benchmark.

## Kiểm chứng

- Full suite offline với môi trường rỗng, ngoài sandbox gây treo thread: 227 passed, 35 skipped, 2 cảnh báo deprecation. Profile mới: 1 passed. Ruff và `git diff --check` đạt.
- PostgreSQL và full-system: 13 skipped vì fixture PostgreSQL chuyên dụng chưa cấu hình. Không xác nhận persistence đồng thời hoặc workflow HTTP end-to-end.
- Lượt full suite ban đầu bị chủ động ngắt; các lượt giới hạn 20/45 giây trong sandbox kết thúc timeout. Một chương trình `asyncio.to_thread` tối thiểu cũng treo trong sandbox và hoàn thành ngoài sandbox; suite sau đó chạy đạt như trên, không dùng credential hoặc cấu hình database. Chưa đo hiệu năng trước/sau có kiểm soát.

## Fingerprint và bàn giao

HEAD đang là `9b9c37abde4048bcc3110669f5f58ea2805534f9`; thay đổi chưa commit nên đây không phải candidate revision. Source fingerprint của workspace hiện tại: `736f6e949e69411148f2fc34155f134280c85723526d843a2d39a8a21d195adb`. Prompt fingerprint tổng hai engine: `ed0861286097b5323776a06a8f117b84aec0162be79176620c541af57a9e4213`. Revision runtime do owner cung cấp để rollback: `047364cc41e507f1914233dbfc4b65c789e432b3`; chưa xác minh fingerprint runtime qua process.

Quy trình triển khai và rollback hiện hành nằm tại [hướng dẫn owner](../../docs/verification/final-development-deployment.md), nhưng chưa thể đưa lệnh triển khai candidate chính xác vì chưa có revision đã kiểm chứng. Owner không nên freeze hoặc chạy acceptance. Bước tiếp theo: engineering xử lý các test bị treo, chạy PostgreSQL synthetic và delayed-provider end-to-end, hoàn tất phân tích và tối ưu graph/Search có chứng minh tương đương, đo trước/sau và chỉ sau đó tạo revision cùng lệnh owner chính xác. Không yêu cầu thêm inference để làm các bước offline này.
