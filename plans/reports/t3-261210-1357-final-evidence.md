# T3 — Tích hợp contract evidence cuối

UI đọc contract T1 `2050e36` và `5c74d45`: queries đã ghi, knowledge retrieved/selected với title, statement, score, rank và source; graph knowledge edges; model input fields, knowledge IDs được đưa vào input, decision, public SQL và requirement counts. Usage được liên kết với component bằng `span_id` thực. Dữ liệu thiếu không được suy diễn; không render provenance JSON. Usage summary và Time breakdown giữ nguyên tính toán và trình bày.

Chrome headless kiểm thử hai engine với evidence giả lập theo cấu trúc contract, trace dài/ngắn, chi tiết, graph, model usage, giá nhỏ, pagination, modal và mobile. Kiểm thử UI: 5 đạt; kiểm thử projection T1: 11 đạt. Chưa kiểm thử Chrome với evidence đã persist trong backend tích hợp/PostgreSQL; T0 cần thực hiện gate này trước phát hành theo contract T1. Không có truy cập production evidence.

Tích hợp cần cả hai commit T1 và chuỗi commit T3 đến commit này; nhánh T3 phân kỳ integration ở cost attempt nên T0 cần giải quyết cherry-pick và giữ các thay đổi đã tích hợp. Không deploy.
