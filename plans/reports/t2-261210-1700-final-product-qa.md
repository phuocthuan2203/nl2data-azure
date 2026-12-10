# T2 — Nghiệm thu Product cuối

**NO-GO:** Admin hiển thị processing time dưới nhãn `Elapsed`, bỏ qua thời gian chờ clarification đã ghi. Đây là lỗi số liệu quản trị có thể gây hiểu sai, không phải đề xuất chỉnh trang trí. Commit thực thi kiểm tra: `2d04344bb5e42be8a235aabcae918359f9af2b1a`; `13ae8ad` chỉ thay tài liệu. Không deploy.

## Acceptance

| Gate | Kết quả | Bằng chứng và giới hạn |
|---|---|---|
| Sidebar: wheel, tiêu đề/status, tải thêm | PASS | Chrome tương tác wheel; 21 session thực persisted, tải 20+1; không cắt hàng. |
| Timeline, component input/output, SQL persisted | PASS | Backend, PostgreSQL và Chrome: trace theo component; Planner có nội dung; SQL candidate cùng run khớp User/Admin. |
| Multi-row answer, outcome navigation | PASS | Kết quả nhiều dòng và thao tác tới event của SQL failure thực qua backend synthetic. |
| Trace User/Admin | PASS | Cùng evidence của run đã ghi được trình bày có cấu trúc trên hai màn hình. |
| Admin elapsed | FAIL — release blocker | Proposed clarification: Admin `Elapsed 0.333133 s` bằng processing; API ghi thêm `clarification_wait_seconds 4.683449`, timestamp từ tạo tới hoàn thành khoảng 5.03 s. [Handoff và cách tái hiện](t2-261210-1654-admin-elapsed.md); ảnh `/tmp/t2-final-2d04344-artifacts/admin-elapsed.png`, số liệu `audit.json` cùng thư mục. |
| Session deletion, confirmation và ownership | PASS | Cancel; xóa session đang chọn/khác; owner endpoint 404 sau xóa, user khác 404, DELETE lặp 204, replay key 409. |
| Deletion accounting | PASS | Admin evidence/usage/cost, credits và admissions được giữ; test PostgreSQL có so sánh trước/sau. |
| Reload và historical session | PASS | Mở lại session cũ; session đã xóa không xuất hiện sau reload. |
| Viewport và zoom | PASS trong phạm vi kiểm | Chrome headed, zoom 100% và 125% thực; ảnh desktop/mobile đã được xem. Ở 125%, bảng Admin cần cuộn ngang để tới View. |
| Migration và rollback 0090 | PASS, fail-closed | Trên PostgreSQL disposable đã backup: downgrade khi không có marker rồi upgrade thành công; khi có marker, downgrade bị chặn, schema vẫn 0090 và 3/3 marker còn nguyên; 2 test PostgreSQL focused đạt. Rollback sang binary không hiểu marker không được phép khi còn session đã xóa. |

## Regression

UX-01–09, Results, pagination/View all, Usage summary và Time breakdown đạt trong runner và phép so sánh style/value được chọn với bằng chứng trước; không khẳng định so sánh pixel-perfect mọi viewport. Bằng chứng và phạm vi UX-01–09, model input/output/purpose/usage, legitimate unavailable và private sentinel ở [nghiệm thu trước](t2-261210-1420-final-ux-acceptance.md). Kiểm thử hiện tại có chạy lại Product backend và Chrome trên source cuối; hai test admin PostgreSQL đạt. Approval, ownership, credits, Admin và hai engine dùng bằng chứng kiểm thử trước cùng các kiểm tra bị ảnh hưởng ở lượt này: [ma trận approval](t2-261210-1509-final-product-acceptance.md).

Phần UX trên `6741501cc6e0467bab81f66c22cbd9f3b874b091` được dùng lại vì diff đến `2d04344` chỉ gồm migration 0090 và test migration; riêng guard được chạy trực tiếp trên `2d04344`. Runner cuối trên `2d04344`: product và UX-20 PASS, visual audit FAIL do Admin elapsed. Dùng actual product backend/engines/ProductEvidenceModels, PostgreSQL disposable, synthetic transport và Chrome; không dùng paid inference. Các file acceptance đã được mở rộng trong hạ tầng sẵn có; không sửa production worktree.

## Giới hạn và phân loại khác

- **Không chặn:** badge User cho một số trạng thái không thành công dùng màu xanh; text vẫn hiển thị trạng thái. Cần cải thiện tính nhất quán trạng thái.
- **Cải thiện tương lai:** làm rõ khả năng cuộn ngang bảng Admin ở 125%; điều khiển View vẫn tới được.
- Không có phiên Google/Easy Auth production authenticated; identity là synthetic. T0 kiểm tra metadata production cho hai run và projection trên evidence đã lưu, nhưng chưa kiểm User/Admin endpoint live trên image mới. Bằng chứng này không tự chứng minh toàn bộ Research–Production parity data plane/live Search/graph còn thiếu trong [báo cáo trước](t2-261210-1509-final-product-acceptance.md).
- Khi có marker, cần binary tương thích schema 0090 và enforcement soft-delete hoặc kế hoạch xử lý được phê duyệt; không xóa marker để ép downgrade. Backup và kiểm restore mới ngay trước thay đổi production theo handoff T0.

Đề nghị T0/T3 sửa nhãn hoặc phép tính Admin Elapsed, sau đó T2 chạy lại hành trình clarification và regression liên quan trên commit tích hợp mới. Không tuyên bố READY FOR RELEASE cho commit này.
