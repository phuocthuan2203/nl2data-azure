# Kiểm toán tri thức và lược đồ đồ thị Financial

Ngày 07/12/2026. Đề xuất cho I1 gồm 4 nhãn đỉnh và 5 nhãn cạnh. Quan hệ nghiệp vụ trực tiếp giữa các đơn vị chỉ cần `DEPENDS_ON` theo dependency đã được duyệt. Ánh xạ cột và FK hỗ trợ truy xuất bổ sung có phạm vi. Đường dẫn nguồn, revision và phép thử dữ liệu được ghi trong [danh mục tài sản](asset-inventory.md).

## 1. Release canonical

Đã kiểm tra toàn bộ 79 đơn vị của `i1-financial-v1` tại revision `965a744a946c2553e5ece700cbb3ff33662d2990`. So sánh byte với Git và các worktree có release, tính lại SHA-256 trên từng JSONL, đếm bản ghi và kiểm tra ID duy nhất. Manifest ghi chủ sở hữu đã duyệt nguồn canonical ngày 01/12/2026 theo BK01–BK06. Các nhãn `PROPOSED_FOR_OWNER_APPROVAL` trong bản ghi lưu trạng thái nộp K1. `production_active=false` ghi trạng thái kích hoạt runtime. Phê duyệt nguồn được xác lập ở cấp manifest. Hai hash catalog và data inventory trong manifest khớp snapshot đã lưu. [Manifest](../../data/financial/knowledge/canonical/i1-financial-v1/manifest.json)

| Tệp | Bản ghi | SHA-256 | Vai trò |
|---|---:|---|---|
| `knowledge.jsonl` | 79 | `804a82440627ba9a366ae8cb7b15be12438da4198d51b5e7a24d8c6c6a8148fa` | 76 đơn vị cho phép sinh truy vấn và 3 đơn vị chỉ dùng làm ngữ cảnh |
| `dispositions.jsonl` | 108 | `5ac52dccc6bc724afffec94ba6c86a6f6defb0982d7ee45ff31225caef31d059` | Lịch sử review gồm 51 ACCEPT, 28 REVISE, 27 MERGE và 2 UNRESOLVED |
| `exclusions.jsonl` | 21 | `90f75726d8c70a19e46da496aaee8941fbf88873c2afc3de23ee51f30d6a3d9f` | 21 mục có `usable_as_fact=false`. Chỉ phản ánh giới hạn và nguồn gốc quyết định |

Ba đơn vị context-only là `K042` (ranh giới nhóm dân số A8), `K095` (quyền của chủ tài khoản và giới hạn xác định người thực hiện) và `K105` (giới thiệu dữ liệu nhân khẩu học và phạm vi A8). Tập 79 có 46 đơn vị được phép hỗ trợ làm rõ hoặc từ chối và 6 đơn vị có quan sát chỉ áp dụng cho snapshot. Các quyền này có thể trùng nhau. Đưa nội dung đã duyệt trong `validated_statement`, `physical_grounding` và điều kiện sử dụng vào biểu diễn chung. Giữ provenance, exclusions và receipt ở vai trò kiểm toán hoặc giới hạn như manifest quy định. [Các đơn vị canonical](../../data/financial/knowledge/canonical/i1-financial-v1/knowledge.jsonl)

## 2. Phân loại, mã và chỉ số

Đếm theo trường `knowledge_classification` cho 17 giá trị chính xác. Các trường code, predicate và usage là những lát cắt độc lập của cùng tập dữ liệu.

