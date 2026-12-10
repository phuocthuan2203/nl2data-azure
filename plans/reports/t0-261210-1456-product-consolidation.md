# T0 — Kiểm kê và chuẩn bị parity

Commit code tích hợp cho T2: `c8fc6f1f1e5e72e328bf86426aa8b58502b8a529`. T1 `517e005` và T3 `01df222` được cherry-pick; phần T4 `022bbdb` cần thiết được tích hợp tại `c8fc6f1`. T1/T4 cùng chuyển sang schema Research và executor chung nên chỉ giữ một implementation. Giữ `financial_guard.py` vì evidence projection còn dùng grammar của nó để lọc SQL công khai; wrapper không còn được gắn vào runtime parity. Không sửa engine, prompt, retrieval, I1 assets, auth, admission hoặc database production.

## Q03/Q04 — evidence production chỉ đọc

| Câu hỏi | Baseline | Proposed |
|---|---|---|
| Q03 — số giao dịch theo năm | `COMPLETED / REFUSE`, event decision `refuse`. | `COMPLETED / REFUSE`, Interpreter `PROCEED`, Planner `REFUSE`. |
| Q04 — phân bố khoản vay theo status | `FAILED / sql_execution_failed`; candidate `SAFETY_REJECTED / public_data_restricted`. | `FAILED / execution_failed`; candidate `SAFETY_REJECTED / public_data_restricted`. |

Q04 được xác nhận bị guard production hiện hành từ chối. Q03 có message của model và các từ liên quan schema/khả dụng, nhưng không có mã nguyên nhân có cấu trúc; không khẳng định guard hay một nguyên nhân khác đã gây REFUSE. Search và graph events Q03 được ghi thành công, không chứng minh toàn bộ nội dung Search/graph trùng Research.

## Migration và kiểm thử

- T4 đã đối chiếu live đủ tám bảng, 1.079.680 dòng, hash và schema/constraint/index với snapshot Research; không lặp lại phép đọc toàn bộ dữ liệu. Financial MI chuyên biệt và Product MI còn gắn; catalog live xác nhận CONNECT đúng database của từng identity và từ chối database chéo. Financial role chưa có raw SELECT, write, CREATE, TEMP hoặc membership; bốn aggregate vẫn đọc được. Các phép role hiện tại dùng catalog/`SET LOCAL ROLE`; token MI thực được T1/T4 xác minh trước đó.
- Firewall read-only checker đạt: 161 IP, đủ 118 rule, không all-Azure. Runtime production dùng hybrid Search và Cosmos graph; Q03 có retrieval/graph events thành công. T4 ghi nhận graph payload trước đây lệch 12 knowledge ID; chưa chứng minh nội dung live trùng hoàn toàn release. Không sửa firewall hoặc index.
- T4 đã thử grant/rollback/regrant trên snapshot disposable. Script grant chỉ cấp SELECT tám bảng; rollback chỉ thu hồi direct grant đó. Trước áp dụng cần backup/restore validation, inventory ACL, kiểm TEMP/write/ownership/membership/database isolation và concurrent ACL changes; script không thay thế toàn bộ các kiểm tra này. Phải xác minh bằng cả hai token MI thực sau grant. Rollback phải khôi phục image aggregate trước khi thu hồi grant. Chưa thực thi grant production.
- 44 focused tests passed, 6 skipped vì thiếu snapshot/fixture; browser fixture đạt UX và history; runner T2 hiện có đạt hai engine, correction, product API, PostgreSQL disposable, ownership và usage; 2 admin tests passed. Comparator dùng JSON baseline cũ không cùng schema nên thất bại ban đầu; so với baseline cùng phiên bản runner `/tmp/t1-parity-production-comparable.json` đạt. Synthetic transports, không paid inference. Chưa phải acceptance độc lập T2.

## Kiểm kê repository

