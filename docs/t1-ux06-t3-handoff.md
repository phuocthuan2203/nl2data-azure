# T1 → T3: hiển thị model input/output (UX-06)

T2 tái hiện trên hai engine bằng PostgreSQL và Chrome. Nguyên nhân có hai phần: projection trước đây không đưa nội dung model đã ghi vào `input_summary`/`output_summary`; renderer của T3 chỉ đọc các trường đếm retrieval, nên bỏ qua cả summary mới. Contract đã cập nhật tại [t1-product-evidence-contract.md](t1-product-evidence-contract.md).

T1 bàn giao backend qua commit chứa tài liệu này. T3 áp dụng và review [patch renderer](t1-ux06-renderer.patch) trên frontend `292fce3` (đã kiểm tra `git apply --check`), commit theo ownership của T3 và bàn giao T0. Patch sử dụng `textContent`, giữ nguyên nhánh retrieval, Usage summary và Time breakdown. Không sửa worktree T3 từ T1.

```bash
git apply --check /tmp/nl2data-product-t1/docs/t1-ux06-renderer.patch
git apply /tmp/nl2data-product-t1/docs/t1-ux06-renderer.patch
```

Trên bản sao tích hợp tạm gồm backend T1 và patch đề xuất, runner T2 với transport tổng hợp đã chạy hai engine thật, ProductEvidenceModels, PostgreSQL và Chrome: kiểm tra câu hỏi thực và decision thực tại API lẫn DOM, intent và knowledge needs của Interpreter, knowledge IDs đầu vào Planner, verdict và feedback đếm theo status của Validator. Sentinel riêng tư không xuất hiện; quyền sở hữu và Usage/Time được runner kiểm tra. Trường không ghi hoặc bị disclosure filter từ chối vẫn unavailable; không dùng prompt hoặc reasoning để lấp chỗ trống.

T0 cần tích hợp commit T1 và commit frontend do T3 tạo, sau đó chạy lại runner T2 trên chính commit tích hợp cuối. Bản sao tạm và patch chưa được tích hợp không chứng minh revision release đã đạt UX-06. Không deploy trong assignment này.
