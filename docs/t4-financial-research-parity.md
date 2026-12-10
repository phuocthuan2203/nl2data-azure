# T4 — parity Financial giữa Research và Production

Owner quyết định thay bề mặt aggregate cố định bằng đầy đủ khả năng truy vấn Research. Đây là implementation và kiểm chứng **cục bộ**; chưa cấp quyền hay triển khai lên Production. Kết quả đối chiếu live ngày 10/12/2026 dựa trên catalog và hash, không in bản ghi hoặc credentials.

## Đối chiếu thực tế

| Thành phần | Research | Production trước thay đổi |
|---|---|---|
| Dataset | Snapshot BIRD Financial, tám bảng `account`, `card`, `client`, `disp`, `district`, `loan`, `order`, `trans`; 1.079.680 dòng. | Đọc trực tiếp qua Entra admin, hash và số dòng từng bảng khớp chính xác manifest của Research. Không cần import lại hay thay dữ liệu. |
| Schema và quan hệ | 55 cột; 8 primary key, 8 foreign key và 8 index. | 55 cột khớp tên, thứ tự, kiểu, nullability và default; 16 định nghĩa constraint và 8 định nghĩa index khớp. Có thêm bốn materialized view `public_financial`; giữ nguyên. |
| Financial runtime | Role chỉ đọc tám bảng gốc. | `nl2data-financial-mi` không có SELECT bảng/cột gốc; không có quyền ghi bảng, ownership, membership hoặc quyền quản trị quan sát được. Có USAGE `public`, không có CREATE hoặc TEMP. |
| SQL | `PostgresSqlExecutor`, một SELECT, read-only transaction, parser và function allowlist, timeout/result limits. | Cùng executor nhưng bọc thêm `PublicFinancialExecutor`, chỉ cho bốn ô cố định; product-only check còn từ chối role có quyền SELECT bảng gốc. |
| Schema cho engine | Schema tám bảng từ `data/financial/schema/schema.sql`. | Chỉ nhận schema bốn aggregate tại `tools/financial/public/schema.sql`. |
| Business knowledge | Retrieval và schema Research theo configuration hiện hành. | Search/graph dùng các cấu hình đã tích hợp, chưa bị code parity này thay đổi. T0/T2 đã xác minh graph retrieval contract; payload graph từng lệch 12 knowledge ID, nên chưa khẳng định từng nội dung knowledge live giống hệt Research. |
| Database isolation | Tùy Research runtime. | Đối chiếu live: `azure-experiment-api-mi` CONNECT product, không CONNECT Financial; `nl2data-financial-mi` CONNECT Financial, không CONNECT product. |

Thay đổi code tại nhánh T4 bỏ wrapper và product-only raw SELECT prohibition, cấp cùng schema và cùng executor cho Baseline và Proposed; giữ nguyên parser, function allowlist, giới hạn runtime và read-only transaction của Research. Không sửa engine Research, dataset, knowledge asset I1, UI hoặc quyền identity. Search/graph và business knowledge tiếp tục dùng cùng đường tích hợp hiện hữu; không giả định payload graph đã đồng nhất.

## Migration cho T0 và phối hợp T1

1. Phối hợp T1 xác minh live lại tên principal `nl2data-financial-mi`, quyền CONNECT tách database, owner/membership và thay đổi đồng thời tại `app/main.py`/evidence. Worktree T1 đang có thay đổi chưa commit; không ghi đè. Xác nhận T0 là người tích hợp và chọn access-level policy cho truy cập record-level trước khi công bố rộng. T4 không có kênh T1 đang hoạt động trong phiên này; đây là yêu cầu bàn giao, **chưa phải xác nhận T1**.
2. T0 tích hợp commit T4 lên revision product hiện hành, giữ toàn bộ UI/evidence đã duyệt. Xác minh cả hai engine nhận schema gốc, business knowledge và cùng executor; giữ dedicated Financial MI, app DB isolation và firewall hiện tại. Không bật/tắt admission trong migration này. Vì product có thể đang mở admission, phối hợp cửa sổ release và chính sách quyền truy cập trước khi image parity có traffic: sau thay đổi, query hợp lệ có thể trả bản ghi cá nhân vào result/evidence theo contract hiện tại.
3. Chạy bằng principal quản trị được ủy quyền trên **Financial database đã xác nhận**. Trước mọi thay đổi, backup đầy đủ, kiểm archive và khả năng restore theo quy trình của T0; ghi trạng thái ACL role/schema/table hiện tại, đảm bảo tám bảng và hash khớp manifest, không có concurrent ACL change. Script từ chối nếu role đã có raw SELECT, quyền ghi, ownership, membership, CREATE hoặc thiếu USAGE trên schema `public`; cần điều tra thay vì bỏ qua preflight. Không cấp `USAGE` mới vì role hiện có quyền này qua `PUBLIC`.
4. Trong môi trường kết nối PostgreSQL an toàn dùng Entra/TLS `verify-full`, database `financial`, không đưa credential vào command line/log, chạy:

```bash
pg_dump -Fc -f "$BACKUP_FILE"
pg_restore --list "$BACKUP_FILE" > /dev/null
psql -X -v ON_ERROR_STOP=1 -v runtime_role=nl2data-financial-mi -f tools/financial/parity/grant-readonly.sql
```