- `develop`/`origin/develop` đều `28abaa5`; `main`/`origin/main` đều `27630ef` theo remote refs hiện lưu, chưa fetch. Không có stash. Tag `i1-system-freeze` còn tại `b10b0d4`; các nhánh feature/fix/post-r3 đều đã reachable từ develop. Không reset, clean, prune, xóa hoặc push.
- Worktree integration sạch; T1 evidence `517e005`, T2 `0281b65`, T3 `01df222`, T4 cũ `b4d764b` sạch. Worktree T4 Financial `022bbdb` có JSONL firewall controller và lock chưa tracked: giữ JSONL làm evidence, xem trạng thái process trước khi quyết định lưu/loại lock; không xóa trong giai đoạn này. Worktree chính `develop` có journal semantic/correction và báo cáo E0 isolation chưa tracked: giữ nguyên, owner/điều phối review nội dung và quyết định commit hoặc archive; không giả định là rác.
- Commit không thuộc develop: integration 73, public-financial 40, t1 8, t1-evidence 62, t2 8, t3 30, t4 5 (tính theo ancestry, có nhiều commit chung/cherry-pick). `git cherry` so với integration còn patch không tương đương: public-financial 7, t1 6, t2 6, t3 2, t4 1. Không đồng nhất số này với số tính năng bị thiếu: T4 parity đã tích hợp một phần có chủ đích; T2 runner và báo cáo acceptance, T1 live verification, T4 network/cutover/publication docs, T3 wireframe và T4 cost report cần review chọn commit/archive theo mục đích trước khi dọn. Không xóa branch/worktree khi chưa đối chiếu các patch này.
- Quét pattern credential trong source phạm vi hẹp không thấy match; chưa có scanner đầy đủ cho toàn bộ Git history hoặc các file chưa tracked, nên chưa khẳng định repository hoàn toàn không có credential. Không đưa secrets vào báo cáo.

Sau acceptance production và quyết định access-level của owner cho dữ liệu record-level, đối chiếu từng patch T1/T2/T3/T4 còn riêng, đưa code/test/docs cần giữ vào integration, xử lý các file chưa tracked theo owner, quét secrets có công cụ và đối chiếu lại develop với remote khi được phép. Sau đó mới merge có kiểm chứng vào develop, đồng bộ remote theo phê duyệt và dọn worktree/branch sau kiểm tra ownership. Không thay đổi frozen research history/tag.

## Gate còn mở

T2 cần nghiệm thu độc lập commit code nêu trên, gồm UX-01–09 và UX-11–14, Q03/Q04 trên hai engine với transport synthetic và snapshot phù hợp, cùng regression. Chưa xác minh end-to-end parity trên production. Quyết định access-level cho dữ liệu record-level, quyền phân phối và kiểm chứng Search/graph còn mở; không mở rộng live data access hay deploy trước khi được giải quyết và T2 PASS.

## Cập nhật kiểm kê đóng dự án, 10/12/2026

Đã fetch refs không prune và xác nhận GitHub private, default `main`. `develop` và `origin/develop` cùng `28abaa5b4c5ceea47dbc28a233b6f9eb2ff53113`; `main` và `origin/main` cùng `27630ef3be544b3dbdc5bc6a431c8793910dd8e9`. Annotated tag `i1-system-freeze` có object `76070595a0927f816c0a09b3404409bc178969f5`, trỏ commit `b10b0d42ebd7ea3e0730c013a0ab0702653cca88`. Không có stash; 148 commit local chưa reachable từ remote tính tại lúc kiểm kê, bao gồm lịch sử ngoài Product và commit sửa Elapsed. Không thay đổi nhánh hay tag.

Bảy worktree gồm develop, integration, public-financial, T1, T2, T3 và T4. Ngoài ba file sửa Elapsed đã commit, integration/T1/T2/T3/T4 sạch tại thời điểm kiểm tra; develop giữ hai file owner chưa tracked: journal semantic/correction Proposed và handoff E0 process/broker. Đây là tài liệu nghiên cứu/vận hành cần giữ, không mặc định publish: review nội dung và tính nhạy cảm trước khi commit hoặc archive an toàn ngoài repository. Financial giữ JSONL controller và lock chưa tracked; bảo toàn JSONL, kiểm process/lock và nội dung nhạy cảm trước khi phân loại. Không xóa hoặc ghi đè.

