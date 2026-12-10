# T2 — Kiểm định lại Admin Elapsed

**PASS gate sửa lỗi Admin Elapsed** trên source thực thi `50c028ea7a99524141aaf4699b3ecaff88196e5f`. Commit `776358b884755cd0a4d244c2936da78e8b38a7fe` chỉ bổ sung tài liệu. Bản sửa thay một dòng product UI và dùng `execution_evidence.elapsed_seconds`; migration, engine, Usage summary và Time breakdown không đổi so với `2d04344`.

| Kiểm tra | Kết quả | Bằng chứng |
|---|---|---|
| Elapsed bao gồm clarification | PASS | Product backend/PostgreSQL/Chrome: Admin **5.11 s**, API elapsed **5.106909 s**, timestamp **5.107 s**, trong đó clarification wait **4.664805 s**. |
| Processing time | PASS | API và Admin Time breakdown cùng ghi **0.417647 s** processing, **0.024457 s** queue và **4.664805 s** clarification wait. Tổng bằng elapsed; processing không bao gồm thời gian chờ. |
| Usage summary và Time breakdown | PASS trong phạm vi kiểm | Cả hai engine có usage và các computed style được chọn khớp evidence `1c18866`; ba duration khớp API từng run. Source và phép tính không đổi. |
| Admin run details | PASS trong phạm vi ảnh hưởng | Hai test Admin PostgreSQL đạt; Chrome mở run detail, trace và SQL candidate, so sánh User/Admin, kiểm status và elapsed. Visual audit đạt tại zoom thật 125%. |
| Gate đã đạt trước | PASS kế thừa | Source diff chỉ thay Admin elapsed; giữ kết quả deletion, guard rollback 0090 và các gate liên quan trong [nghiệm thu trước](t2-261210-1700-final-product-qa.md). |

Runner sẵn có chạy source archive commit nêu trên, PostgreSQL disposable đã backup trước migration/data changes, backend/engine/ProductEvidenceModels thật, transport synthetic và Chrome headed; không paid inference. Chạy hai test admin PostgreSQL, product runner cho hai engine và visual audit đều đạt. Assertion trong runner được tăng cường để so sánh elapsed hiển thị với API/timestamp và đối chiếu processing/clarification trong Admin DOM. Bằng chứng `/tmp/t2-final-50c028e-artifacts/audit.json`, ảnh `admin-elapsed.png` cùng thư mục; kết quả Product `/tmp/t2-final-50c028e-qa.json`. Comparator toàn bộ cũ không phù hợp vì output mới có thêm trường `approval`; so sánh độc lập các phần baseline, proposed và pagination chung đạt chính xác.

**Khuyến nghị release:** gate QA cho thay đổi này đạt; không còn blocker Admin Elapsed hoặc rollback 0090 đã báo trước. Chưa thể xác nhận toàn bộ production release sẵn sàng chỉ từ lượt này: bằng chứng Research–Production parity data plane/live Search/graph còn thiếu theo [nghiệm thu trước](t2-261210-1509-final-product-acceptance.md), và Q03 qua User/Admin endpoint trên image mới chỉ có thể kiểm sau deploy. Cần T0 xác nhận các điều kiện production còn thiếu và thực hiện quy trình backup, rollback tương thích soft-delete và kiểm tra sau triển khai trước khi mở admission. Không deploy trong T2.
