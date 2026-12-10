# T2 — Handoff UX cho T1, T3 và T0

**Cần xử lý trước acceptance.** Revision đối chiếu `df326787ccb640e0c94a0e2f9bdc61ab6992ff73`; bản trích xuất riêng, không sửa integration worktree. Chưa có phiên authenticated production cho agent; bằng chứng dưới là Chrome + backend/ProductEvidenceModels thật + PostgreSQL disposable, synthetic transport, không phải production screenshot. Đã xác nhận trang login production trả HTTP 200.

| ID | Owner | Severity | Tái hiện và kết quả |
|---|---|---|---|
| T2-UX-01 | T3 | Cao | Trong runner `UX_AUDIT=1`, tạo 12 run, mở workspace tại viewport 1280×800. 16 session được tải, scrollbar có thể dịch chuyển nhưng từng hàng bị ép thấp: tên bị cắt theo chiều dọc và engine/status không đọc được; xem `/tmp/t2-ux-audit-artifacts/sidebar-1280.png`. Mong đợi mỗi hàng đủ chiều cao để đọc tên và engine/status, cuộn tới được mọi session. Cần thử 12, 20+ và resize/zoom, không chỉ đo `scrollTop`. Ảnh mobile `/tmp/t2-ux-audit-artifacts/mobile.png` cũng cho thấy hàng bị cắt. |
| T2-UX-02 | T1 + T3 | Cao | Proposed correction thật, mở Trace → Planner → Component details: `Input: Unavailable`, `Output: Unavailable`, mặc dù `Model output` là span riêng có summary. Mong đợi component Planner gắn nội dung summary được ghi với invocation cùng parent và usage, không bịa dữ liệu; lịch sử không ghi thật phải ghi rõ unavailable. |
| T2-UX-03 | T1 | Cao | Cùng run Proposed, cả hai SQL execution SUCCESS và result được giao, nhưng API `candidates[*].sql` là null, Chrome SQL candidates hiển thị `Unavailable` hai lần. Source `app/product/evidence/presentation.py:65` và `:275` lọc bằng grammar `financial_guard` của aggregate cũ; các SQL hợp lệ Research không khớp. Mong đợi candidate SQL đã ghi được trình bày trong quyền disclosure được chấp nhận; không công bố literals nhạy cảm hoặc bypass ownership. |
| T2-UX-04 | T3 + T1 | Trung bình–cao | Trace correction có 18 bước gồm `model.invoke`, `product.model_summary`, lặp `retrieval`/`search.transport` và raw attempt; timeline chi tiết bị phân mảnh. Mong đợi luồng kiến trúc dễ đọc, giữ thứ tự và drill-down evidence có thật, không ẩn lỗi/attempt quan trọng. Cần soát hình thức với T2 sau tích hợp; con số 18 không tự chứng minh mức độ gây khó dùng. |

T2 đang tiếp tục audit User/Admin, xem screenshot và chạy lại sau khi T0 tích hợp. Artifact machine-readable: `/tmp/t2-ux-audit-artifacts/audit.json` chỉ chứa dữ liệu synthetic. Đây là handoff chung trong branch `product/t2`; T1/T3 đọc trực tiếp, không cần owner chuyển tiếp.

| ID | Owner | Severity | Tái hiện và kết quả |
|---|---|---|---|
| T2-UX-05 | T3 | Cao | Admin → Runs: header thứ tư là `Elapsed` nhưng dữ liệu trong ô là display name/email/ID của user, không phải thời gian (`app/web/static/product/admin-wireframe.js:232`). Mong đợi cột và giá trị đúng ngữ nghĩa. Chứng cứ tại `/tmp/t2-ux-audit-artifacts2/audit.json` (`admin.header`, `admin.cells`). |
| T2-UX-06 | T3 | Cao | Admin → Runs → View của run thành công → mở Execution evidence: chỉ có JSON kỹ thuật dày đặc, không có timeline/usage trình bày như User; badge `COMPLETED` lại màu đỏ lỗi. Xem `/tmp/t2-ux-audit-artifacts2/admin-run-detail.png`. Mong đợi trace vận hành dễ đọc và màu/trạng thái không gây hiểu nhầm; không làm mất dữ liệu. |

Đo mới cho T2-UX-01: 16/16 hàng tại 1280×800 bị cắt theo chiều dọc; button cao 28 px nhưng status nằm ngoài đáy button. Bằng chứng `/tmp/t2-ux-audit-artifacts2/audit.json`; kiểm tra `scrollWidth` đơn thuần không phát hiện lỗi này.

