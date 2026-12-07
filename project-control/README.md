# Vận hành worker và bộ nhớ tác vụ

[Kế hoạch triển khai](implementation-plan.md) quy định Work Item, phụ thuộc, ownership và acceptance; [Work Board](work-board.md) ghi trạng thái điều phối hiện tại. `docs/` giữ đặc tả có thẩm quyền, [AGENTS.md](../AGENTS.md) giữ quy tắc repository. Commit và test artifacts là bằng chứng; không coi checkpoint thay thế Git hoặc kết quả kiểm thử.

## Vai trò và vòng đời assignment

ChatGPT điều phối; owner chuyển assignment và báo cáo giữa coordinator và các Codex worker độc lập, đồng thời xử lý quyền, ngân sách và quyết định vượt thẩm quyền. Không có Codex coordinator chạy liên tục. Worker nhận Work Package hoặc tập Work Item nhất quán, thực hiện các item đủ điều kiện trong phạm vi được giao và tự xử lý vấn đề thường lệ. Khi bị chặn, worker tiếp tục item độc lập đủ điều kiện, ghi trở ngại và báo coordinator; không cần owner duyệt sau từng item.

Coordinator giao assignment với metadata dưới đây, phạm vi, dependencies và tiêu chí dừng. Khi cấp assignment thực tế, lưu bản hợp đồng tại `.agent/assignment.md` trong worktree tương ứng; `.agent/checkpoint.md` lưu trạng thái tiếp tục và cả hai đều không được Git theo dõi. Không tạo assignment giả để khởi tạo quy trình. Không lưu secrets, credentials, tài sản evaluator riêng hoặc toàn bộ hội thoại tại đây.

Trước khi tạo worktree, kiểm tra và tái sử dụng worktree phù hợp; chỉ giữ khi còn cần hoạt động. Commit và kiểm chứng trước bàn giao, bảo toàn bằng chứng assignment duy nhất, rồi xóa worktree đã hoàn thành sau tích hợp bằng Git thông thường. Giữ branch và commit; không dùng force hoặc loại bỏ dữ liệu duy nhất. Dọn tài nguyên tạm thuộc assignment và báo trạng thái cleanup khi hoàn thành.

Mỗi session mới hoặc tiếp tục đọc assignment, checkpoint mới nhất nếu có, kiểm branch, Git status, revision và bằng chứng liên quan. Đối chiếu sai lệch với trạng thái thực tế, ghi nhận sai lệch và chọn hành động tiếp theo đủ điều kiện. Cập nhật checkpoint khi item hoàn thành hoặc tiến triển đáng kể, commit quan trọng được xác minh, blocker xuất hiện/được giải quyết, quyết định quan trọng được đưa ra, hoặc chủ động dừng session; không cập nhật sau mỗi thao tác nhỏ.

Assignment dài hạn phải có scope, tiêu chí acceptance, bằng chứng, điều kiện dừng và hành động tiếp theo rõ ràng. Goal-oriented session chỉ dùng sau khi kiểm chứng năng lực CLI tại P4.3/P4.6; chưa giả định `/goal`, compaction, unattended execution hay tự phục hồi hoạt động. Chọn model, reasoning effort và skill phù hợp, chú ý quota và giới hạn chi phí.

## Trạng thái và tích hợp

| Trạng thái | Ý nghĩa |
|---|---|
| Pending | Chưa đủ phụ thuộc bắt đầu hoặc chưa sẵn sàng giao. |
| Ready | Đủ điều kiện bắt đầu phần được phép; vẫn có thể chờ điều kiện ngoài để tích hợp hoặc kiểm thử live. |
| In Progress | Worker đang thực hiện assignment. |
| Blocked | Có trở ngại cụ thể ngăn tiến triển phần được giao; ghi điều kiện gỡ. |
| Verified | Worker đã triển khai, kiểm thử và commit trong phạm vi assignment; nêu rõ kiểm chứng ngoài còn thiếu. |
| Done | Đã tích hợp vào baseline phát triển chung và đạt acceptance tích hợp áp dụng, kể cả live verification bắt buộc. |

Chỉ phiên điều phối hoặc tích hợp được chỉ định cập nhật Work Board. Engineering worker duy trì checkpoint và chuyển báo cáo cho coordinator; không yêu cầu mọi feature branch sửa board. Coordinator đối chiếu bằng chứng và dependencies trước khi thay trạng thái; không đánh dấu Done nếu còn live verification bắt buộc. Evaluator giữ session, execution context, storage và ranh giới quyền thực sự riêng; tài khoản Codex có thể dùng lại chỉ khi context và credentials riêng không lộ sang engineering.

`main` là baseline ổn định; `develop` sẽ là nhánh triển khai chung, chưa được tạo theo quy trình này. Feature branch ứng với assignment có giới hạn; worktree ứng với assignment, không gắn cố định worker. Worker tạo Conventional Commit tập trung, kiểm thử phù hợp; tích hợp tăng dần qua assignment tích hợp được cho phép rõ ràng. Phối hợp trước khi thay shared contract hoặc file sở hữu chung. Không merge việc chưa được xác minh, viết lại shared history hay xóa worktree đang hoạt động nếu chưa được phép. Việc tạo `develop` và worktree thuộc các hoạt động P4 tiếp theo.

Chuyển lên coordinator/owner khi có thay đổi đáng kể về kiến trúc hoặc shared contract ảnh hưởng worker khác, phương pháp nghiên cứu hoặc tính độc lập evaluator, phạm vi, authorization, cấp phát tài nguyên hoặc chi phí vượt giới hạn đã duyệt. Không tiết lộ secret khi báo cáo.

## Mẫu assignment

Sao chép vào `.agent/assignment.md` khi giao việc; thay phần trong ngoặc bằng nội dung cụ thể. Prompt triển khai và định danh kỹ thuật dùng tiếng Anh theo quy ước repository.

```markdown
# Assignment [ID]
- Task ID / Work Package:
- Agent ID / Codex profile:
- Session: NEW | CONTINUE
- Working directory / Git branch:
- Model / reasoning effort:
- Execution: normal | goal-oriented (capability verified):
- Relevant skills:
- Objective:
- Design and implementation-plan references:
- Assigned Work Items / start and integration dependencies:
- Allowed scope / exclusive file ownership:
- Non-goals:
- Acceptance criteria:
- Verification requirements / local and live evidence:
- Resource, cost and authorization limits:
- Stop conditions / escalation boundaries:
- Git delivery instructions:
- Expected return artifacts and completion report:
```

## Mẫu checkpoint

Sao chép vào `.agent/checkpoint.md` tại worktree khi thực hiện assignment; cập nhật theo sự kiện. Không chứa secret hoặc dữ liệu evaluator riêng.

```markdown
# Checkpoint [assignment ID]
- Work Package / assigned Work Items:
- Branch / relevant revision / worktree:
- Completed Work Items and evidence:
- Remaining Work Items and dependencies:
- Current implementation and uncommitted state:
- Important decisions and constraints:
- Verification performed / evidence paths / commits:
- Pending integration or external/live verification:
- Blockers and conditions for resolution:
- Exact next executable action:
- Stop condition or reason for stopping:
```

## Báo cáo hoàn thành

Báo coordinator assignment/branch/revision; item và trạng thái; thay đổi, quyết định và commit; kiểm thử kèm bằng chứng; kiểm chứng live hoặc tích hợp còn thiếu; blocker, ranh giới quyền và hành động tiếp theo. Chỉ cung cấp summary evaluator đã được phép, không chuyển oracle, case, reply hay trace riêng cho engineering.