So patch với integration trước commit Elapsed: T1 có 6 patch riêng là evidence xác minh; T2 có 16 patch riêng gồm acceptance runner/tests, QA reports và tài sản verifier; T3 có hai patch riêng trên mỗi nhánh khảo sát, gồm wireframe/UX cũ và báo cáo; public-financial có 7 patch riêng gồm network/controller, cutover, parity và publication; T4 có một báo cáo chi phí. Các patch tương đương T1/T3 đã cherry-pick cũng được nhận diện bằng `git cherry`; patch riêng không mặc nhiên là code còn thiếu: `022bbdb` đã được tích hợp chọn lọc, `9807264` đã được thay thế/tích hợp trong lịch sử Product nhưng cần đối chiếu nội dung trước cleanup. Phải bảo toàn test và báo cáo T2 thực tế, không chỉ source integration.

Sau T2 PASS, deploy và owner acceptance: kiểm tra từng patch/file riêng và provenance, chọn commit source/tests/docs được phép công bố; archive dữ liệu vận hành nhạy cảm và hai owner files nếu không thích hợp cho GitHub; quét credentials và tài sản evaluator/dump trước publication. Merge theo history thông thường vào develop, chuẩn bị main ổn định, kiểm tag, push và đối chiếu remote; chỉ sau chứng minh bảo toàn mới dọn worktree/branch. Chưa thực hiện các bước đó.

## Ràng buộc owner cập nhật trước consolidation

Owner yêu cầu giữ nguyên `main`: không merge, sửa local/remote, push `main` hoặc đổi default branch. Đọc trực tiếp remote trước consolidation xác nhận local `main`, `origin/main` và remote `refs/heads/main` đều là `27630ef3be544b3dbdc5bc6a431c8793910dd8e9`; remote HEAD vẫn trỏ `main`. Local và remote `develop` là `28abaa5b4c5ceea47dbc28a233b6f9eb2ff53113`. Annotated tag `i1-system-freeze` local/remote có object `76070595a0927f816c0a09b3404409bc178969f5`, trỏ commit `b10b0d42ebd7ea3e0730c013a0ab0702653cca88`.

Thay thế mọi chỉ dẫn chuẩn bị stable `main` trước đây: sau owner production acceptance chỉ tích hợp nội dung đã duyệt vào `develop`, push riêng `develop`, đối chiếu remote và xác minh lại `main` cùng tag không đổi. Bảo toàn hai file owner và các artifact riêng trước khi dọn; primary worktree phải sạch trên `develop`. Trước acceptance không merge, push hoặc cleanup.

## Chuẩn bị đóng sau owner acceptance

Owner đã xác nhận Q04 hai engine và các chức năng session deletion/Admin trace; bản sửa sidebar và kiểm thử tương ứng nằm trong nhánh integration. Toàn bộ refs local trước cleanup đã được lưu vào `/home/thuannp6/nl2data-closure-archive-20261210/all-local-refs.bundle`, kiểm bằng `git bundle verify`; đây là archive riêng tư, không push. Hai file owner gốc được chuyển nguyên vào `owner-originals/` trong thư mục đó; tar `untracked-owner-and-firewall.tar` giữ thêm bản sao hai file và JSONL/lock firewall, bốn file khớp checksum nguồn. Không đưa dump, log runtime nhạy cảm hoặc tài sản evaluator riêng vào GitHub. Những patch lịch sử không chọn vào source chính vẫn bảo toàn trong bundle, bao gồm network controller cũ và evidence riêng; source Product, migration, runner và QA cuối đã nằm trên integration.

Trước đồng bộ, GitHub private; remote `main` và tag freeze khớp mốc ở trên, remote `develop` chưa đổi. Chỉ fast-forward `develop` từ integration và push riêng `develop`; không sửa `main`, tag hoặc default branch. Sau push kiểm lại trực tiếp remote, chỉ xóa worktree/nhánh đã có bản sao và không còn file chưa bảo toàn.