## Tái hiện độc lập

Trong branch T2, tạo archive source của revision cần kiểm vào một thư mục riêng, sau đó chạy `tests/acceptance/run_product_acceptance.sh` với `SOURCE_ROOT`, `PROJECT_PYTHON`, `ACCEPT_OUTPUT`, `UX_AUDIT=1` và `UX_AUDIT_OUTPUT` trỏ đến thư mục artifact mới. Runner cũ vẫn đạt trên `df32678`, nhưng visual audit trả exit 1 với sáu lỗi kể trên; đây là lý do không dùng số test pass làm kết luận UX. Dữ liệu và model transport đều synthetic. Script bổ sung tương tác reload/history, running, clarification/resume, refusal, credit, suspend/reactivate và settings. Ảnh `/tmp/t2-ux-audit-artifacts6/` chụp từ môi trường disposable.

Trang login production đã xem bằng Chrome ẩn danh (`/tmp/t2-prod-login.png`); workspace/asset production trả 401 nếu không có phiên. Chưa dùng hay yêu cầu cookie/token và chưa xác minh session thực. Chrome headful trong Xvfb đã nhận Ctrl+Plus: devicePixelRatio đổi từ 1 sang 1,25; ảnh `/tmp/t2-ux-audit-zoom4/zoom-control.png` xác nhận lỗi sidebar vẫn hiện ở zoom 125%. Đã kiểm các viewport 1280×800, 1024×640, 1440×900 và 390×844. Hai lần cấu hình Chrome headful ban đầu thất bại do tab/CDP chưa sẵn sàng; đã điều chỉnh fixture và chạy lại.

Trang login production còn được kiểm bằng click Chrome ẩn danh: nút Google chuyển sang `accounts.google.com`; không nhập hoặc đọc credential.

| ID | Owner | Severity | Tái hiện và kết quả |
|---|---|---|---|
| T2-UX-07 | T3 | Trung bình, cải thiện sau gate nếu không kịp | User run đang `PROCESSING` hoặc `Needs clarification` vẫn dùng badge xanh thành công giống `Answered`; text phân biệt nhưng màu gây nhiễu trạng thái đang xử lý/cần thao tác. Ảnh synthetic: `/tmp/t2-ux-audit-artifacts6/running.png` và `clarification.png`. |

Lượt QA trên `df32678` với wheel Chrome thật có `scrollTop` tăng 0 → 87,69 px, nhưng 16/16 hàng vẫn bị cắt theo chiều dọc; không kết luận mọi cấu hình đều không nhận wheel. Bản T3 đã commit `80b5665`, bản T1 `a9c37f3`; integration chưa có chúng tại thời điểm này nên chưa phải bằng chứng sau sửa. Handoff T3 nhắc kiểm thử UX-20 của T2; trong phiên audit này T2 chưa chạy test UX-20 và không dùng phát biểu đó làm bằng chứng.

## Kết quả preflight sau sửa, chưa phải revision tích hợp

Bản ghép tạm lấy backend T1 `ac76673` và patch `app/web` từ T3 `80b5665` trên base `df32678`: runner, hai test admin và visual audit đạt với model transport synthetic, ProductEvidenceModels, PostgreSQL và Chrome. Tại 1280×800, 16 session không bị cắt; wheel cuộn 384,6 px. Ở zoom Chrome 125% (devicePixelRatio 1 → 1,25), Planner hiển thị question, intent, knowledge, SQL output và usage; hai SQL candidate khớp giữa User/Admin của cùng run; Admin trace có cấu trúc, header User khớp dữ liệu và badge run thành công không dùng màu lỗi. Ảnh: `/tmp/t2-ux-preflight-admin/`.

Một lưu ý không chặn preflight: ở zoom 125%, nút View của bảng Admin Runs nằm ngoài vùng ngang ban đầu; wheel ngang đã đưa nút vào vùng nhìn thấy. Cần theo dõi khả năng phát hiện thanh cuộn khi bảng dài. Đây không phải kiểm chứng release: T0 chưa tích hợp các commit vào branch chung; sau tích hợp phải chạy lại cùng runner trên đúng SHA, xem screenshot và đối chiếu session production được phép nếu có.

Bản ghép tạm còn chứa thay đổi xóa session và migration riêng từ T1/T3; audit được giao không yêu cầu mở rộng phạm vi sang tính năng này, nên T2 không tuyên bố acceptance cho chức năng xóa hoặc rollback của nó.
