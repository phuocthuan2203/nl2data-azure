# Work Board

Chỉ phiên điều phối hoặc tích hợp được chỉ định cập nhật board. Nguồn phụ thuộc và acceptance là [kế hoạch triển khai](implementation-plan.md); quy trình và nghĩa trạng thái tại [hướng dẫn vận hành](README.md). Trạng thái dưới đây là snapshot khởi tạo, không phải bằng chứng triển khai.

## Chuẩn bị P4

| Hoạt động | Trạng thái | Bằng chứng hoặc việc còn lại |
|---|---|---|
| P4.1 Kế hoạch triển khai | Hoàn tất | Commit `bdd9646`; kế hoạch được chấp nhận. |
| P4.2 Operating model | Hoàn tất trong thay đổi này | Hướng dẫn, board, quy tắc và templates; commit ghi trong Git history. |
| P4.3 / P4.6 Kiểm chứng CLI | Chưa thực hiện | Kiểm chứng capability theo assignment tiếp theo; không giả định tự phục hồi. |
| Nhánh và worktree triển khai | Chưa thực hiện | Tạo `develop` và worktree theo assignment được phép sau. |

## Triển khai P5

Ready cho phép bắt đầu phần độc lập, không khẳng định live integration đã sẵn sàng. Chưa xác minh E1–E7; evaluator chỉ được dùng tài sản riêng sau E6. Không có worker được phân công.

| Work Item | Trạng thái | Worker | Branch / workspace | Bằng chứng | Blocker hoặc kiểm chứng còn lại |
|---|---|---|---|---|---|
| WP-00.1 | Ready | — | — | — | Kiểm tra môi trường cục bộ; chưa thực hiện scaffold. |
| WP-00.2 | Pending | — | — | — | Chờ Start: WP-00.1; tích hợp: —. Kiểm chứng E/live theo kế hoạch. |
| WP-01.1 | Pending | — | — | — | Chờ Start: WP-00.2; tích hợp: —. Kiểm chứng E/live theo kế hoạch. |
| WP-01.2 | Pending | — | — | — | Chờ Start: WP-00.2; tích hợp: WP-01.1. Kiểm chứng E/live theo kế hoạch. |
| WP-02.1 | Pending | — | — | — | Chờ Start: WP-00.2; tích hợp: —. Kiểm chứng E/live theo kế hoạch. |
| WP-02.2 | Pending | — | — | — | Chờ Start: WP-00.2; tích hợp: WP-01.1, WP-02.1. Kiểm chứng E/live theo kế hoạch. |
| WP-03.1 | Pending | — | — | — | Chờ Start: WP-00.1; tích hợp: —. Kiểm chứng E/live theo kế hoạch. |
| WP-03.2 | Pending | — | — | — | Chờ Start: WP-00.2; tích hợp: WP-03.1. Kiểm chứng E/live theo kế hoạch. |
| WP-04.1 | Pending | — | — | — | Chờ Start: WP-00.1; tích hợp: —. Kiểm chứng E/live theo kế hoạch. |
| WP-04.2 | Pending | — | — | — | Chờ Start: WP-00.2, WP-04.1; tích hợp: WP-02.1. Kiểm chứng E/live theo kế hoạch. |
| WP-05.1 | Pending | — | — | — | Chờ Start: WP-00.2; tích hợp: WP-02.1, WP-03.2, WP-04.2. Kiểm chứng E/live theo kế hoạch. |
| WP-05.2 | Pending | — | — | — | Chờ Start: WP-00.2, WP-05.1; tích hợp: WP-01.2, WP-02.2. Kiểm chứng E/live theo kế hoạch. |
| WP-06.1 | Pending | — | — | — | Chờ Start: WP-00.1, WP-04.1; tích hợp: —. Kiểm chứng E/live theo kế hoạch. |
| WP-06.2 | Pending | — | — | — | Chờ Start: WP-00.2, WP-06.1; tích hợp: —. Kiểm chứng E/live theo kế hoạch. |
| WP-06.3 | Pending | — | — | — | Chờ Start: WP-00.2, WP-06.1; tích hợp: WP-04.2, WP-06.2. Kiểm chứng E/live theo kế hoạch. |
| WP-07.1 | Pending | — | — | — | Chờ Start: WP-00.2; tích hợp: WP-02.1, WP-03.2. Kiểm chứng E/live theo kế hoạch. |
| WP-07.2 | Pending | — | — | — | Chờ Start: WP-00.2, WP-07.1; tích hợp: WP-02.2. Kiểm chứng E/live theo kế hoạch. |
| WP-07.3 | Pending | — | — | — | Chờ Start: WP-00.2, WP-07.1; tích hợp: WP-01.2, WP-05.2, WP-06.3, WP-07.2. Kiểm chứng E/live theo kế hoạch. |
| WP-08.1 | Pending | — | — | — | Chờ Start: WP-00.2; tích hợp: WP-01.2. Kiểm chứng E/live theo kế hoạch. |
| WP-08.2 | Pending | — | — | — | Chờ Start: WP-00.2; tích hợp: WP-02.2, WP-08.1. Kiểm chứng E/live theo kế hoạch. |
| WP-09.1 | Ready | — | — | — | Chỉ chuẩn bị synthetic; E6 và kiểm tra cách ly bắt buộc trước tài sản riêng và hoàn tất. |
| WP-09.2 | Pending | — | — | — | Chờ Start: WP-09.1, WP-00.2; tích hợp: WP-08.1. Kiểm chứng E/live theo kế hoạch. |
| WP-09.3 | Pending | — | — | — | Chờ Start: WP-09.2, WP-10.2; tích hợp: WP-10.3. Kiểm chứng E/live theo kế hoạch. |
| WP-09.4 | Pending | — | — | — | Chờ Start: WP-09.3; tích hợp: —. Kiểm chứng E/live theo kế hoạch. |
| WP-09.5 | Pending | — | — | — | Chờ Start: WP-09.4; tích hợp: —. Kiểm chứng E/live theo kế hoạch. |
| WP-10.1 | Pending | — | — | — | Chờ Start: WP-00.2; tích hợp: WP-01.1, WP-02.2, WP-03.2. Kiểm chứng E/live theo kế hoạch. |
| WP-10.2 | Pending | — | — | — | Chờ Start: WP-00.2; tích hợp: WP-01.2, WP-05.2, WP-08.2. Kiểm chứng E/live theo kế hoạch. |
| WP-10.3 | Pending | — | — | — | Chờ Start: WP-00.2; tích hợp: WP-06.3, WP-07.3, WP-08.2. Kiểm chứng E/live theo kế hoạch. |
| WP-10.4 | Pending | — | — | — | Chờ Start: WP-00.2; tích hợp: WP-10.2, WP-10.3. Kiểm chứng E/live theo kế hoạch. |
