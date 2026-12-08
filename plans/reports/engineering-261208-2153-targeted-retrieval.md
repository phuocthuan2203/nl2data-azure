# Cải thiện retrieval có mục tiêu

- Lỗi selection: ưu tiên phần coverage tăng thêm theo tỷ lệ từ của từng need, thay vì coi một từ khớp là đã phủ need. Candidate vẫn phải mang toàn bộ dependency closure và tuân thủ hard budget.
- Lỗi seed: ngoài truy vấn ghép câu hỏi và need, chạy truy vấn theo need riêng khi khác câu hỏi; xen kẽ kết quả, khử trùng lặp và giữ giới hạn seed. Evidence ghi cả truy vấn và báo `per_need_seed_budget` khi cắt candidate.
- Không thay nguồn knowledge, Search adapter, index, contract hay chính sách riêng cho engine. Không có special case cho knowledge ID.
- Fixture synthetic đối chứng hai lỗi riêng, bao gồm dependency và budget. Regression `tests/knowledge`, `tests/baseline`, `tests/proposed`, `tests/test_foundation_recovery.py`: 130 passed, 16 skipped; Ruff và `git diff --check` đạt. Kiểm thử dùng fixture, không chứng minh kết quả trên Development runtime.
- Giới hạn: Search tối đa hai lượt tuần tự cho mỗi need khác câu hỏi, cần đo latency thực tế; cải thiện coverage là heuristic lexical, không chứng minh semantic coverage hoặc truy xuất được tài liệu không có trong kết quả Search. Cần đánh giá độc lập khi runtime và quyền phù hợp sẵn sàng. Không chạy inference hoặc truy cập Formal.
- Triển khai thay code runtime; không cần thay hoặc rebuild Search index vì không đổi nội dung, schema hay cấu hình index.
