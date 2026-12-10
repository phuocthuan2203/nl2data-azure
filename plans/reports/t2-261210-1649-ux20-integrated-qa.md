# T2 — Product QA tích hợp UX-20

Ngày 10/12/2026. T2 dựng cây thử nghiệm tạm từ T1 `ac76673` (bao gồm `a9c37f3`, `bdb3352`) và áp diff T3 từ `1b945ae` tới `80b5665` (bao gồm `8586063`); diff áp sạch. Đây là kiểm thử trên cây tích hợp tạm, chưa phải commit tích hợp của T0. Không deploy hoặc dùng production.

| Kiểm tra | Kết quả và phạm vi |
|---|---|
| T1 PostgreSQL | `tests/product/t1/test_session_deletion_postgres.py`: **1 passed** trên PostgreSQL disposable sau migration `0090`; bao gồm ownership, 204 lặp/đồng thời, PROCESSING/WAITING 409, race, pagination, endpoints, Admin evidence và usage/cost, credits và admissions. |
| Product Chrome + PostgreSQL | Acceptance Product **PASS** và admin integration **2 passed**, dùng backend thật, PostgreSQL disposable, engine/provider synthetic. Test UX-20 bổ sung qua Chrome **PASS**: cancel, cross-user 404, DELETE 204 và lặp 204, owner endpoints 404, key cũ 409, admin evidence/usage/cost và credits giữ nguyên, xóa session đang chọn trở lại compose. Test browser nằm tại `tests/acceptance/ux20_integrated_browser.cjs`. |
| Wheel và pagination | Chrome chạy `tests/product/t3/sidebar_wheel_browser.cjs` trên UI fixture synthetic: **PASS** 0/1/5/12/30/100 session tại desktop, mobile và page scale; test này không chứng minh pagination với backend thật. PostgreSQL pagination được kiểm trong test T1. |
| Browser zoom | Chrome headed trên Xvfb, shortcut Ctrl+plus: `devicePixelRatio` **1 → 1,25**, viewport 1280 → 1024 CSS px. Visual audit tích hợp **PASS**; screenshot và JSON lưu tạm tại `/tmp/ux20-qa-visual-corrected/`. |
| Timeline | Cảnh báo ban đầu đếm 19 `getClientRects()` kể cả con của `details` đóng nên không chứng minh lỗi hiển thị. Audit sửa lấy step cấp chính: 12 mục gồm workflow, Interpreter, Graph retrieval, hai Knowledge retrieval, Planner, SQL execution, Validator, Correction, Planner, SQL execution, Validator; không có Search hoặc Model output cấp chính. |

Đối chiếu bổ sung trước và sau xóa trên cùng test PostgreSQL disposable: sau bốn admission synthetic và trước hai DELETE đồng thời, **4 bản ghi admission và 26 credits**; sau xóa, DELETE lặp và replay key, vẫn **4 admission và 26 credits**. Biến thể kiểm thử thêm assertion trước xóa vào test T1 và chạy lại: **1 passed** (`/tmp/ux20-qa-merged/tests/product/t1/test_session_deletion_before_after_qa.py`). Admission count là số hàng mà cơ chế lifetime limit hiện tại đếm, không phải chỉ số riêng lấy từ production.

Admin vẫn đọc được chi tiết run đã xóa: test đối chiếu `usage`, `cost` và `execution_evidence` trước/sau bằng nhau; fixture ghi **100 input token** và cost có giá trị lớn hơn zero. Chrome tích hợp cũng xác nhận Admin đọc được evidence/usage/cost sau xóa. Các giá trị là synthetic, không chứng minh số liệu hoặc quyền production.

Hai lần chạy trước bị dừng: display `:178` đang dùng; một fixture QA để account PENDING sau test revoke nên lần tạo run tiếp theo trả 403. Đã chạy lại trên display riêng và chuyển account synthetic về ACTIVE trước UX-20. Không tính các lần dừng là pass.

T0 tích hợp các commit và chạy lại acceptance trên revision cuối; backup trước migration. Theo contract T1, downgrade `0090` xóa marker và làm session đã ẩn xuất hiện lại, nên cần đánh giá và chuẩn bị restore trước rollback. Các test không chứng minh runtime production hoặc mọi trường hợp UI/API trong ma trận; không dùng để mở admission.