| Phân loại gốc | Số | Nghĩa và ví dụ |
|---|---:|---|
| `semantic mapping / authoritative definition` | 40 | Nghĩa cột và cách dùng. `K014` là ngày tạo tài khoản, `K061` là số dư sau giao dịch. |
| `code mapping` | 8 | Diễn giải mã nghiệp vụ. `K005` quy định vai trò trên một disposition, `K007` giải thích trạng thái khoản vay tại snapshot. |
| `semantic mapping / authoritative definition / schema-enforced primary key` | 8 | Định danh vật lý. `K013` áp dụng cho `account.account_id`. |
| `authoritative entity definition / schema-enforced primary-key grain` | 8 | Nghĩa ở mức một dòng của mỗi bảng, `K101`–`K108`. |
| `snapshot observation` | 2 | Kiểu dữ liệu và giá trị thực tế của A4 trong `K001`, ngoại lệ hướng giao dịch VYBER trong `K002`. |
| `derived query interpretation / semantic mapping` | 2 | Cách chọn cash/card withdrawal ở `K073`, cash deposit/all credits ở `K077`. |
| 11 phân loại có một đơn vị mỗi loại | 11 | Quan sát kết hợp mapping `K009`, mapping mã theo snapshot `K024`, phạm vi dữ liệu `K042`, định nghĩa có giới hạn `K048`, mapping quan hệ schema `K072`, quy tắc cardinality và quan hệ schema `K074`, grouping dẫn xuất `K076`, quy tắc có đối chứng snapshot `K088`, quy tắc nghiệp vụ `K093`, quy tắc có giới hạn `K095`, mapping theo phạm vi `K097`. |
| **Tổng** | **79** | |

Có **10** đơn vị mang `encoded_values`, với **40** mục mã hoặc giá trị được diễn giải. `K009` và `K024` bổ sung cho 8 đơn vị thuộc nhóm code mapping. Ví dụ `K008` và `K010` cùng có `SIPO` nhưng áp dụng lần lượt cho mục đích của lệnh thường trực và giao dịch. `K012` mang predicate có ngoại lệ `K002`. Có 11 đơn vị chứa `predicate` và 6 chứa `predicates`, tổng hợp thành 14 đơn vị khác nhau. [Các đơn vị canonical](../../data/financial/knowledge/canonical/i1-financial-v1/knowledge.jsonl)