`PGHOST`, `PGDATABASE`, `PGUSER`, TLS/CA và token phải được cung cấp bằng quy trình hiện hành không in secret. Script chỉ `GRANT SELECT` trực tiếp trên đúng tám bảng `public`, transaction atomic; không sửa CONNECT, ownership, membership, schema, `PUBLIC`, data hoặc firewall. Không xóa bốn aggregate view. Trước image mới, product cũ vẫn bị wrapper aggregate chặn.
5. Sau grant, T1 xác minh bằng token Financial MI thực: `SELECT` tám bảng, JOIN/GROUP BY/filter/subquery, đếm transaction theo năm và phân bố loan theo status, SELECT không làm thay đổi dữ liệu; kiểm role không có write/ownership/admin/membership và không CONNECT product DB, Product MI không CONNECT Financial. Không in dữ liệu cá nhân. T0 deploy image tích hợp; xác minh health, UI, hai engine và các quyền/access-level đã chọn. Không dùng paid inference trong kiểm thử này. Nối lại theo retry/rollout lock hiện hành.

## Rollback

Giữ lại digest/revision product cũ, backup và inventory ACL. Nếu rollback sau triển khai, T0 trước tiên đưa traffic về image aggregate cũ và xác nhận wrapper active/health; sau đó backup Financial và kiểm xác nhận không có thay đổi ACL đồng thời hoặc grant mới cần giữ. Kết nối như trên và chạy:

```bash
pg_dump -Fc -f "$ROLLBACK_BACKUP_FILE"
pg_restore --list "$ROLLBACK_BACKUP_FILE" > /dev/null
psql -X -v ON_ERROR_STOP=1 -v runtime_role=nl2data-financial-mi -f tools/financial/parity/rollback-readonly.sql
```

Script chỉ thu hồi direct SELECT trên tám bảng đã cấp bởi migration, giữ aggregate view, CONNECT, schema, identity và hai database nguyên vẹn. Xác minh Financial MI không SELECT raw, vẫn SELECT aggregate, không write/ownership/membership; kiểm product health và isolation. Nếu ACL đã đổi sau grant, dừng và đối chiếu inventory thay vì thu hồi quyền của consumer khác. Restore backup chỉ theo quy trình được phê duyệt nếu thực sự cần; không tự thay dữ liệu hoặc firewall.

## Kiểm chứng cục bộ

- Image Research snapshot theo digest được restore vào PostgreSQL dùng một lần; verifier kiểm đủ tám hash và 1.079.680 dòng. Dựng trạng thái permission Production bằng script D06 sau backup; backup trước grant, rollback và regrant; archive được kiểm danh mục. Grant, rollback, regrant và preflight từ chối cấp lặp đạt. Rollback xác nhận mất raw SELECT và giữ aggregate SELECT.
- 142 test đạt, 16 skip, một cảnh báo deprecation: contract hai engine với model scripted và PostgreSQL thật, transaction count theo năm, loan theo status, JOIN, filter, EXISTS/subquery, parser safety, executor và bộ Baseline/Proposed liên quan. Hai engine được xác nhận nhận cùng schema và executor. Một test ban đầu không đạt do fixture thiếu version metadata `gremlinpython`; mock metadata fixture rồi chạy lại đạt. Không dùng paid inference. Không coi 16 test skip là đạt.
- Production data, ACL, firewall và Azure resources không bị thay đổi bởi công việc này; live queries chỉ đọc.

## Điều kiện công bố và disclosure

[Hướng dẫn PKDD’99 Financial được lưu bản sao](https://raw.githubusercontent.com/ldaniel/Predictive-Analytics/master/enunciation/PKDD%2799%C2%A0Discovery%C2%A0Challenge.pdf) mô tả các bảng ngân hàng và quan hệ, gồm ngày sinh được mã hóa, tài khoản, giao dịch và khoản vay. Các công bố nghiên cứu mô tả đây là dataset ngân hàng Séc được anonymize; một [luận án](https://kluedo.ub.rptu.de/frontdoor/deliver/index/docId/5842/file/Reinhard%2BMunz%2BPhD%2BThesis.pdf#page=111) lưu ý tên bị bỏ và địa chỉ chỉ tới district, đồng thời nêu rủi ro liên kết lại; đây là mô tả của tác giả, không phải xác nhận kỹ thuật đầy đủ từ nguồn gốc. Một số nguồn khác mô tả dữ liệu là artificial; chưa xác minh được toàn bộ cách tạo hoặc biến đổi từ nguồn gốc.

[BIRD Mini-Dev dataset card](https://huggingface.co/datasets/birdsql/bird_mini_dev) ghi nhãn CC BY-SA 4.0; [điều kiện CC BY-SA](https://creativecommons.org/licenses/by-sa/4.0/) yêu cầu attribution và share-alike khi áp dụng. Nhãn của bản phân phối không tự chứng minh quyền đối với mọi bảng nguồn, codebook hoặc việc tiết lộ công khai từng bản ghi. Trang nguồn gốc PKDD không truy cập được trong lần kiểm tra; quyền gốc, chi tiết anonymization, quyền công bố công khai và các nghĩa vụ liên quan vẫn chưa xác minh. Đề xuất T0/T1 áp dụng access-level controls ở ranh giới người dùng hoặc nhóm được cấp quyền, ghi audit phù hợp và quyết định phạm vi chia sẻ trước public release; không thay SQL, mask trường hay biến đổi dataset trong implementation này.
