# T2 — Audit chất lượng UX Product

**Chưa đạt acceptance cuối; chưa khuyến nghị release tiếp.** Revision integration cuối được kiểm là `df326787ccb640e0c94a0e2f9bdc61ab6992ff73`. Production login được kiểm qua Chrome ẩn danh; workspace/evidence yêu cầu đăng nhập và không có phiên authenticated được phép trong runtime này. Do đó các lỗi dưới được tái hiện trên source tương ứng, backend/ProductEvidenceModels thật, PostgreSQL disposable và synthetic transport; không khẳng định đã đọc trace production.

| Mức | Lỗi có thể tái hiện | Phụ trách |
|---|---|---|
| Cao | Sidebar có 16 session: 16/16 hàng bị cắt chiều dọc, engine/status không đọc được ở 1280×800; wheel có di chuyển nhưng không khôi phục nội dung bị cắt. Cũng quan sát tại 125% và mobile. | T3 |
| Cao | Planner hiển thị Input/Output unavailable dù summary được ghi tại span con. | T1 + T3 |
| Cao | Hai SQL candidate thành công đều hiển thị Unavailable: projection lọc SQL Research theo grammar aggregate cũ. | T1 |
| Cao | Admin Runs đặt tên cột `Elapsed` nhưng điền user; run thành công dùng badge đỏ. | T3 |
| Cao | Admin Execution evidence chỉ là JSON kỹ thuật; không có trình bày trace nhất quán với User. | T3 + T1 |
| Trung bình–cao | Timeline correction hiển thị 18 bước, gồm nhiều span Search, model invocation và summary ở cấp chính, gây phân mảnh luồng. | T3 + T1 |
| Trung bình, không chặn nếu được chấp nhận | Badge User cho PROCESSING và Needs clarification cùng màu xanh thành công như Answered. | T3 |

Các bước, expected/actual, ảnh và điểm liên quan ở [handoff chung](t2-261210-1633-product-ux-handoff.md); commit `760d748` và `9020575` cho T1/T3/T0 đọc trực tiếp. Bộ acceptance cũ vẫn báo PASS trên source có các lỗi này; visual audit mới trả FAIL, đo kích thước hàng và wheel thật, đối chiếu dữ liệu API/DOM thay vì chỉ tìm phần tử.

## Hành trình đã tương tác

- **Production:** trang login 200, nút Google chuyển sang `accounts.google.com`; không nhập hay đọc credential. `/product/user` và asset có bảo vệ trả 401 khi ẩn danh. Không có bằng chứng production authenticated hoặc inference mới.
- **User disposable:** pending, approve/revoke; suspended/active; chọn engine, submit, trạng thái đang chạy, answer/results, pagination/View all, clarification và resume, refusal, failure, correction/retry, trace, SQL candidate, usage, history, reload/reopen, account/credits. Một số nhánh lỗi dùng fixture synthetic; không thay bằng chứng đã kiểm trên production.
- **Admin disposable:** overview, users, approve/revoke, suspend/reactivate, Runs/detail/evidence, Usage, Settings, thay credit và admission/concurrency limit qua UI. Không thay đổi data production.
- **Giao diện:** xem ảnh tại 1280×800, 1024×640, 1440×900 và 390×844; Chrome headful/Xvfb áp dụng zoom thật 100% → 125% (DPR 1 → 1,25). Kiểm mouse wheel, tình trạng cắt chữ, responsive và màu trạng thái. Không có đánh giá toàn diện screen reader hoặc Google login authenticated.

## Preflight sửa lỗi và việc còn lại

Bản ghép **tạm, không phải integration commit** gồm T1 `ac76673` và patch frontend T3 `80b5665` đạt runner và visual audit: 16 session không cắt và wheel cuộn; Planner có input/output và usage; SQL candidate giống nhau giữa User/Admin của cùng run; Admin trace có cấu trúc, header và badge đúng. Usage/Time styles được chọn, scalar result và pagination khớp evidence T2 trước đó. Ở 125%, nút View của bảng Admin nằm ngoài vùng ngang ban đầu nhưng wheel ngang đưa được vào vùng nhìn thấy; khả năng nhận biết thanh cuộn là lưu ý UX còn lại.

Bản ghép tạm có tính năng xóa session từ công việc khác; không được yêu cầu trong audit này và chưa được T2 nghiệm thu. T0 chưa tích hợp các bản sửa tại thời điểm chốt. Sau khi T0 tạo commit tích hợp, chạy lại runner với `UX_AUDIT=1 UX_REAL_ZOOM=1`, kiểm ảnh và regression trên đúng SHA; không dùng preflight làm kết luận cuối. Cần một phiên production được phép để kiểm các run thật nếu có; không yêu cầu owner trích xuất log, token hay cookie. Không deploy, không inference trả phí, không thay Research assets hoặc integration worktree. Container, Chrome và Xvfb do phiên tạo đã dọn.