Có **0** `formula` khác null. Năm đơn vị chứa biểu thức ép kiểu có điều kiện (`K001`, `K038`–`K041`), tương ứng với bốn biểu thức khác nhau cho A4–A7. `K076` quy định nhóm theo cặp mã ngân hàng và số tài khoản với điều kiện hợp lệ, không có metric độc lập. `K029`, `K030` và `K048` giới hạn cách dùng các giá trị đã lưu khi thiếu thang đo, đơn vị hoặc kỳ đo. `K046`, `K048`, `K050` và `K106` mô tả các trường vay. Quan sát V05 về tích thời hạn và khoản trả hàng tháng chưa được duyệt thành công thức nghiệp vụ. [Giới hạn và bằng chứng nguồn](asset-inventory.md#tri-thức-financial)

## 3. Độ phủ schema và căn cứ của quan hệ

| Bảng | Cột được ánh xạ / tổng cột | Đơn vị có ánh xạ đến bảng | Cặp đơn vị–cột |
|---|---:|---:|---:|
| `account` | 4 / 4 | 22 | 29 |
| `card` | 4 / 4 | 6 | 13 |
| `client` | 4 / 4 | 13 | 20 |
| `disp` | 4 / 4 | 10 | 29 |
| `district` | 16 / 16 | 24 | 57 |
| `loan` | 7 / 7 | 11 | 26 |
| `order` | 6 / 6 | 11 | 30 |
| `trans` | 10 / 10 | 17 | 47 |
| **Tổng** | **55 / 55** | **114 cặp đơn vị–bảng** | **251** |

Cả 79 đơn vị có `physical_grounding.entities` và `columns`. Kiểm tra 251 ánh xạ về kiểu, nullability và default, 114 khai báo grain về PK và row count, và 34 tham chiếu FK trong 22 đơn vị về tên constraint, hướng và cặp cột. Các đối chiếu đều khớp [catalog](../../data/financial/schema/physical-schema.json). 56 đơn vị ánh xạ đúng một bảng và 23 ánh xạ từ hai đến năm bảng. Trong từng đơn vị, tập bảng từ `entities` trùng tập bảng cha từ `columns`. Có 223 ánh xạ cột từ các đơn vị cho phép sinh truy vấn và 28 từ ba đơn vị context-only.

| Căn cứ | Kết quả và giới hạn |
|---|---|
| **Ghi trực tiếp trong canonical** | 93 cặp dependency có hướng, từ 25 đơn vị đến 65 ID đích khác nhau. Các đầu mút đều hợp lệ và graph dependency không có chu trình. Có 92 vai trò `supported semantic/schema prerequisite` và 1 `scope limitation only` từ `K105` đến `K042`. 60 cạnh xuất phát từ 8 đơn vị tổng quan bảng, 33 từ các đơn vị còn lại. `K060 → K012 → K002` giữ quy tắc hướng và ngoại lệ khi tính số tiền ra. `K051 → K007` giữ bảng mã trạng thái và giới hạn snapshot. |
| **Dẫn xuất tất định** | Catalog cho 8 `HAS_TABLE`, 55 `HAS_COLUMN` và 8 `REFERENCES`. Mapping canonical tạo 251 `USES_COLUMN`. Có 114 cặp đơn vị–bảng dẫn được qua cột, và 814 cặp đơn vị không thứ tự cùng dùng ít nhất một cột. Cả 93 dependency chia sẻ ít nhất một cột, nhưng chia sẻ cột làm mất hướng và vai trò của dependency. Riêng `district.district_id` gắn 24 đơn vị và `account.account_id` gắn 22. |
| **Cần kiểm chứng nghiệp vụ** | Canonical nêu các chủ đề chung như vai trò chủ tài khoản (`K005`, `K095`, `K104`) hoặc khu vực (`K009`, `K015`, `K023`, `K037`, `K097`). Lập taxonomy, xác định đồng nghĩa và gán một chủ đề làm điều kiện mở rộng cần bằng chứng về từng liên kết và lợi ích retrieval. Ranh giới A8, đơn vị `loan.duration` và danh tính đối tác xuyên nguồn vẫn thiếu căn cứ. |
| **Thiếu bằng chứng cho cạnh** | Có 0 khai báo `applies_to` giữa các đơn vị và 0 quan hệ applicability cấp bảng riêng ngoài grounding. Điều kiện như thời điểm snapshot (`K007`) hoặc vai trò đường FK branch/home (`K097`) nằm trong nội dung và scope đã duyệt. Tên cột `k_symbol` trùng ở `K008` và `K010` không tạo quan hệ nghiệp vụ. `K076` giới hạn định danh đối tác theo cặp ghi nhận, và `K095` giới hạn phép suy từ quyền sang tác nhân thực hiện. |

79 phát biểu chuẩn là duy nhất khi so sánh văn bản không phân biệt hoa thường. Có chồng lấn chủ ý theo phạm vi. `K002` mô tả ngoại lệ snapshot, `K012` dùng ngoại lệ trong quy tắc hướng. `K001` ghi đối chứng dữ liệu còn `K038` ghi nghĩa A4 và cách dùng ép kiểu. `K005` định nghĩa mã role còn `K095` giới hạn suy luận về tác nhân. Giữ ID và provenance của từng đơn vị. `superseded_knowledge_ids` và các mục MERGE trong dispositions lưu nguồn gốc review, phù hợp với truy vết chứ không dùng làm cạnh truy xuất nghiệp vụ. [Canonical và lineage](../../data/financial/knowledge/canonical/i1-financial-v1/)

Canonical để ngỏ các tổ hợp do yêu cầu cụ thể quyết định. Ví dụ `K097` không khai báo dependency tới `K005`. Để xác định khu vực nhà của chủ tài khoản, truy xuất vai trò OWNER và đường client–district qua nhu cầu nghiệp vụ và FK đã xác minh. Mối liên hệ tương tự giữa `K076` và `K093` chỉ cần khi yêu cầu bao gồm việc phân biệt giao dịch thực hiện với lệnh chi.

## 4. Các thế hệ đồ thị và bằng chứng truy xuất

| Thế hệ | Đỉnh và cạnh đã đối chiếu | Ý nghĩa cho Financial |
|---|---|---|
| ETF v1 và `proposed-graph-2` tại A4 | 1 `Database`, 57 `Table`, 1.249 `Column`, 89 `HKBRecord`, 89 `BusinessConcept`. Readback A4 ghi 57 `HAS_TABLE`, 1.249 `HAS_COLUMN`, 47 `REFERENCES`, 111 `USES_COLUMN`, 90 `SUPPORTS`, 84 `DEPENDS_ON` và 2 `APPLIES_TO`. | V2 giữ mô hình nhãn của v1, bổ sung payload, provenance và đường đọc nguồn. Audit trước A4 ghi thiếu bốn `USES_COLUMN` và thừa một. `SUPPORTS` nối HKB thô đến concept chuẩn hóa. `DEPENDS_ON` và `APPLIES_TO` nối concept với concept theo danh sách chuẩn hóa của ETF. |
| Financial P4 trước canonical | Export có 154 đỉnh gồm 1 database, 8 bảng, 55 cột, 45 HKB và 45 concept. 174 cạnh gồm 8 `HAS_TABLE`, 55 `HAS_COLUMN`, 8 `REFERENCES`, 58 `USES_COLUMN`, 45 `SUPPORTS`. Hai danh sách `depends_on` và `applies_to` rỗng. | Projection tương thích loader ETF. Kết quả này mô tả tập 45 cũ. |
| Financial `i1-financial-v1` | Bundle tạo 79 concept và 79 HKB một-đối-một, 251 mục `uses_columns`, 93 `depends_on`, 0 `applies_to`. Graph trong bộ nhớ gồm 207 đỉnh (64 cấu trúc, 79 canonical, 55 CMB và 9 mô tả phụ) và 479 cạnh (415 liên kết cấu trúc/canonical và 64 `maps_to`). | Đã đối chiếu hash sáu tệp nguồn của mỗi bundle, mapping từng K-ID và báo cáo tương đương offline ở `a2bd5d9e`. Báo cáo khai báo `retrieval_effectiveness_verified=false`. Các đỉnh CMB/mô tả phụ có thể biểu diễn bằng thuộc tính và citation. |

Các lần sửa có lợi cho thiết kế gồm `d3a31220` giữ trọn constraint FK khi tìm đường, `5e8f5914` bổ sung dependency và grounding theo phạm vi, và `e053b6ca` giữ predicate phức hợp từ nguồn đã duyệt. Retriever cũ có tìm seed theo từ vựng, mở dependency, đóng gói theo ngân sách và dùng BFS giới hạn để nối bảng. Code giữ reverse lookup ở đầu mút phù hợp vì ánh xạ canonical thường chứa PK chung. Các test cục bộ lịch sử có trường hợp bảo toàn đường disposition–client và scope của hướng giao dịch. Đây là bằng chứng về cơ chế. Hiệu quả trên Azure AI Search/Cosmos Gremlin và kết quả giữa hai engines cần thực nghiệm riêng. [Vị trí builder, loader và retrieval](asset-inventory.md#đồ-thị-và-truy-xuất-lịch-sử)

Ví dụ cần ưu tiên nguồn mới là đường `card → disp → client`. Tài liệu kiểm tra schema P3 mô tả người giữ thẻ theo vai trò owner. `K072` xác định khách hàng liên kết qua `disp.client_id` và chỉ ghi nhận các liên kết OWNER như quan sát snapshot. Graph cần giữ đường FK đã khai báo và nghĩa đã duyệt ở `K072`.

## 5. Quyết định đề xuất cho từng nhãn

| Nhãn | Quyết định | Số lượng, căn cứ và giá trị truy xuất |
|---|---|---|
| `Database` | **KEEP** | 1 database đã pin. Giữ định danh và phiên bản nguồn để mở rộng nhiều database về sau. I1 gắn database với run và dùng đỉnh này cho phân phạm vi. |
| `Table` | **KEEP** | 8 từ catalog, ví dụ `loan` theo `K106`. Định vị grain và chọn nơi bắt đầu dò đường FK. |
| `Column` | **KEEP** | 55 từ catalog, ví dụ `client.district_id` theo `K023`. Là đầu mút của schema mapping và FK. |
| `KnowledgeUnit` | **KEEP** | 79 K-ID được duyệt, gồm các đơn vị context-only. Đây là đơn vị chọn nội dung, áp dụng scope và truy vết nguồn. |
| `BusinessConcept` | **REPLACE** bằng thuộc tính | Projection canonical dùng 79 concept một-đối-một với 79 K-ID. Có 0 concept dùng chung được định danh độc lập trong nguồn. Dùng tên và alias đã xác minh trên KnowledgeUnit hoặc biểu diễn tìm kiếm dùng chung. Hai trường `aliases` trong grounding của `K008` và `K076` là alias SQL. |
| `HKBRecord` | **REPLACE** bằng provenance | 79 bản ghi HKB trong bundle canonical là biểu diễn dẫn xuất của cùng 79 K-ID. Giữ định danh source và lineage trên KnowledgeUnit. |
| `HAS_TABLE` | **KEEP** | 8 cạnh Database → Table. Kiểm tra quyền sở hữu và catalog membership. Phép mở rộng từ seed không đi vòng qua database để lấy các bảng ngang hàng. |
| `HAS_COLUMN` | **KEEP** | 55 cạnh Table → Column, ví dụ `loan → loan.status`. Xác định bảng cha của cột và scope khi dựng context. |
| `REFERENCES` | **KEEP** | 8 cạnh Column → Column từ FK khai báo, ví dụ hai đường tới district trong `K097`. Giữ định danh constraint, hướng và thứ tự cột để truy vết JOIN. Không tạo FK ảo cho các liên kết xuyên bảng. |
| `USES_COLUMN` | **KEEP** | 251 cạnh KnowledgeUnit → Column, gồm cột mang nghĩa, cột định danh và đầu mút FK. Hỗ trợ grounding tiến và dò ngược có chọn lọc. Cột chung chỉ cung cấp ứng viên. |
| `DEPENDS_ON` | **KEEP** | 93 cạnh KnowledgeUnit → prerequisite. Bảo toàn `dependency_roles`, đặc biệt vai trò giới hạn của `K105 → K042`. Hỗ trợ chọn bổ sung đúng hướng khi thiếu tri thức, có thể ưu tiên theo nhu cầu khi nguồn là tổng quan bảng. |
| `APPLIES_TO` | **REMOVE** | 0 khai báo riêng của Financial. 114 cặp đơn vị–bảng đã đi qua `USES_COLUMN` và `HAS_COLUMN`. Phần ngữ nghĩa như branch/home hoặc quyền của owner có trong nội dung và điều kiện canonical. |
| `SUPPORTS` | **REMOVE** | 79 liên kết một-đối-một trong bundle canonical phục vụ truy ngược từ concept sang HKB dẫn xuất. Truy vết trực tiếp bằng K-ID, nguồn và hash giữ được cùng thông tin. |
| `contains`, `maps_to`, `uses` | **REPLACE** bằng nhãn chuẩn và thuộc tính | `contains` biểu diễn 8 liên kết sở hữu bảng và `uses` là 251 mapping cột. `maps_to` gắn 55 nghĩa cột và 9 mô tả với đỉnh cấu trúc trong graph cũ. Dùng `HAS_TABLE`, `USES_COLUMN` và thuộc tính mô tả trên đỉnh tương ứng. |

## 6. Schema tối thiểu và cách khai thác

Mô hình dự kiến có **143 đỉnh và 415 cạnh** từ release hiện tại. Khóa đỉnh được định phạm vi theo database. KnowledgeUnit giữ `knowledge_id`, phiên bản, phân loại, nội dung, quyền sử dụng và provenance. `DEPENDS_ON` giữ vai trò từ nguồn. Schema dưới đây biểu thị hướng của quan hệ dùng khi lưu trữ.

```mermaid
classDiagram
    class Database
    class Table
    class Column
    class KnowledgeUnit
    Database "1" --> "1..*" Table : HAS_TABLE
    Table "1" --> "1..*" Column : HAS_COLUMN
    Column --> Column : REFERENCES
    KnowledgeUnit --> Column : USES_COLUMN
    KnowledgeUnit --> KnowledgeUnit : DEPENDS_ON
```

Seed discovery dùng Azure AI Search Hybrid Search theo thiết kế đã chốt. Từ seed, mở `DEPENDS_ON` theo nhu cầu còn thiếu và ghi lại prerequisite chưa được giữ trong context. Theo `USES_COLUMN` để kiểm tra phạm vi và dò ngược các đơn vị trên cột mang nghĩa khi cần. Dùng `REFERENCES` trên các đường nối liên quan và đối chiếu vai trò từng đường với canonical. Giới hạn độ sâu, số ứng viên và ngân sách theo run. Bảo toàn scope khi hiệu chỉnh, đặc biệt với đơn vị context-only. [Thiết kế Proposed §5.8–5.9](../00-project-design.md#58-ranh-giới-graph-retrieval-chi-tiết-tại-p35)

| Tình huống minh họa từ canonical | Giá trị retrieval cần kiểm chứng |
|---|---|
| Tổng dòng tiền ra, seed chỉ tìm được định nghĩa số tiền `K060`. | Đi `K060 → K012 → K002`. Đo khả năng thu được cả cách xác định hướng và ngoại lệ VYBER theo snapshot trong ngân sách context. |
| Phân biệt địa bàn nơi cư trú và địa bàn chi nhánh khi nối khoản vay với chủ tài khoản. | `K097 → K015/K023/K037` cung cấp vai trò và nghĩa khu vực. Dò các FK của `disp`, `account`, `client` và `loan` theo nhu cầu. `K005` cấp vị từ OWNER có căn cứ. Đo bỏ sót rule vai trò, chọn sai đường JOIN hoặc nhầm quan hệ một-nhiều. |
| Nhóm bên nhận theo ngân hàng và số tài khoản, đồng thời phân biệt lệnh chi và giao dịch đã thực hiện. | Từ `K076` giữ các mapping thành phần qua `DEPENDS_ON`. Nếu cần xác nhận thực chi, truy xuất `K093` qua mapping của `order.bank_to` hoặc `order.account_to` kết hợp nhu cầu nghiệp vụ. Đo khả năng giữ cặp khóa và giới hạn của dữ liệu. |

Hai engines dùng cùng snapshot, full structural schema và 79 đơn vị với cùng quyền sử dụng. Giữ cả schema mapping, dependency đã duyệt và giới hạn trong nội dung hoặc metadata dùng chung của Baseline documents. Proposed dùng quan hệ để mở rộng seed và truy xuất bổ sung trong correction. Có thể đo trên tình huống tổng hợp và đánh giá phát triển do evaluator quản lý bằng độ phủ tri thức cần thiết, số đơn vị bổ sung, tỷ lệ ứng viên nhiễu, latency và chi phí. Hiệu quả của phương pháp vẫn là câu hỏi thực nghiệm. [Điều kiện công bằng](../00-evaluation.md#7-điều-kiện-so-sánh-công-bằng)

## 7. Quyết định còn mở

- Chủ sở hữu chốt mô hình 4 đỉnh, 5 cạnh và cách xử lý dependency của các đơn vị tổng quan. 60 dependency của nhóm này là ứng viên kiểm chứng đầu tiên cho chiến lược chọn theo nhu cầu và ngân sách.
- Các giả thuyết về taxonomy, ranh giới A8, đơn vị thời hạn vay và định danh xuyên nguồn cần chứng cứ riêng nếu mở rộng nội dung. Bản canonical hiện có đủ căn cứ để đề xuất schema I1.
