# WP-05-FINAL-FIX: chẩn đoán và xác minh HTTP

Tích hợp revision cố định `2b53468` bằng merge `a81fd9c`; giữ evidence và index hiện hữu. Không thay Azure resource hoặc hook, không chạy evaluation.

## DEF-01

Trên HTTP runtime, cùng input “How many were there in 1995?” được tái hiện trước sửa tại run `2613e349-b1be-4a1f-ac3d-32893bff841d`: retrieval và chat thành công, sau đó `Decision` trả `ValidationError`. Diagnostic ghi `action=answer`, `sql_present=true`, `message_present=true`, `error_types=[value_error]`. Validator yêu cầu Answer có SQL và message null; đây là nguyên nhân trực tiếp của lần tái hiện. Run cũ `c505bf0d-41d1-408e-b856-ad62889e0574` không lưu output nên không thể chứng minh tổ hợp trường của riêng lần cũ; hai lần có cùng triệu chứng và câu hỏi.

Prompt nay mô tả rõ các tổ hợp action/SQL/message, yêu cầu clarification khi thiếu thông tin. Không gán cứng câu hỏi, không biến validation failure thành clarification: lỗi vẫn FAILED và evidence chỉ ghi loại lỗi, action hợp lệ và cờ hiện diện trường; không ghi SQL/model message, exception input hoặc private reasoning. Regression test xác nhận cả nhánh lỗi và clarification hợp lệ.

Sau sửa, run `dba8e6fb-1c58-42c4-aa52-7f79bba6906d` qua HTTP thật trả `WAITING`, `initial_action=CLARIFY`, hỏi người dùng “how many” nói đến đối tượng nào trong năm 1995. Đây là một lần thử live thành công, không bảo đảm model luôn chọn đúng action.

## DEF-02

Evidence API của run sau sửa ghi query thật “How many were there in 1995?”, K031 rank 1 score 0.0322916657 và K034 rank 2 score 0.0322580636, provenance canonical của từng item, và source fingerprint `9252b8a44c157b454085cacd88d2f67903642ab840a7d500735a09f2ccd21145`. Evidence được ghi qua `EvidenceSearchRetriever` và `public_span`; không lưu embedding vector. Regression test so sánh query, ID, rank, score, provenance và version qua public projection.

## Usage và kiểm thử

Hai HTTP runs, tổng **2 chat calls** (8.287 input, 105 output token) và **2 embedding inputs** (18 input token), không retry; trong giới hạn 5 mỗi loại. Runtime dùng Azure OpenAI và Search hybrid thật, index `nl2data-financial-v1`, Application PostgreSQL và Financial snapshot như [báo cáo trước](live-261207-1908-baseline-http.md). `uv run --group dev pytest -q`: 84 passed, 32 skipped; `WP05_TEST_PORT=55489 uv run --group dev pytest -q tests/baseline/test_baseline.py`: 2 passed; `uv run ruff check .`: passed. Hai warning dependency deprecation được báo trong test output; test skip không phải bằng chứng live. Cost thực tế chưa đối chiếu billing.
